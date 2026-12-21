"""Bounded scheduler fallback. Shares the daemon's lock, paper state and publication."""
import fcntl
import subprocess
import sys
import time
from spxw_live import ROOT, STATE, now, read, publish, balance, stamp

def run():
    STATE.mkdir(exist_ok=True,mode=0o700)
    day=now().date().isoformat()
    target=stamp(day,'13:30')
    at=time.time()
    if now().weekday()>=5 or at<target-600 or target+1800<at<stamp(day,'16:10'):
        print('Outside US decision / settlement window',day)
        return
    if at<target:time.sleep(max(0,target+1-time.time()))
    settlement=time.time()>=stamp(day,'16:10')
    # Poll through the decision minute, including recovery if the daemon stopped.
    deadline=time.time()+120 if settlement else max(target+68,time.time()+30)
    while True:
        doc=read()
        latest=doc['days'][-1]
        if doc.get('checked')==day and (doc['session']=='CLOSED' or latest['date']==day):
            if not settlement or not any(d['status']=='open' for d in doc['days']):break
        with (STATE/'spxw.lock').open('a+') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:pass
            else:
                try:
                    subprocess.run([sys.executable,str(ROOT/'spxw_live.py'),'--once'],timeout=23,check=True)
                except (subprocess.TimeoutExpired,subprocess.CalledProcessError):
                    print('Quote or settlement not ready',flush=True)
        if time.time()>=deadline:break
        time.sleep(4 if not settlement else 15)
    doc=read()
    latest=doc['days'][-1]
    print(day,doc.get('session'),latest['date'],latest['status'],balance(doc['days']))
    for i in range(3):
        try:publish(doc);break
        except RuntimeError:
            if i==2:raise
            time.sleep(7)
    if doc.get('checked')!=day or (doc['session']=='WHOLE' and latest['date']!=day):
        raise RuntimeError('Session not processed')
    if settlement and any(d['status']=='open' for d in doc['days']):
        raise RuntimeError('Awaiting official close, retry in next window')
if __name__=='__main__':run()
