"""Prices and gate-time forecasts for the lab: development days (January-June 2026) and live days."""
import hashlib
import json
from functools import lru_cache

import pandas as pd

from gridmind_research.polish_forecast import price_matrix

from .config import REPO
from .engine import agents
from .engine import live as paper
from .engine.live_data import DEV_DAYS, LIVE
from .engine.protocol import live_start

LEAR_CACHE = REPO / 'results/polish_rl/lear_forecasts.csv'
PROVENANCE = REPO / 'data/polish/prices/provenance.json'
REDOWNLOAD = REPO / 'data/polish/redownload/prices'   # ignored by git, like every ENTSO-E file


@lru_cache(maxsize=1)
def dev():
    """Development matrix and the cached walk-forward LEAR forecasts (computed by polish_rl_eval)."""
    m, mtus, prices, _skipped = price_matrix(DEV_DAYS, '2025-10-01', '2026-06-30')
    fc = pd.read_csv(LEAR_CACHE, index_col=0, parse_dates=True)
    return m, mtus, prices, fc


def live():
    folder = LIVE / 'days'
    if not folder.exists() or not any(folder.glob('*.csv')):
        return None
    last = max(p.stem for p in folder.glob('????-??-??.csv'))
    return price_matrix(folder, str(live_start().date()), last)


def days():
    """Selectable days: development days with a LEAR forecast, then live days with 96 quarter-hours."""
    out = []
    try:
        _, _, prices, fc = dev()
        out += [('dev', str(d.date())) for d in fc.index if str(d.date()) in prices]
    except FileNotFoundError:
        pass
    lv = live()
    if lv is not None:
        m, mtus, _, _ = lv
        out += [('live', str(d.date())) for d in m.index if mtus[d] == 96]
    return out


def inputs(kind, day):
    """(realized prices, forecasts known at the gate) for one day.

    Development days use the walk-forward LEAR forecasts recorded in the repository; live days
    compute them from every earlier non-reserved day, as the live test does.
    """
    ts = pd.Timestamp(day)
    if kind == 'dev':
        m, _, prices, fc = dev()
        return prices[day], agents.forecasts(m, ts, lear_cache=fc)
    price, _sha = paper.day_price(ts)
    return price, agents.forecasts(paper.history(ts - pd.Timedelta(days=1)), ts)


def thesis_days():
    """{day: sha256} of every development day the recorded results were computed from."""
    prov = json.loads(PROVENANCE.read_text(encoding='utf-8'))
    return {d: h for req in prov['requests'] if req.get('currency', 'EUR') == 'EUR'
            for d, h in req.get('days', {}).items() if not str(h).startswith('excluded')}


def adopt_redownload(folder=REDOWNLOAD, target=DEV_DAYS):
    """Move re-downloaded development days into place and compare each with its recorded hash.

    Files already in place are never replaced, so the files the results came from stay as they are.
    Returns lists of days: identical, different (ENTSO-E republished them), missing, already present.
    """
    target.mkdir(parents=True, exist_ok=True)
    same, differ, missing, kept = [], [], [], []
    for day, expected in sorted(thesis_days().items()):
        src, dst = folder / 'days' / f'{day}.csv', target / f'{day}.csv'
        if dst.exists():
            kept.append(day)
            continue
        if not src.exists():
            missing.append(day)
            continue
        data = src.read_bytes()
        (same if hashlib.sha256(data).hexdigest() == expected else differ).append(day)
        dst.write_bytes(data)
    dev.cache_clear()
    return same, differ, missing, kept
