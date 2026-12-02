"""Daily live paper-trading steps, run by Windows Task Scheduler or by hand.

  python live_task.py commit   before 12:00 Warsaw: download missing prices, fix tomorrow's schedules
  python live_task.py score    after about 13:00: download published days, score open commitments,
                               write the daily report to the desktop folder
  python live_task.py status   ledger check and standings

The ENTSO-E token is read from the Windows Credential Manager (or ENTSOE_TOKEN). Every run
appends to outputs/logs/live.log; nothing here places an order on any market.
"""
import logging
import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))

from gridmind_lab.config import REPO, output  # noqa: E402

os.chdir(REPO)
sys.path.insert(1, str(REPO / 'src'))

import pandas as pd  # noqa: E402

from gridmind_lab.engine import live, report  # noqa: E402
from gridmind_lab.engine.live_data import fetch_missing  # noqa: E402
from gridmind_lab.engine.protocol import live_start, load_policies  # noqa: E402

log = logging.getLogger('live')


def token():
    import keyring
    return keyring.get_password('GridMind ENTSO-E', 'security-token') or os.environ.get('ENTSOE_TOKEN')


def download(upto):
    if pd.Timestamp(upto) < live_start():
        return
    tok = token()
    if not tok:
        raise SystemExit('No ENTSO-E token: save it on the Data page of GridMind Lab')
    record = fetch_missing(upto, tok)
    if record:
        ok = [d for d, h in record['days'].items() if not str(h).startswith('excluded')]
        log.info('downloaded %d day(s): %s %s', len(ok), ', '.join(ok), record.get('error', ''))


def do_commit(now=None):
    day = live.next_delivery_day(now)
    if day < live_start() + pd.Timedelta(days=1):
        log.info('no commit: the live test starts with delivery day %s', (live_start() + pd.Timedelta(days=1)).date())
        return []
    first = min((pd.Timestamp(e['day']) for e in live.read() if e['kind'] in ('commit', 'skip')), default=day)
    if day > first + pd.Timedelta(days=report.test_days() - 1):
        log.info('no commit: the %d-day live test (from %s) is complete', report.test_days(), first.date())
        return []
    download(day - pd.Timedelta(days=1))
    entries = live.commit(day, load_policies(), now=now)
    made = [e['agent'] for e in entries if e['kind'] == 'commit']
    skipped = {e['agent']: e['reason'] for e in entries if e['kind'] == 'skip'}
    log.info('committed %s for %s; waiting: %s', ', '.join(made) or 'nothing', day.date(), skipped or 'none')
    return entries


def do_score(now=None):
    pending = live.open_commits()
    if not pending:
        log.info('nothing to score')
        return []
    download(max(pd.Timestamp(d) for d in pending))
    written = []
    for day in sorted(pending):
        try:
            price, sha = live.day_price(day)
        except LookupError as e:
            log.info('%s not scored yet: %s', day, e)
            continue
        entries = live.score(day, price, sha, now=now)
        written += entries
        log.info('scored %s: %s', day, {e['agent']: round(e['eur'], 2) for e in entries})
    write_reports()
    return written


def write_reports():
    """Full report on the desktop; public report (no prices) and the GitHub summary in the repository."""
    public = report.PUBLIC / 'reports'
    public.mkdir(parents=True, exist_ok=True)
    for where, is_public in ((report.folder(), False), (public, True)):
        for day in report.missing_reports(where=where):
            try:
                log.info('report written: %s', report.daily(day, out=where, public=is_public))
            except Exception:
                log.exception('report for %s failed', pd.Timestamp(day).date())
    try:
        report.publish_summary()
    except Exception:
        log.exception('summary for GitHub failed')


def do_status():
    ok, problems = live.verify()
    print('ledger:', live.LEDGER, '| entries:', len(live.read()), '| chain', 'OK' if ok else 'BROKEN')
    for p in problems:
        print('  ', p)
    for r in sorted(live.standings().values(), key=lambda r: -r["eur_per_day"]):
        print(f"  {r['label']:38s} {r['days']:4d} days {r['eur_per_day']:9.2f} EUR/day {r['share_of_bound_pct']:6.1f}% of ceiling")
    return ok


def main(argv=None):
    logging.basicConfig(filename=output('logs') / 'live.log', level=logging.INFO, encoding='utf-8',
                        format='%(asctime)s %(levelname)s %(message)s')
    logging.getLogger('fontTools').setLevel(logging.WARNING)   # PDF font subsetting is not news
    if sys.stdout is not None:                     # pythonw (Task Scheduler) has no console
        logging.getLogger().addHandler(logging.StreamHandler(sys.stdout))
    step = (argv or sys.argv[1:] or ['status'])[0]
    try:
        if step == 'commit':
            do_commit()
        elif step == 'score':
            do_score()
        elif step == 'report':
            write_reports()
        elif step == 'status':
            return 0 if do_status() else 1
        else:
            raise SystemExit(__doc__)
    except (PermissionError, FileExistsError, LookupError) as e:
        log.warning('%s: %s', step, e)
        return 2
    except Exception:
        log.exception('%s failed', step)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
