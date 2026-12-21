"""Read-only Futu paper worker, independent of Gate and its publisher."""
import argparse, csv, fcntl, io, json, logging, math, os, subprocess, sys, tempfile, time
from datetime import datetime, timedelta
from pathlib import Path
from logging.handlers import TimedRotatingFileHandler
from concurrent.futures import ThreadPoolExecutor
import requests
from spxw import LIVE, ET, stamp, decide, legs, balance, enter, settle

ROOT=Path(__file__).resolve().parent
STATE=ROOT/'.live'
FILE='docs/spxw-paper.js'
PREFIX='window.spxPaper='

def now():
    return datetime.now(ET)

def encode(doc):
    return PREFIX+json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))+';\n'

def decode(text):
    if not text.startswith(PREFIX) or not text.strip().endswith(';'):raise ValueError("invalid SPXW file")
    return json.loads(text.strip()[len(PREFIX):-1])

def read():
    paths=[STATE/'spxw.json',ROOT/FILE]
    states=[json.loads(p.read_text()) if p.suffix=='.json' else decode(p.read_text()) for p in paths if p.exists()]
    if states:return max(states,key=lambda d:d['updatedAt'])
    return dict(days=json.loads((ROOT/'seed/spxw.json').read_text()),updatedAt=0)

def save(doc):
    dt=[r['date'] for r in doc['days']]
    if dt!=sorted(set(dt)):raise ValueError('non-unique session')
    doc['updatedAt']=int(time.time())
    tmp=STATE/'spxw.tmp'
    tmp.write_text(json.dumps(doc,ensure_ascii=False,allow_nan=False))
    tmp.replace(STATE/'spxw.json')

def get(url):
    r=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=(4,6))
    r.raise_for_status()
    return r

def closes():
    data=get('https://cdn.cboe.com/api/global/us_indices/daily_prices/SPX_History.csv')
    return {datetime.strptime(r['DATE'],'%m/%d/%Y').date().isoformat():float(r['SPX'])
            for r in csv.DictReader(io.StringIO(data.text)) if r['SPX']}

def bars(code,day):
    r=get('https://query1.finance.yahoo.com/v8/finance/chart/%5E'+code+'?interval=5m&range=5d')
    data=r.json()['chart']['result'][0]
    q=data['indicators']['quote'][0];ts=data['timestamp']
    def value(clock,col):
        i=ts.index(stamp(day,clock))
        return round(float(q[col][i]),2)
    if code=='VIX1D':return value('09:30','open')
    if ts[-1]<stamp(day,'13:30'):raise ValueError('SPX not current')
    return value('11:25','close'),value('13:25','close')

def signals(day,previous):
    with ThreadPoolExecutor(3) as pool:
        s=pool.submit(bars,'GSPC',day)
        v=pool.submit(bars,'VIX1D',day)
        prev=pool.submit(closes)
        return decide(day,prev.result()[previous],*s.result(),v.result())

class Futu:
    def __enter__(self):
        # SDK logging uses HOME. Keep that change local to the quote subprocess.
        os.environ['HOME']=str(STATE)
        import futu
        self.f=futu
        self.q=futu.OpenQuoteContext(host='127.0.0.1',port=11111,ai_type=1)
        return self
    def __exit__(self,*exc):self.q.close()
    def sessions(self,start,end):
        status,rows=self.q.request_trading_days("US",start,end)
        if status or not rows:raise RuntimeError("no Futu calendar")
        return {r['time']:r['trade_date_type'] for r in rows}
    def market_clock(self,at):
        # Fresh US tape guard only. SPY never substitutes for SPX in V6.
        status,rows=self.q.get_market_snapshot(['US.SPY'])
        if status or len(rows)!=1:raise ValueError('no US tape')
        ts=datetime.fromisoformat(rows.iloc[0].update_time).replace(tzinfo=ET)
        if not -10<=(at-ts).total_seconds()<=90:raise ValueError('delayed US tape')
        return int(ts.timestamp())
    def quote(self,d):
        pack=[]
        for code,action in legs(d):
            leg=self.f.OptionStrategyLeg()
            leg.code=code;leg.action=action;leg.quantity=1.
            pack.append(leg)
        status,rows=self.q.get_option_strategy_analysis(pack)
        if status or len(rows)!=1:raise ValueError("no combination quote")
        q=rows.iloc[0]
        if q.option_strategy!=('IRON_CONDOR' if d['kind']=='IC' else 'SPREAD'):
            raise ValueError("wrong combination")
        bid,ask=round(float(q.bid1),4),round(float(q.ask1),4)
        if not 0<=bid<=ask<=5 or ask==0:raise ValueError("invalid bid / ask")
        return bid,ask

