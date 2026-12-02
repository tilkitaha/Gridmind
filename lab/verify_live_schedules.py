"""Recompute every live paper-test schedule from the price history before its delivery day.

Each commit entry of results/live_paper_trading/ledger.jsonl stores the SHA-256 of the price history
it was made from (all days before the delivery day) and of the forecast it used. This script rebuilds
both from the local ENTSO-E day files, checks the two hashes and recomputes the 96 power values of
every agent. A schedule that used a price of its own delivery day could not pass.

Needs the development and live price files (Data page of GridMind Lab, with your own ENTSO-E token).
  python lab/verify_live_schedules.py
"""
import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))

from gridmind_lab.config import REPO  # noqa: E402

os.chdir(REPO)
sys.path.insert(1, str(REPO / 'src'))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from gridmind_lab.engine import agents as ag  # noqa: E402
from gridmind_lab.engine import live  # noqa: E402
from gridmind_lab.engine.protocol import load_policies  # noqa: E402


def main():
    roster = {a.key: a for a in ag.roster(load_policies(), 10)}
    chain = live.read()
    commits = [e for e in chain if e['kind'] == 'commit']
    problems = []
    for day in sorted({e['day'] for e in commits}):
        d = pd.Timestamp(day)
        hist = live.history(d - pd.Timedelta(days=1))
        hist = hist.loc[hist.index < d]
        fc = ag.forecasts(hist, d)
        checked = []
        for e in (e for e in commits if e['day'] == day):
            if live._sha(hist.to_numpy()) != e['history']['sha256']:
                problems.append(f'{day} {e["agent"]}: price history hash differs')
                continue
            if e['forecast'] and live._sha(fc[e['forecast']]) != e['forecast_sha256']:
                problems.append(f'{day} {e["agent"]}: forecast hash differs')
                continue
            power = ag.decide(roster[e['agent']], ag.DEFAULT, fc)['power']
            diff = float(np.max(np.abs(np.round(power, 9) - np.asarray(e['power_mw']))))
            if diff > 1e-9:
                problems.append(f'{day} {e["agent"]}: schedule differs by up to {diff:.3g} MW')
            checked.append(e['agent'])
        print(f'{day}: {len(checked)} schedule(s) recomputed')
    print(f'{len(commits)} schedules, {len(problems)} problem(s)')
    for p in problems:
        print('  ', p)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
