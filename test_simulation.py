"""Offline execution and publication checks for the five-minute simulation."""
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import requests

import build_site
from engine import Account, HOUR, STEP, FEE_RATE
import runner


PARAMS = dict(cadence=8, duration=48, threshold=1, leverage=5, risk=.04,
              stop_atr=2, brake=.25, reward=4, trail=3)


def tick(account, t, *, low=99, high=101, close=100, rate=0, score=2):
    bars = np.array([[100, high, low, close, rate, 1.0]] * 2)
    return account.step(t, bars, bars, np.array([score, 0.]), PARAMS, 0., interval=STEP)


class FiveMinuteTests(unittest.TestCase):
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

    def test_missing_five_minutes_rejected(self):
        with self.assertRaises(ValueError):
            runner.validate(pd.DataFrame({'t':[0,2*STEP]}), np.arange(0,3*STEP,STEP))


if __name__ == '__main__':
    unittest.main()
