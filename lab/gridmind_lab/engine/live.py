"""Live paper trading: commit every agent's schedule before the gate, score it after publication.

Day-ahead rules (SDAC, Polish zone): orders for delivery day D close at 12:00 Warsaw on D-1;
D's prices are published shortly after. At commit time the prices up to and including D-1
are known, so each agent decides from exactly what a real trader would have.

The ledger is an append-only JSON-lines file in the thesis repository
(results/live_paper_trading/ledger.jsonl). Each entry carries the SHA-256 of the entry before
it, so changing, removing or reordering any earlier entry breaks every later hash. Pushing the
ledger before 12:00 adds an outside timestamp (the commit on GitHub). The ledger holds our
schedules, hashes and EUR results only, never ENTSO-E prices.

Nothing here sends an order to any market: it is a paper test of the thesis agents.
"""
import hashlib
import json
from datetime import datetime, time
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import REPO
from . import agents as ag
from .live_data import DEV_DAYS, LIVE
from .protocol import live_start, refuse_reserved

LEDGER = REPO / 'results' / 'live_paper_trading' / 'ledger.jsonl'
ZONE = 'Europe/Warsaw'
GENESIS = '0' * 64


# ---------------------------------------------------------------- time
def gate(day):
    """12:00 Warsaw on D-1, in UTC."""
    d = pd.Timestamp(day).date() - pd.Timedelta(days=1)
    return pd.Timestamp(datetime.combine(d, time(12)), tz=ZONE).tz_convert('UTC')


def now_utc():
    return pd.Timestamp.now(tz='UTC')


def next_delivery_day(now=None):
    """The day whose gate is still open: tomorrow before 12:00 Warsaw, the day after afterwards."""
    local = (now or now_utc()).tz_convert(ZONE)
    tomorrow = pd.Timestamp(local.date()) + pd.Timedelta(days=1)    # calendar dates: a clock-change day has 23 or 25 hours
    return tomorrow if local.hour < 12 else tomorrow + pd.Timedelta(days=1)


