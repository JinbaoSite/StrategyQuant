"""SPXW V6 paper accounting. A package is always opened and settled as one unit."""
import math
from datetime import datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
START = "2026-12-15"
LIVE = "2026-12-21"

def stamp(day, hour="16:00"):
    return int(datetime.fromisoformat(day+'T'+hour).replace(tzinfo=ET).timestamp())

def decide(day, prev, a, s, v):
    if not all(math.isfinite(x) and x > 0 for x in (prev,a,s,v)):
        raise ValueError("invalid index input")
    u = s*v/100*math.sqrt(2.5/6.5/252)
    d = dict(date=day, prev=prev, a=a, spot=s, vix=v, unit=round(u,6))
    def k(sign, distance):
        return 5*math.floor((s+sign*distance*u)/5+.5)
    if s-prev > u and abs(s-a)<=.5*u:
        d.update(kind="C", call=k(1,.4))
    elif a>=prev and s-a>.5*u:
        d.update(kind="P", put=k(-1,.4))
    elif abs(s-prev)<=.5*u and abs(s-a)<=.35*u:
        d.update(kind="IC", put=k(-1,.6), call=k(1,.6))
    else:
        return dict(d,status="flat")
    d.update(fee=8 if d["kind"]=="IC" else 4,status="signal")
    return d

def legs(d):
    # Quote the inverse (debit) combination. Selling it earns bid1.
    code = "US.SPXW"+d["date"][2:].replace("-","")
    for key,cp,step in (("put","P",-5),("call","C",5)):
        if key in d:
            yield code+cp+str(d[key]*1000),"BUY"
            yield code+cp+str((d[key]+step)*1000),"SELL"

def enter(d, credit, cash, when, source):
    if d["status"]!="signal" or not 0 < credit < 5:
        raise ValueError("invalid entry")
    risk=round(500-100*credit+d["fee"],2)
    return dict(d,credit=credit,source=source,risk=risk,start=when,
                status="open" if risk<=cash else "cash")

def settle(d, close):
    if d["status"]!="open" or not math.isfinite(close) or close<=0:
        raise ValueError("invalid settlement")
    amount=max(0,d.get("put",0)-close,close-d.get("call",close))
    debit=round(min(5,amount),2)
    pnl=round(100*(d["credit"]-debit)-d["fee"],2)
    return dict(d,status="closed",close=close,payout=debit,pnl=pnl,end=stamp(d["date"]))

def balance(days):
    return round(1000+sum(x.get("pnl",0) for x in days),2)
