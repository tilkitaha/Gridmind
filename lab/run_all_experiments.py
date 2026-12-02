"""Run every unlocked thesis experiment in order and compare each with its recorded result.

  python run_all_experiments.py            (from anywhere; uses the thesis repository's Python)

Each run goes to outputs/runs/<id>_<time>/ with its log; a summary is written to
outputs/runs/all_<time>.md and .json. The July-August test stays locked until the protocol is
frozen, exactly as on the Experiments page.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))

from gridmind_lab.config import PYTHON, REPO, output  # noqa: E402

sys.path.insert(1, str(REPO / 'src'))
os.chdir(REPO)

from gridmind_lab.engine.protocol import protocol_frozen  # noqa: E402
from gridmind_lab.page_experiments import EXPERIMENTS, compare  # noqa: E402

# quick checks first, the long PPO runs last
ORDER = ['verify_data', 'verify_evidence', 'tests', 'pilot', 'profile', 'controls', 'risk', 'profit_forecast',
         'forecast_selection', 'rehearsal', 'forecast', 'forecast_exog', 'ppo', 'ppo_ablation']
POOL_CAP = {'ppo_ablation': 4}


def main():
    stamp = f'{datetime.now():%Y%m%d_%H%M%S}'
    env = {**os.environ, 'PYTHONPATH': str(REPO / 'src'), 'PYTHONIOENCODING': 'utf-8'}
    env.pop('ENTSOE_TOKEN', None)                  # no experiment downloads anything
    by_id = {e[0]: e for e in EXPERIMENTS}
    rows = []
    for eid in sys.argv[1:] or ORDER:               # ids on the command line run only those
        _, title, _what, _time, args, recorded, kind = by_id[eid]
        if kind == 'test' and not protocol_frozen():
            continue
        out = output('runs') / f'{eid}_{stamp}'        # created by the script: some refuse an existing folder
        argv = [a.replace('{out}', str(out)) for a in args]
        if eid in POOL_CAP:                         # too many parallel torch processes for 16 GB of RAM
            argv = [str(HOME / 'pool_limit.py'), str(POOL_CAP[eid]), *argv]
        start = time.time()
        print(f'[{datetime.now():%H:%M:%S}] {title} …', flush=True)
        with out.with_name(out.name + '.log').open('w', encoding='utf-8') as log:
            code = subprocess.run([str(PYTHON), *argv], cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        row = {'id': eid, 'title': title, 'exit_code': code, 'minutes': round((time.time() - start) / 60, 1),
               'output': str(out), 'recorded': recorded}
        if code == 0 and recorded:
            cmp = compare(out, recorded)
            row['compared'] = None if cmp is None else {'numbers': cmp[0], 'different': cmp[1][:20]}
        rows.append(row)
        verdict = 'ok' if code == 0 else f'FAILED (exit {code})'
        if row.get('compared'):
            c = row['compared']
            verdict += f", {c['numbers'] - len(c['different'])}/{c['numbers']} numbers identical"
        print(f'    {verdict} in {row["minutes"]} min', flush=True)
        summary = output('runs') / f'all_{stamp}'
        summary.with_suffix('.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
        lines = ['| Experiment | Result | Minutes | Compared with the recorded result |', '|---|---|---|---|']
        for r in rows:
            c = r.get('compared')
            same = '—' if not r['recorded'] else ('no results.json' if c is None and r['exit_code'] == 0 else
                                                   '' if c is None else f"{c['numbers'] - len(c['different'])} of {c['numbers']} identical")
            lines.append(f"| {r['title']} | {'ok' if r['exit_code'] == 0 else 'failed'} | {r['minutes']} | {same} |")
        summary.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return 0 if all(r['exit_code'] == 0 for r in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