# ---------------------------------------------------------------- ledger
def _digest(entry):
    body = {k: v for k, v in entry.items() if k != 'hash'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def read(ledger=LEDGER):
    path = Path(ledger)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def append(entries, ledger=LEDGER):
    path = Path(ledger)
    path.parent.mkdir(parents=True, exist_ok=True)
    chain = read(path)
    prev = chain[-1]['hash'] if chain else GENESIS
    lines = []
    for e in entries:
        e = {**e, 'seq': len(chain) + len(lines), 'prev': prev}
        e['hash'] = prev = _digest(e)
        lines.append(json.dumps(e, sort_keys=True, separators=(',', ':')))
    with path.open('a', encoding='utf-8', newline='\n') as f:
        f.write(''.join(line + '\n' for line in lines))
    return len(lines)


def verify(ledger=LEDGER):
    """(ok, problems): unbroken chain, every commit before its gate, every score for a known commit."""
    problems, prev, commits, scored = [], GENESIS, {}, set()
    for i, e in enumerate(read(ledger)):
        if e.get('seq') != i or e.get('prev') != prev or e.get('hash') != _digest(e):
            problems.append(f'entry {i}: hash chain broken')
        prev = e.get('hash')
        if e['kind'] == 'commit':
            if pd.Timestamp(e['created_utc']) >= gate(e['day']):
                problems.append(f"entry {i}: {e['agent']} on {e['day']} committed after the gate")
            if (e['day'], e['agent']) in commits:
                problems.append(f"entry {i}: second commit for {e['agent']} on {e['day']}")
            commits[(e['day'], e['agent'])] = e['hash']
        elif e['kind'] == 'score':
            if commits.get((e['day'], e['agent'])) != e['commit']:
                problems.append(f"entry {i}: score without its commit ({e['agent']} on {e['day']})")
            if (e['day'], e['agent']) in scored:
                problems.append(f"entry {i}: {e['agent']} on {e['day']} scored twice")
            scored.add((e['day'], e['agent']))
    return not problems, problems


# ---------------------------------------------------------------- data
def _matrix(folder, first, last):
    from gridmind_research.polish_forecast import price_matrix
    if not Path(folder).exists():
        return pd.DataFrame(columns=range(ag.T), dtype=float)
    m, _mtus, _prices, _skipped = price_matrix(folder, first, last)
    return m          # 92/100-slot clock-change days stay in the history, mapped to 96 slots as in the thesis


def history(upto, dev=DEV_DAYS, live=LIVE / 'days'):
    """Price matrix of every non-reserved day up to and including `upto`: development days, then live days.

    The reserved test windows leave a gap; LEAR treats it as missing days, the other
    forecasts need only the most recent days.
    """
    upto = pd.Timestamp(upto)
    parts = [_matrix(dev, '2025-10-01', '2026-06-30')]
    if upto >= live_start():
        parts.append(_matrix(live, str(live_start().date()), str(upto.date())))
    m = pd.concat([p for p in parts if len(p)]) if any(len(p) for p in parts) else parts[0]
    return m.loc[m.index <= upto].sort_index()


def _sha(array):
    return hashlib.sha256(np.ascontiguousarray(np.asarray(array, float)).tobytes()).hexdigest()


# ---------------------------------------------------------------- commit and score
def commit(day, policies=None, spec=ag.DEFAULT, rule_slots=10, now=None, ledger=LEDGER, hist=None):
    """Fix every agent's schedule for `day` before its gate; returns the ledger entries written."""
    day = pd.Timestamp(day).normalize()
    refuse_reserved(day, day)
    now = now or now_utc()
    if now >= gate(day):
        raise PermissionError(f'The gate for {day.date()} closed at {gate(day).tz_convert(ZONE):%Y-%m-%d %H:%M} Warsaw')
    done = {e['agent'] for e in read(ledger) if e['kind'] in ('commit', 'skip') and e['day'] == str(day.date())}
    if done:
        raise FileExistsError(f'{day.date()} is already committed')
    if hist is None:
        hist = history(day - pd.Timedelta(days=1))
        before = day - pd.Timedelta(days=1)
        if before >= live_start() and before not in hist.index:
            raise LookupError(f'The prices of {before.date()} are not downloaded yet; download them before committing')
    hist = hist.loc[hist.index < day]
    fc = ag.forecasts(hist, day)
    base = {'day': str(day.date()), 'created_utc': now.isoformat(),
            'gate_utc': gate(day).isoformat(), 'battery': {k: getattr(spec, k) for k in spec.__dataclass_fields__},
            'history': {'days': len(hist), 'last_day': str(hist.index.max().date()) if len(hist) else None,
                        'sha256': _sha(hist.to_numpy()) if len(hist) else None}}
    entries = []
    for agent in ag.roster(policies, rule_slots):
        try:
            schedule = ag.decide(agent, spec, fc)
        except ag.Unavailable as e:
            entries.append({**base, 'kind': 'skip', 'agent': agent.key, 'label': agent.label, 'reason': str(e)})
            continue
        entries.append({**base, 'kind': 'commit', 'agent': agent.key, 'label': agent.label,
                        'forecast': agent.forecast,
                        'forecast_sha256': _sha(fc[agent.forecast]) if agent.forecast else None,
                        'power_mw': [round(float(p), 9) for p in schedule['power']]})
    append(entries, ledger)
    return entries


def day_price(day, folder=LIVE / 'days'):
    """(96 realized prices, SHA-256 of the day file) of a published live day."""
    from gridmind_research.polish_forecast import price_matrix
    path = Path(folder) / f'{pd.Timestamp(day).date()}.csv'
    if not path.exists():
        raise LookupError(f'No price file for {pd.Timestamp(day).date()} yet')
    m, mtus, _prices, _skipped = price_matrix(folder, str(pd.Timestamp(day).date()), str(pd.Timestamp(day).date()))
    if not len(m) or mtus.iloc[0] != 96:                # schedules have 96 steps; clock-change days are not scored
        raise LookupError(f'{pd.Timestamp(day).date()} is not a 96-quarter-hour day')
    return m.iloc[0].to_numpy(float), hashlib.sha256(path.read_bytes()).hexdigest()


def open_commits(ledger=LEDGER):
    """{day: [commit entries]} that have no score yet."""
    chain = read(ledger)
    scored = {(e['day'], e['agent']) for e in chain if e['kind'] == 'score'}
    out = {}
    for e in chain:
        if e['kind'] == 'commit' and (e['day'], e['agent']) not in scored:
            out.setdefault(e['day'], []).append(e)
    return out


def score(day, price, price_sha256, now=None, ledger=LEDGER):
    """Score the committed schedules of `day` at its published prices; adds the ceiling as a bound."""
    from gridmind_research.polish_market import BESS
    pending = open_commits(ledger).get(str(pd.Timestamp(day).date()), [])
    if not pending:
        return []
    now = now or now_utc()
    entries = []
    for c in pending:
        spec = BESS(**c['battery'])
        steps = ag.step_eur(spec, c['power_mw'], price)
        entries.append({'kind': 'score', 'day': c['day'], 'agent': c['agent'], 'commit': c['hash'],
                        'created_utc': now.isoformat(), 'price_sha256': price_sha256,
                        'eur': round(float(np.sum(steps)), 6)})
    spec = BESS(**pending[0]['battery'])
    bound = ag.ceiling(spec, price)
    entries.append({'kind': 'bound', 'day': pending[0]['day'], 'agent': 'ceiling', 'created_utc': now.isoformat(),
                    'price_sha256': price_sha256, 'eur': round(float(np.sum(ag.step_eur(spec, bound['power'], price))), 6)})
    append(entries, ledger)
    return entries


def standings(ledger=LEDGER):
    """Per agent: scored days, total and mean EUR, share of the ceiling on the same days."""
    chain = read(ledger)
    bound = {e['day']: e['eur'] for e in chain if e['kind'] == 'bound'}
    labels = {e['agent']: e['label'] for e in chain if e['kind'] in ('commit', 'skip')}
    rows = {}
    for e in chain:
        if e['kind'] != 'score':
            continue
        r = rows.setdefault(e['agent'], {'label': labels.get(e['agent'], e['agent']), 'days': 0, 'eur': 0.0, 'bound': 0.0})
        r['days'] += 1
        r['eur'] += e['eur']
        r['bound'] += bound.get(e['day'], 0.0)
    for r in rows.values():
        r['eur_per_day'] = r['eur'] / r['days']
        r['share_of_bound_pct'] = 100 * r['eur'] / r['bound'] if r['bound'] else float('nan')
    return rows
