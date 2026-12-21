"""Read-only Futu paper accounting used by the live.py options thread."""
from contextlib import nullcontext
import socket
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
SESSIONS=json.loads((ROOT/'seed/us-sessions.json').read_text())

def regular(at):
    local=at.astimezone(ET)
    return (SESSIONS.get(local.date().isoformat())=='WHOLE'
            and '09:30'<=local.strftime('%H:%M')<'16:00')

def session_status(at,doc):
    day=at.date().isoformat()
    if not '2026-01-01'<=day<='2032-12-31':return 'calendar'
    typ=doc.get('session') if doc.get('checked')==day else SESSIONS.get(day,'CLOSED')
    if typ!='WHOLE':return 'closed' if typ=='CLOSED' else 'half'
    if at.hour*60+at.minute<570:return 'pre'
    if at.hour>=16:return 'post'
    return 'open'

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
        if not regular(now()):raise RuntimeError('outside full market session')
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
        if not regular(now()) or now().date().isoformat()!=d['date']:raise ValueError('outside quote window')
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
    if doc.get('checked')!=day or (feed is not None and doc.get('verified')!=day):
        since=max(datetime.fromisoformat(days[-1]['date']).date(),at.date()-timedelta(days=300))
        start=(since-timedelta(days=12)).isoformat()
        if feed is None:
            sessions={k:v for k,v in SESSIONS.items() if start<=k<=day}
        else:
            sessions=feed.sessions(start,day)
            doc['verified']=day
        for date,typ in sorted(sessions.items()):
            if days[-1]['date']<date<day and date>=LIVE:
                days.append(dict(date=date,status='missed' if typ=='WHOLE' else 'half'))
        doc.update(checked=day,session=sessions.get(day,'CLOSED'),previous=max((x for x in sessions if x<day),default=None))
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
            days.append(dict(date=day,status='half',recorded=int(at.timestamp())));return
        if t<'13:30':return
        if t>'13:30':
            days.append(dict(date=day,status='missed',recorded=int(at.timestamp())));return
        if any(d['status']=='open' for d in days):
            days.append(dict(date=day,status='unsettled',recorded=int(at.timestamp())));return
        if feed is None:return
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
                current['marks']=[[int(when.timestamp()),bid,ask]]
                current=enter(current,bid,balance(days),int(when.timestamp()),'futu')
            else:current.update(status='no_bid')
        days.append(current)
    elif feed is not None and current['status']=='open' and '13:30'<t<'16:00':
        bid,ask=feed.quote(current)
        when=clock()
        if when.date()==at.date() and when.strftime('%H:%M')<'16:00':
            ts=int(when.timestamp())
            current.update(mark=ask,markBid=bid,marked=ts)
            marks=current.setdefault('marks',[])
            if marks and marks[-1][0]//60==ts//60:marks.pop()
            marks.append([ts,bid,ask])

def need_feed(doc,at):
    if not regular(at):return False
    day=at.date().isoformat()
    if doc.get('verified')!=day:return True
    if doc.get('session')!='WHOLE':return False
    last=doc['days'][-1]
    if last['date']!=day:return at.strftime('%H:%M')=='13:30'
    return last['status']=='open' and at.strftime('%H:%M')>'13:30'

def due(doc,at):
    day=at.date().isoformat()
    if doc.get('checked')!=day or need_feed(doc,at):return True
    if doc.get('session')=='WHOLE' and doc['days'][-1]['date']!=day and at.strftime('%H:%M')>'13:30':
        return True
    return at.minute%5==0 and any(r['status']=='open' and
        (r['date']<day or at.strftime('%H:%M')>='16:10') for r in doc['days'])

def once():
    doc=read()
    at=now()
    # After-hours settlement and calendar bookkeeping never construct an SDK context.
    with (Futu() if need_feed(doc,at) else nullcontext()) as feed:
        update(doc,at,feed)
    doc['dataAt']=int(time.time())
    save(doc)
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

def minute(at):
    doc=read()
    ok=True
    if due(doc,at):
        for retry in range(3):
            try:
                job=subprocess.run([sys.executable,str(ROOT/'spxw_live.py'),'--once'],
                                   timeout=20,capture_output=True,text=True)
                ok=job.returncode==0
                if not ok:logging.warning('data failed %s',job.stderr[-350:])
            except subprocess.TimeoutExpired:
                ok=False
                logging.warning('data timeout')
            if ok or now().strftime('%H:%M')!='13:30':break
            time.sleep(2)
        doc=read()
    doc.update(heartbeat=int(at.timestamp()),market=session_status(at,doc),healthy=ok)
    save(doc)
    logging.getLogger('spxw').info('minute %s market=%s ok=%s balance=%.2f',at.strftime('%Y-%m-%d %H:%M ET'),
                 doc['market'],ok,balance(doc['days']))
    return doc

def notify_service(address, message):
    """Keep the watchdog tied to actual ledger progress, not process existence."""
    if not address:
        return
    if address.startswith('@'):
        address='\0'+address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.settimeout(1)
        sock.sendto(message.encode(),address)

def loop(send):
    # Do not pass the supervisor socket to SDK or publication subprocesses.
    supervisor=os.environ.pop('NOTIFY_SOCKET',None)
    ready=False
    handler=TimedRotatingFileHandler(STATE/'spxw.log',when='midnight',backupCount=30)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[handler])
    with (STATE/'spxw.lock').open('a+') as lock, ThreadPoolExecutor(1) as pool:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            logging.error('Another SPXW worker holds the paper ledger')
            raise SystemExit(75)
        lock.seek(0);lock.truncate();lock.write(str(os.getpid())+'\n');lock.flush()
        logging.info('SPXW started pid=%s publish=%s',os.getpid(),send)
        pending=None
        last_slot=None
        while True:
            at=now()
            try:
                doc=minute(at)
                if supervisor:
                    status=f"STATUS={at:%F %H:%M ET} {doc['market']} data_ok={doc['healthy']}"
                    notify_service(supervisor,('' if ready else 'READY=1\n')+'WATCHDOG=1\n'+status)
                    ready=True
                # Stagger pushes relative to Gate. Never let Git block a quote.
                slot=(int(at.timestamp())-120)//300
                if pending and pending.done():
                    if pending.exception():
                        logging.error('publication failed: %s',pending.exception())
                        last_slot=None
                    pending=None
                if send and not pending and slot!=last_slot:
                    pending=pool.submit(publish,doc)
                    last_slot=slot
            except Exception:
                logging.exception('SPXW minute failed')
            time.sleep(60-(time.time()-4)%60)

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
