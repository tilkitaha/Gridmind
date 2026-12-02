"""Engine checks: agents, live ledger, finance, and the recorded June numbers."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from gridmind_lab.engine import agents as ag
from gridmind_lab.engine import finance, live
from gridmind_lab.engine.simulation import DEFAULT, simulate_day, summarize_period

T = 96


def matrix(days, seed=0):
    rng = np.random.default_rng(seed)
    base = 80 + 60 * np.sin(np.linspace(-np.pi / 2, 3 * np.pi / 2, T))
    return pd.DataFrame([base + rng.normal(0, 15, T) for _ in days], index=pd.DatetimeIndex(days))


class EngineTests(unittest.TestCase):
    def test_daily_report_on_a_first_day_with_waiting_agents(self):
        from gridmind_lab.engine import report
        hist = matrix(pd.date_range('2026-06-28', '2026-06-29'), seed=3)     # two days: only "yesterday" works
        day = pd.Timestamp('2026-06-30')
        real = matrix([day], seed=4).iloc[0].to_numpy()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(live, 'refuse_reserved', lambda a, b: None):
            path, folder = Path(d) / 'ledger.jsonl', Path(d) / 'days'
            folder.mkdir()
            ts = pd.date_range('2026-06-29 22:00', periods=96, freq='15min', tz='UTC')      # 30 June, Warsaw time
            pd.DataFrame({'timestamp_utc': ts.strftime('%Y-%m-%dT%H:%M:%SZ'), 'value_eur_mwh': real}).to_csv(
                folder / '2026-06-30.csv', index=False)
            live.commit(day, now=live.gate(day) - pd.Timedelta(hours=1), ledger=path, hist=hist)
            live.score(day, real, 'sha', ledger=path)
            pdf = report.daily(day, ledger=path, out=Path(d), prices=folder)
            self.assertGreater(pdf.stat().st_size, 20_000)
            chain = live.read(path)
            scores, first = report.tables(chain)
            today = scores.set_index('agent')['eur']
            text = report.status_text(chain, True, [], day, day + pd.Timedelta(days=1), [],
                                      {e['agent']: e['reason'] for e in chain if e['kind'] == 'skip'}, 1, 15)
            self.assertIn('waiting for enough price history', text)
            self.assertIn('14 days to go', text)
            summary = report.summary_text(day, today, [a for a in today.index if a != 'ceiling'],
                                          today['ceiling'], today, today, first, chain)
            self.assertIn("yesterday's prices", summary)
        self.assertEqual(report.us_date('2026-10-26', weekday=True), 'Monday, October 26, 2026')
        self.assertEqual(report.us_clock(79), '7:45 PM')
        self.assertEqual(report.euro(-1234.5), '-€1,234.50')

    def test_reserved_gap_delays_each_forecast(self):
        hist = matrix(pd.date_range('2025-10-01', '2026-06-30').append(pd.date_range('2026-11-01', '2026-11-08')))
        self.assertEqual(set(ag.forecasts(hist, '2026-11-02')), {'yesterday'})
        self.assertEqual(set(ag.forecasts(hist, '2026-11-08')), {'yesterday', 'profile', 'lear'})

    def test_live_ledger_equals_simulation_and_detects_changes(self):
        hist = matrix(pd.date_range('2026-03-01', '2026-06-30'), seed=1)
        day = pd.Timestamp('2026-06-30')
        real = matrix([day], seed=9).iloc[0].to_numpy()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(live, 'refuse_reserved', lambda a, b: None):
            path = Path(d) / 'ledger.jsonl'
            with self.assertRaises(PermissionError):
                live.commit(day, now=live.gate(day), ledger=path, hist=hist)
            live.commit(day, now=live.gate(day) - pd.Timedelta(hours=1), ledger=path, hist=hist)
            with self.assertRaises(FileExistsError):
                live.commit(day, now=live.gate(day) - pd.Timedelta(hours=1), ledger=path, hist=hist)
            live.score(day, real, 'sha', ledger=path)
            lab = simulate_day(day, real, DEFAULT, fc=ag.forecasts(hist, day))
            for e in live.read(path):
                if e['kind'] in ('score', 'bound'):
                    self.assertAlmostEqual(e['eur'], lab['agents'][e['agent']]['total_eur'], places=5)
            self.assertEqual(live.verify(path), (True, []))
            lines = path.read_text(encoding='utf-8').splitlines()
            e = json.loads(lines[1])
            e['power_mw'][10] += 0.5
            lines[1] = json.dumps(e, sort_keys=True, separators=(',', ':'))
            path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
            self.assertFalse(live.verify(path)[0])
        with self.assertRaises(PermissionError):
            live.commit(pd.Timestamp('2026-07-15'), hist=hist)

    def test_next_delivery_day_on_clock_change_days(self):
        for now, expected in [('2026-10-25 11:00', '2026-10-26'), ('2026-10-25 13:00', '2026-10-27'),
                              ('2027-03-28 11:00', '2027-03-29'), ('2026-10-24 23:30', '2026-10-26')]:
            t = pd.Timestamp(now, tz='Europe/Warsaw').tz_convert('UTC')
            self.assertEqual(live.next_delivery_day(t), pd.Timestamp(expected), now)
        self.assertEqual(str(live.gate('2026-10-26')), '2026-10-25 11:00:00+00:00')     # 12:00 CET on the 25-hour day

    def test_finance_matches_the_textbook_formulas(self):
        trade = finance.Trading(2 / 0.9025, 2.0, 100.0, 300.0)
        inp = finance.Inputs(om_pct_capex=0, tax_rate_pct=0, fade_pct_per_year=0, calendar_life_years=10,
                             cycle_life=1e6, discount_rate_pct=10)
        res = finance.evaluate(inp, trade)
        annuity = (1 - 1.1 ** -10) / 0.1
        self.assertAlmostEqual(res['npv_eur'], -500_000 + 73_000 * annuity, places=4)
        self.assertAlmostEqual(res['payback_years'], 500_000 / 73_000, places=6)
        r = res['irr_pct'] / 100
        self.assertAlmostEqual(73_000 * (1 - (1 + r) ** -10) / r, 500_000, places=2)
        self.assertAlmostEqual(res['lcos_eur_per_mwh'], (500_000 + 36_500 * annuity) / (730 * annuity), places=6)

    def test_june_reproduces_the_recorded_results(self):
        from gridmind_lab import datasource
        from gridmind_lab.engine.protocol import load_policies
        m, _, real, cache = datasource.dev()
        days = [d for d in real if d.startswith('2026-06')]
        if len(days) < 30:
            self.skipTest('development prices not on this computer')
        r = ag.roster(load_policies())
        s = summarize_period([simulate_day(d, real[d], DEFAULT, fc=ag.forecasts(m, pd.Timestamp(d), lear_cache=cache),
                                           roster=r) for d in days])
        for key, eur in {'ceiling': 274.32, 'milp_lear': 236.08, 'milp_profile': 237.22, 'rule': 167.75,
                         'ppo_11': 206.33, 'ppo_22': 218.52, 'ppo_33': 213.52, 'ppo_44': 214.84,
                         'ppo_55': 218.64}.items():
            self.assertAlmostEqual(s[key]['eur_per_day'], eur, places=2, msg=key)


if __name__ == '__main__':
    unittest.main()
