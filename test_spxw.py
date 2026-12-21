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

class TestMinuteLoop(unittest.TestCase):
    def test_regular_session_and_dst(self):
        for dt in ('2026-12-21T14:29:00+00:00','2026-12-21T21:00:00+00:00',
                   '2026-12-24T15:00:00+00:00','2026-12-25T15:00:00+00:00',
                   '2026-12-26T15:00:00+00:00','2027-07-05T15:00:00+00:00'):
            self.assertFalse(job.regular(datetime.fromisoformat(dt)),dt)
        for dt in ('2026-12-21T14:30:00+00:00','2027-07-06T13:30:00+00:00'):
            self.assertTrue(job.regular(datetime.fromisoformat(dt)),dt)

    def test_after_hours_no_sdk(self):
        d=enter(decide(DAY,7200,7200,7200,15),1.20,1000,stamp(DAY,'13:30'),'futu')
        doc={'days':[d],'checked':DAY,'session':'WHOLE'}
        with patch.object(job,'now',return_value=clock('16:10')),patch.object(job,'Futu') as sdk, \
             patch.object(job,'read',return_value=doc),patch.object(job,'save'), \
             patch.object(job,'closes',return_value={DAY:7200}):
            job.once()
            sdk.assert_not_called()
            self.assertEqual(d['status'],'closed')
            self.assertEqual(d['pnl'],112)

    def test_offline_heartbeat(self):
        doc={'checked':DAY,'session':'WHOLE','days':[{'date':'2026-12-18','status':'flat'}]}
        with patch.object(job,'read',return_value=doc),patch.object(job,'save') as save, \
             patch.object(job.subprocess,'run') as proc:
            for hm in ['07:21','07:22']:
                self.assertEqual(job.minute(clock(hm))['heartbeat'],stamp(DAY,hm))
            proc.assert_not_called()
            self.assertEqual(save.call_count,2)

    def test_each_minute_with_position(self):
        d=enter(decide(DAY,7200,7200,7200,15),1.20,1000,stamp(DAY,'13:30'),'futu')
        doc={'checked':DAY,'verified':DAY,'session':'WHOLE','days':[d]}
        feed=Mock()
        feed.quote.return_value=(1.1,1.3)
        for hm in ['13:31','13:32','13:32','15:59']:
            at=clock(hm)
            self.assertTrue(job.due(doc,at))
            job.update(doc,at,feed,lambda:at)
        self.assertEqual(len(d['marks']),3)
        self.assertFalse(job.need_feed(doc,clock('16:00')))
        self.assertFalse(job.due(doc,clock('16:00')))
        self.assertTrue(job.due(doc,clock('16:10')))
        self.assertFalse(job.need_feed(doc,clock('16:10')))

    def test_preopen_and_verified_no_position(self):
        doc={'days':[{'date':'2026-12-18','status':'flat'}]}
        job.update(doc,clock('08:00'),None)
        self.assertEqual(doc['previous'],'2026-12-18')
        self.assertTrue(job.need_feed(doc,clock('09:30')))
        doc.update(verified=DAY)
        self.assertFalse(job.need_feed(doc,clock('13:29')))
        self.assertTrue(job.need_feed(doc,clock('13:30')))
        self.assertFalse(job.need_feed(doc,clock('13:31')))
        job.update(doc,clock('13:31'),None)
        self.assertEqual(doc['days'][-1]['status'],'missed')
