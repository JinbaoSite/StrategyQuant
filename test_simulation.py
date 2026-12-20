"""Offline execution and publication checks for the one-minute simulation."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import requests

import build_site
from engine import Account, HOUR, STEP, FEE_RATE
import live
import runner


PARAMS = dict(cadence=8, duration=48, threshold=1, leverage=5, risk=.04,
              stop_atr=2, brake=.25, reward=4, trail=3)


def tick(account, t, *, low=99, high=101, close=100, rate=0, score=2):
    bars = np.array([[100, high, low, close, rate, 1.0]] * 2)
    return account.step(t, bars, bars, np.array([score, 0.]), PARAMS, 0., interval=STEP)


class MinuteTests(unittest.TestCase):
    def test_entry_stop_and_no_reentry_during_same_hour(self):
        account = Account()
        self.assertGreater(tick(account, 0)["entry_quantity"], 0)
        self.assertEqual(tick(account, STEP, low=97)["exit_reason"], "stop")
        for t in range(2*STEP, 8*HOUR, STEP):
            self.assertEqual(tick(account, t)["entry_quantity"], 0)
        self.assertGreater(tick(account, 8*HOUR)["entry_quantity"], 0)

    def test_target_and_stop_are_evaluated_in_time_order(self):
        account = Account()
        tick(account, 0)
        self.assertEqual(tick(account, STEP, high=110)["exit_reason"], "target")
        self.assertEqual(tick(account, 2*STEP, low=95)["exit_reason"], "")

    def test_trailing_stop_updates_only_at_hour_end(self):
        account = Account()
        tick(account, 0, close=103, high=104)
        self.assertEqual(account.stop, 98)
        tick(account, HOUR-STEP, close=103, high=104)
        self.assertEqual(account.stop, 100)

    def test_funding_applied_only_once(self):
        first = 8*HOUR
        clock = np.arange(first, first+HOUR, STEP)
        bars = pd.DataFrame(dict(t=clock, o=100, h=101, l=99, c=100, v=2))
        rates = pd.DataFrame([dict(t=first, r='0.001')])
        with patch.object(runner, 'get', side_effect=[bars, rates]):
            frame = runner.download('BTC_USDT', first, first+HOUR)
        account = Account()
        tick(account, 0)
        size = account.quantity
        for row in frame.itertuples():
            tick(account, row.t, rate=row.rate)
        self.assertAlmostEqual(account.funding, size*100*.001)
        self.assertAlmostEqual(account.fees, size*100*FEE_RATE)

    def test_failed_fetch_never_replaces_snapshot(self):
        with patch.object(build_site, 'simulate', side_effect=requests.Timeout), \
                patch.object(build_site.time, 'sleep'), patch.object(build_site, 'write') as write:
            with self.assertRaises(requests.Timeout):
                build_site.update({})
            write.assert_not_called()

    def test_missing_minute_rejected(self):
        with self.assertRaises(ValueError):
            runner.validate(pd.DataFrame({'t':[0,2*STEP]}), np.arange(0,3*STEP,STEP))


class PublicationTests(unittest.TestCase):
    def test_cutover_preserves_legacy_clock(self):
        end = runner.MINUTE_START + STEP*3
        stamps = runner.timeline(end)
        self.assertEqual(STEP, 60)
        self.assertEqual(stamps[-4:], [runner.MINUTE_START-300, runner.MINUTE_START,
                                      runner.MINUTE_START+60, runner.MINUTE_START+120])
        for symbol in ('BTC_USDT', 'ETH_USDT'):
            seed = pd.read_csv(runner.ROOT / 'seed' / (symbol+'-5m.csv'))
            runner.validate(seed, stamps[:-3])

    def test_same_minute_and_out_of_order_never_republished(self):
        pub = live.Publisher()
        pub.head, pub.end = "existing", 3600
        with patch.object(live, "git") as git:
            for end in [3600, 3540]:
                pub.publish({"end":end}, "{}")
            git.assert_not_called()

    def test_push_error_resyncs_on_retry(self):
        pub = live.Publisher()
        pub.head, pub.end = "existing", 3600
        with patch.object(live, "git", side_effect=["blob","tree","commit",RuntimeError()]):
            with self.assertRaises(RuntimeError):
                pub.publish({"end":3660}, "{}")
        self.assertIsNone(pub.head)
        self.assertEqual(pub.end, 3600)

    def test_real_git_restart_and_index_isolation(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(live, 'ROOT', Path(folder)):
            origin = Path(folder) / 'origin.git'
            subprocess.run(['git','init','--bare','-q',origin],check=True)
            live.git('init','-q')
            live.git('config','user.email','test@example.org')
            live.git('config','user.name','Test')
            live.git('remote','add','origin',str(origin))
            (Path(folder)/'unrelated').write_text('private')
            live.git('add','unrelated')
            for end in [3600, 3600, 3660]:
                snap = {"end": end}
                live.Publisher().publish(snap, json.dumps(snap))
            ref = 'refs/remotes/origin/live'
            self.assertEqual(live.git('rev-list','--count',ref),'2')
            self.assertEqual(live.git('ls-tree','--name-only',ref),'simulation.json')
            self.assertEqual(live.git('ls-files'),'unrelated')
            self.assertEqual(json.loads(live.git('show',ref+':simulation.json'))['end'],3660)

    def test_incomplete_result_cannot_be_pushed(self):
        with patch.object(live.time,'time',return_value=3676), \
                patch.object(build_site, 'load_reports', return_value={}), \
                patch.object(build_site, 'simulate', return_value={'items':{},'end':3660}) as sim, \
                patch.object(live.Publisher, 'publish') as push:
            with self.assertRaises(ValueError):
                live.tick(live.Publisher())
            sim.assert_called_once_with({},3660)
            push.assert_not_called()


if __name__ == '__main__':
    unittest.main()
