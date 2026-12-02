"""Live ENTSO-E prices and local data coverage.

Live days go to data/polish/live in the thesis repository (the day files are git-ignored,
the provenance with their hashes is a result that may be committed); every request is appended to its
provenance with the SHA-256 of the raw response and of each day file. Requests that touch
the protocol's reserved windows (test and fallback) are refused before any download.
"""
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from gridmind_research.entsoe import API, parse_prices, query, split_days
from gridmind_research.polish_market import delivery_index, validate_day

from ..config import REPO
from .protocol import live_start, refuse_reserved

LIVE = REPO / 'data' / 'polish' / 'live'
DEV_DAYS = REPO / 'data' / 'polish' / 'prices' / 'days'


def fetch_prices(first, last, token, folder=LIVE):
    """Download day-ahead prices for [first, last] into folder; returns the provenance record."""
    first, last = pd.Timestamp(first), pd.Timestamp(last)
    refuse_reserved(first, last)
    if not token:
        raise ValueError('No ENTSO-E token')
    folder = Path(folder)
    (folder / 'raw').mkdir(parents=True, exist_ok=True)
    (folder / 'days').mkdir(exist_ok=True)
    q = query(delivery_index(str(first.date()))[0], delivery_index(str(last.date()))[-1] + pd.Timedelta(minutes=15))
    raw = folder / 'raw' / f'{first.date()}_{last.date()}_{datetime.now(UTC):%Y%m%dT%H%M%S}.xml'
    url = API + '?' + urllib.parse.urlencode({'securityToken': token, **q})
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            body = r.read()
    except urllib.error.HTTPError as e:      # "no data" arrives as HTTP 400 with an XML body
        body = e.read()
    raw.write_bytes(body)
    record = {'query': q, 'retrieved_utc': datetime.now(UTC).isoformat(), 'raw_file': raw.name,
              'raw_sha256': hashlib.sha256(body).hexdigest(), 'days': {}}
    try:
        frame, _, currency = parse_prices(body)
    except LookupError as e:
        record['error'] = str(e)
        frame, currency = None, None
    if frame is not None and currency == 'EUR':
        for day, part in split_days(frame).items():
            if not first.date().isoformat() <= day <= last.date().isoformat():
                continue
            try:
                validate_day(part, day)
            except (KeyError, ValueError) as e:
                record['days'][day] = f'excluded: {e}'
                continue
            path = folder / 'days' / f'{day}.csv'
            part.to_csv(path, index=False, lineterminator='\n')
            record['days'][day] = hashlib.sha256(path.read_bytes()).hexdigest()
    prov = folder / 'provenance.json'
    earlier = json.loads(prov.read_text(encoding='utf-8'))['requests'] if prov.exists() else []
    prov.write_text(json.dumps({'source': 'ENTSO-E Transparency Platform, day-ahead prices 12.1.D (A44)',
                                'note': 'Live days; published values at retrieval time.',
                                'requests': earlier + [record]}, indent=2), encoding='utf-8', newline='\n')
    return record


def missing_live_days(upto, folder=LIVE):
    """Live days from live_start() to `upto` that have no complete day file yet."""
    days = pd.date_range(live_start(), pd.Timestamp(upto), freq='D')
    return [d for d in days if not (Path(folder) / 'days' / f'{d.date()}.csv').exists()]


def fetch_missing(upto, token, folder=LIVE):
    """One request for every missing live day up to `upto`; None when nothing is missing."""
    missing = missing_live_days(upto, folder)
    return fetch_prices(missing[0], missing[-1], token, folder) if missing else None


def coverage(folder):
    """Days available per month in a day-file folder: {'2026-01': 31, ...}."""
    folder = Path(folder)
    if not folder.exists():
        return {}
    months = pd.Series([p.stem[:7] for p in folder.glob('????-??-??.csv')], dtype=str)
    return {k: int(v) for k, v in months.value_counts().sort_index().items()}
