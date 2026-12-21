"""Verify against the research ledger. Only Dec 15–18 may use estimated backfill."""
import csv,json
from pathlib import Path
from spxw import START,LIVE,decide,enter,settle,stamp,balance
ROOT=Path(__file__).resolve().parent
def make(path):
    with open(path/'data/2026.csv') as f:
        inputs={r['date']:r for r in csv.DictReader(f)}
    history=[];seed=[]
    with open(path/'out/daily.csv') as f:
        for r in csv.DictReader(f):
            day=r['date']
            if r['period']!='2026' or r['strategy']!='V6' or day>=LIVE:continue
            a=inputs[day]
            d=decide(day,*[float(a[k]) for k in ('prev','s11','s13','vixopen')])
            if d['status']=='signal':
                assert r['kind']==d['kind']
                for leg in ('call','put'):
                    if leg in d:assert float(r['sell_'+leg])==d[leg]
                d=enter(d,float(r['credit']),balance(seed if day>=START else history),stamp(day,'13:30'),'model')
                d=settle(d,float(a['SPX']))
                assert d['pnl']==float(r['pnl'])
            else:assert r['status']=='flat'
            if day>=START:seed.append(d)
            elif day<='2026-12-13':history.append(d)
    assert len(seed)==4 and balance(seed)==1393
    (ROOT/'seed/spxw.json').write_text(json.dumps(seed,indent=2)+'\n')
    (ROOT/'docs/spxw-history.js').write_text('window.spxHistory='+json.dumps(history,separators=(',',':'))+';\n')
if __name__=='__main__':make(ROOT.parent/'spxw_0dte/v6')
