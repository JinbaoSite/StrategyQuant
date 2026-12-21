import unittest
from unittest.mock import Mock, patch
from datetime import datetime
import spxw_live as job
from spxw import ET, decide, enter, settle, legs, balance, stamp

DAY='2026-12-21'

def clock(h='13:30'):
    return datetime.fromisoformat(DAY+'T'+h).replace(tzinfo=ET)

class TestSPXW(unittest.TestCase):
    def setUp(self):
        self.doc={'days':[{'date':'2026-12-18','status':'flat'}]}
        self.feed=Mock()
        self.feed.sessions.return_value={'2026-12-18':'WHOLE',DAY:'WHOLE'}
        self.feed.market_clock.return_value=stamp(DAY,'13:30')
        self.feed.quote.return_value=(1.25,1.65)
        self.order=decide(DAY,7200,7200,7200,15)
    def test_credit_and_expiry(self):
        self.assertEqual(self.order['kind'],'IC')
        self.assertEqual(list(legs(self.order)),[
            ('US.SPXW261221P7175000','BUY'),('US.SPXW261221P7170000','SELL'),
            ('US.SPXW261221C7225000','BUY'),('US.SPXW261221C7230000','SELL')])
        with patch.object(job,'signals',return_value=self.order):
            for _ in range(2):job.update(self.doc,clock(),self.feed,clock)
        self.feed.quote.assert_called_once()
        x=self.doc['days'][-1]
        self.assertEqual(x['risk'],383)
        self.assertEqual(settle(x,7174)['pnl'],17)
        self.assertEqual(settle(x,7227)['pnl'],-83)
        self.assertEqual(settle(x,7200)['pnl'],117)
        for px in [7000,7300]:self.assertEqual(settle(x,px)['pnl'],-383)
        with patch.object(job,'closes',return_value={}):
            job.update(self.doc,clock('16:15'),self.feed)
            self.assertEqual(x['status'],'open')
        with patch.object(job,'closes',return_value={DAY:7200}):
            for _ in range(2):job.update(self.doc,clock('16:20'),self.feed)
        self.assertEqual(balance(self.doc['days']),1117)
    def test_no_backfill_or_late_fill(self):
        with patch.object(job,'signals',return_value=self.order):
            with self.assertRaises(ValueError):job.update(self.doc,clock(),self.feed,lambda:clock('13:31'))
        job.update(self.doc,clock('13:31'),self.feed)
        self.assertEqual(self.doc['days'][-1]['status'],'missed')
    def test_half_day(self):
        self.feed.sessions.return_value[DAY]='MORNING'
        job.update(self.doc,clock(),self.feed)
        self.feed.quote.assert_not_called()
        self.assertEqual(self.doc['days'][-1]['status'],'half')
    def test_vertical(self):
        for d,level in [(decide(DAY,7000,7200,7200,15),7500),(decide(DAY,7000,7100,7200,15),6800)]:
            self.assertEqual(len(list(legs(d))),2)
            self.assertEqual(enter(d,1.2,383,0,'futu')['status'],'cash')
            self.assertEqual(settle(enter(d,1.2,384,0,'futu'),level)['pnl'],-384)
    def test_zero_bid(self):
        self.feed.quote.return_value=(0,1.1)
        with patch.object(job,'signals',return_value=self.order):job.update(self.doc,clock(),self.feed,clock)
        self.assertEqual(self.doc['days'][-1]['status'],'no_bid')
    def test_published_seed(self):
        doc=job.decode((job.ROOT/job.FILE).read_text())
        self.assertEqual(balance(doc['days'][:4]),1393)
        self.assertTrue(all(d.get('source')!='model' for d in doc['days'][4:]))