def update(doc,at,feed,clock=now):
    day=at.date().isoformat(); t=at.strftime('%H:%M')
    days=doc['days']
    # Recover unrecorded sessions without manufacturing retrospective executions.
    if doc.get('checked')!=day:
        since=max(datetime.fromisoformat(days[-1]['date']).date(),at.date()-timedelta(days=300))
        sessions=feed.sessions((since-timedelta(days=12)).isoformat(),day)
        for date,typ in sorted(sessions.items()):
            if days[-1]['date']<date<day and date>=LIVE:
                days.append(dict(date=date,status='missed' if typ=='WHOLE' else 'half'))
        doc.update(checked=day,session=sessions.get(day,'CLOSED'),previous=max(x for x in sessions if x<day))
    pending=[r for r in days if r['status']=='open' and (r['date']<day or t>='16:10')]
    if pending:
        official=closes()
        for d in pending:
            if d['date'] in official:
                d.update(settle(d,official[d['date']]))
    if day<LIVE or doc['session']=='CLOSED':return
    current=days[-1] if days[-1]['date']==day else None
    if not current:
        if doc['session']!='WHOLE':
            days.append(dict(date=day,status='half'));return
        if t<'13:30':return
        if t>'13:30':
            days.append(dict(date=day,status='missed'));return
        if any(d['status']=='open' for d in days):
            days.append(dict(date=day,status='unsettled'));return
        tape=feed.market_clock(at)
        current=signals(day,doc['previous'])
        current['tape']=tape
        if current['status']=='signal':
            bid,ask=feed.quote(current)
            when=clock()
            if when.date()!=at.date() or when.strftime('%H:%M')!='13:30':
                raise ValueError('quote outside window')
            current.update(bid=bid,ask=ask,quoted=int(when.timestamp()))
            if bid>0:
                current=enter(current,bid,balance(days),int(when.timestamp()),'futu')
            else:current.update(status='no_bid')
        days.append(current)
    elif current['status']=='open' and '13:30'<t<'16:00':
        bid,ask=feed.quote(current)
        when=clock()
        if when.date()==at.date() and when.strftime('%H:%M')<'16:00':
            current.update(mark=ask,markBid=bid,marked=int(when.timestamp()))

def due(doc,at):
    day=at.date().isoformat()
    if doc.get('checked')!=day:return True
    last=doc['days'][-1]
    minute=at.hour*60+at.minute
    if any(r['status']=='open' and (r['date']<day or minute>=970) for r in doc['days']):
        return minute%5==0
    if doc.get('session')!='WHOLE':return False
    if last['date']!=day:return minute>=810
    return last['status']=='open' and 810<minute<960 and minute%5==0

def once():
    doc=read()
    before=encode(doc)
    with Futu() as feed:update(doc,now(),feed)
    if encode(doc)!=before:save(doc)
    print(doc['checked'],doc['session'],doc['days'][-1]['status'],balance(doc['days']),flush=True)

def publish(doc):
    # Same non-forced Git publication pattern as live.py, own file and temporary index.
    from live import git, BRANCH, REMOTE
    git("fetch","--no-tags","--quiet","origin",BRANCH+":"+REMOTE)
    head=git("rev-parse",REMOTE)
    prior=decode(git("show",head+":"+FILE))
    if prior['updatedAt']>=doc['updatedAt']:return
    if not all(x in doc['days'] for x in prior['days'] if x['status']!='open'):
        raise ValueError('remote SPXW ledger diverged')
    blob=git("hash-object","-w","--stdin",data=encode(doc))
    with tempfile.TemporaryDirectory() as folder:
        idx=Path(folder)/'index'
        git('read-tree',head,index=idx)
        git('update-index','--cacheinfo','100644',blob,FILE,index=idx)
        tree=git('write-tree',index=idx)
    commit=git('commit-tree',tree,'-p',head,'-m','SPXW paper '+doc['checked'])
    git("push","--quiet","origin",commit+":"+BRANCH)
    logging.info('published %s',commit[:10])
    if (git('branch','--show-current')=='main' and git('rev-parse','HEAD')==head and
        not git('status','--porcelain','--untracked-files=no')):
        git('merge','--ff-only','--quiet',commit)

def loop(send):
    handler=TimedRotatingFileHandler(STATE/'spxw.log',when='midnight',backupCount=30)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[handler])
    with (STATE/'spxw.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        lock.seek(0);lock.truncate();lock.write(str(os.getpid())+'\n');lock.flush()
        logging.info('SPXW started pid=%s publish=%s',os.getpid(),send)
        published=0;last_tick=None;next_try=0
        while True:
            try:
                at=now()
                fast=at.strftime('%H:%M')=='13:30'
                tick=int(at.timestamp())//(10 if fast else 60)
                doc=read()
                if tick!=last_tick and due(doc,at):
                    last_tick=tick
                    job=subprocess.run([sys.executable,str(ROOT/'spxw_live.py'),'--once'],
                                       timeout=24,capture_output=True,text=True)
                    logging.info('tick %s %s',job.returncode,(job.stdout+job.stderr)[-400:])
                    doc=read()
                if send and doc['updatedAt']>published and time.time()>=next_try and not (at.hour==13 and (at.minute==29 or (at.minute==30 and doc['days'][-1]['date']!=at.date().isoformat()))):
                    next_try=time.time()+60
                    publish(doc);published=doc['updatedAt']
            except Exception:
                logging.exception('SPXW task failed')
                time.sleep(5 if now().strftime('%H:%M')=='13:30' else 30)
            time.sleep(2)
if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--once',action='store_true')
    args.add_argument('--publish',action='store_true')
    args.add_argument('--export',action='store_true')
    flags=args.parse_args()
    STATE.mkdir(exist_ok=True,mode=0o700)
    if flags.export:(ROOT/FILE).write_text(encode(read()))
    elif flags.once:once()
    else:loop(flags.publish)
