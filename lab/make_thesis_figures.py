"""Every thesis figure in one run: PNG (300 dpi), vector PDF and the LaTeX block for each.

  python make_thesis_figures.py

Writes to outputs/figures/thesis/ and collects the LaTeX blocks in all_figures.tex. Captions
follow the FEM rules (caption below the figure, source line, no full stop). The live-test
figures are drawn once at least one day has been scored. Finance figures use the placeholder
inputs of the Finance page and go to a separate draft folder.

Learning agents are shown for June 2026 only: PPO was trained on January-May, so its profit
on those months is in-sample and is not a result.
"""
import json
import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))

from gridmind_lab.config import REPO, output  # noqa: E402

os.chdir(REPO)
sys.path.insert(1, str(REPO / 'src'))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.dates import DateFormatter, DayLocator, MonthLocator  # noqa: E402

from gridmind_lab import charts, datasource  # noqa: E402
from gridmind_lab.engine import agents as ag  # noqa: E402
from gridmind_lab.engine import finance, live, report  # noqa: E402
from gridmind_lab.engine.protocol import live_start, load_policies, reserved_windows  # noqa: E402
from gridmind_lab.engine.simulation import DEFAULT, simulate_day, summarize_period  # noqa: E402
from gridmind_lab.style import AGENT_COLORS, AMBER, BLUE, INK, MUTED, RED  # noqa: E402

ENTSOE = 'own study based on ENTSO-E Transparency Platform 12.1.D'
OUT = output('figures') / 'thesis'
PPO_KEYS = [f'ppo_{s}' for s in (11, 22, 33, 44, 55)]
LABELS = {'ceiling': 'Perfect foresight (bound)', 'milp_lear': 'MILP, LEAR forecast',
          'milp_profile': 'MILP, 7-day average', 'milp_yesterday': "MILP, yesterday's prices",
          'rule': 'Threshold rule, LEAR', 'ppo': 'PPO, LEAR (5 seeds: mean and range)', 'idle': 'Do nothing',
          **{k: f'PPO seed {k[4:]}, LEAR' for k in PPO_KEYS}}
blocks = []


def save(name, draw, caption, source=ENTSOE, height_cm=7.5, folder=OUT):
    fig = charts.new_figure(height_cm)
    draw(fig)
    charts.export(fig, folder, name)
    tex = charts.latex_snippet(name, caption, source)
    (folder / f'{name}.tex').write_text(tex, encoding='utf-8', newline='\n')
    if folder == OUT:
        blocks.append(tex)
    print('  ', name)


# ---------------------------------------------------------------- June: every agent on the same days
def june_records():
    m, _, real, cache = datasource.dev()
    r = ag.roster(load_policies())
    days = [d for d in real if d.startswith('2026-06')]
    return [simulate_day(d, real[d], DEFAULT, fc=ag.forecasts(m, pd.Timestamp(d), lear_cache=cache), roster=r)
            for d in days]


def june_cumulative(fig, recs):
    ax = fig.add_subplot()
    days = pd.to_datetime([r['day'] for r in recs])
    for key in ('ceiling', 'milp_lear', 'milp_profile', 'milp_yesterday', 'rule'):
        ax.plot(days, np.cumsum([r['agents'][key]['total_eur'] for r in recs]), lw=1.4,
                ls='--' if key == 'ceiling' else '-', color=AGENT_COLORS[key], label=LABELS[key])
    ppo = np.array([np.cumsum([r['agents'][k]['total_eur'] for r in recs]) for k in PPO_KEYS])
    ax.fill_between(days, ppo.min(0), ppo.max(0), color=AGENT_COLORS['ppo_11'], alpha=0.25, lw=0)
    ax.plot(days, ppo.mean(0), color=AGENT_COLORS['ppo_11'], lw=1.4, label=LABELS['ppo'])
    ax.set_ylabel('Cumulative profit, EUR')
    ax.set_xlim(days[0], days[-1])
    ax.xaxis.set_major_locator(DayLocator(bymonthday=[1, 8, 15, 22, 29]))
    ax.xaxis.set_major_formatter(DateFormatter('%d %b'))
    ax.legend(frameon=False, fontsize=8, loc='upper left')


def june_share(fig, summary):
    ax = fig.add_subplot()
    keys = ['milp_lear', 'milp_profile', 'milp_yesterday', *PPO_KEYS, 'rule']
    vals = [summary[k]['share_of_bound_pct'] for k in keys]
    names = [LABELS.get(k, summary[k]['label'].replace(' · ', ', ')) for k in keys]
    ax.barh(range(len(keys)), vals, color=[AGENT_COLORS[k] for k in keys], height=0.6)
    for i, (v, k) in enumerate(zip(vals, keys, strict=True)):
        ax.text(v + 1, i, f"{v:.1f}%  ({summary[k]['eur_per_day']:.0f} EUR/day)", va='center', fontsize=8)
    ax.set_yticks(range(len(keys)), names)
    ax.invert_yaxis()
    ax.set_xlim(0, 122)                                 # room for the labels; the scale ends at 100%
    ax.set_xticks(range(0, 101, 20))
    ax.spines['bottom'].set_bounds(0, 100)
    ax.set_xlabel('Share of the perfect-foresight profit, June 2026, %')


# ---------------------------------------------------------------- study design
def data_windows(fig):
    ax = fig.add_subplot()
    (t0, t1), (f0, f1) = reserved_windows()
    first_live = live_start() + pd.Timedelta(days=1)                  # first delivery day of the live test
    last_live = first_live + pd.Timedelta(days=report.test_days() - 1)
    rows = [('Development data', [('2025-10-01', '2025-12-31', MUTED, 'LEAR warm-up'),
                                  ('2026-01-01', '2026-05-31', BLUE, 'PPO training'),
                                  ('2026-06-01', '2026-06-30', AMBER, 'Validation')]),
            ('Confirmatory test', [(t0, t1, RED, 'Scored once after the freeze')]),
            ('Second untouched period', [(f0, f1, '#8E6BB0', 'Scored after the test')]),
            ('Live paper test', [(first_live, last_live, '#2E8B57', f"{first_live.day} {first_live:%b}–{last_live.day} {last_live:%b}, {report.test_days()} days")])]
    for i, (_name, spans) in enumerate(rows):
        for a, b, color, text in spans:
            a, b = pd.Timestamp(a), pd.Timestamp(b) + pd.Timedelta(days=1)
            ax.barh(i, b - a, left=a, color=color, height=0.55)
            if a > pd.Timestamp(f1):                                   # the short live bar: label ends at the bar
                ax.text(b, i - 0.42, text, ha='right', va='bottom', fontsize=7.5, color=INK)
            else:
                ax.text(a + (b - a) / 2, i - 0.42, text, ha='center', va='bottom', fontsize=7.5, color=INK)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.set_ylim(len(rows) - 0.4, -0.75)
    ax.xaxis.set_major_locator(MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(DateFormatter('%b %Y'))
    ax.grid(axis='y', visible=False)


def live_starts(fig):
    ax = fig.add_subplot()
    s = live_start()
    rows = [("MILP, yesterday's prices; do nothing", 1), ('MILP, 7-day average', 7),
            ('MILP, LEAR; PPO, LEAR; threshold rule', 7)]
    for i, (_name, offset) in enumerate(rows):
        first = s + pd.Timedelta(days=offset)
        end = s + pd.Timedelta(days=report.test_days() + 1)           # end of the last delivery day
        ax.barh(i, end - first, left=first, color=BLUE, height=0.5)
        ax.text(first - pd.Timedelta(hours=12), i, first.strftime('%d %b'), ha='right', va='center', fontsize=8)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(s - pd.Timedelta(days=4), s + pd.Timedelta(days=report.test_days() + 2))
    ax.set_xticks([s + pd.Timedelta(days=k) for k in (1, 7, report.test_days())])  # first day, LEAR start, last day
    ax.xaxis.set_major_formatter(DateFormatter('%d %b'))
    ax.set_xlabel('Delivery day (2026)')


# ---------------------------------------------------------------- reproduction table
def reproduction_table():
    # the full re-run of October 25, 2026 (and its two reruns that day); later single runs are reported separately
    runs = sorted(r for r in output('runs').glob('all_*.json') if r.stem[4:12] <= '20261025')
    latest = {}
    for path in runs:                                  # later runs replace earlier ones per experiment
        for r in json.loads(path.read_text(encoding='utf-8')):
            latest[r['id']] = r
    rows = [r for r in latest.values() if r.get('compared')]
    if not rows:
        return
    lines = ['\\begin{table}[ht]', '  \\centering',
             '  \\caption{Re-run of the recorded experiments: numbers identical to the recorded results}'
             '\\label{tab:reproduction}', '  \\begin{tabular}{lrr}', '    \\hline',
             '    Experiment & Numbers compared & Identical \\\\', '    \\hline']
    total = same = 0
    for r in rows:
        n, d = r['compared']['numbers'], len(r['compared']['different'])
        total, same = total + n, same + n - d
        lines.append(f"    {r['title'].replace('&', '\\&')} & {n} & {n - d} \\\\")
    lines += ['    \\hline', f'    Total & {total} & {same} \\\\', '    \\hline', '  \\end{tabular}',
              '  \\tabsource{own study}', '\\end{table}', '']
    tex = '\n'.join(lines)
    (OUT / 'reproduction_table.tex').write_text(tex, encoding='utf-8', newline='\n')
    blocks.append(tex)
    print('   reproduction_table', f'({same}/{total} identical)')


# ---------------------------------------------------------------- live test
def live_figures():
    chain = live.read()
    scores = pd.DataFrame([e for e in chain if e['kind'] in ('score', 'bound')])
    if scores.empty:
        print('   live test: no scored day yet, figures skipped')
        return
    scores['day'] = pd.to_datetime(scores['day'])
    first, last = scores['day'].min().date(), scores['day'].max().date()

    def cumulative(fig):
        ax = fig.add_subplot()
        for key, g in scores.groupby('agent'):
            g = g.sort_values('day')
            ax.plot(g['day'], g['eur'].cumsum(), lw=1.4, color=AGENT_COLORS.get(key, INK),
                    ls='--' if key == 'ceiling' else '-', label=LABELS.get(key, key.replace('_', ' ')))
        ax.set_ylabel('Cumulative profit, EUR')
        ax.set_xticks(pd.date_range(first, last, freq='2D'))
        ax.xaxis.set_major_formatter(DateFormatter('%d %b'))
        ax.legend(frameon=False, fontsize=7, ncol=2, loc='upper left')

    save('live_cumulative_profit', cumulative,
         f'Live paper test: cumulative profit by agent, delivery days {first.day} {first:%B} to {last.day} {last:%B %Y}, schedules fixed before '
         'the day-ahead gate', height_cm=8)


# ---------------------------------------------------------------- finance (placeholder inputs)
def finance_drafts():
    m, _, real, cache = datasource.dev()
    days = [str(d.date()) for d in cache.index if str(d.date()) in real]   # the lab's days: no 92/100-slot DST days
    roster = [a for a in ag.roster() if a.method != 'ppo']          # PPO was trained on January-May
    recs = [simulate_day(d, real[d], DEFAULT, fc=ag.forecasts(m, pd.Timestamp(d), lear_cache=cache), roster=roster)
            for d in days]
    summary = summarize_period(recs)
    inp = finance.Inputs()
    best = max((k for k in summary if k not in ('ceiling', 'idle')), key=lambda k: summary[k]['eur_per_day'])
    trade = finance.Trading.from_summary(summary[best])
    res = finance.evaluate(inp, trade)
    base, tornado = finance.sensitivity(inp, trade)
    from gridmind_lab.page_finance import draw_cash_flow, draw_tornado
    draft = OUT / 'draft_finance_placeholder_inputs'
    src = 'own study; NPV after Brealey, Myers and Allen (2020); placeholder inputs'
    save('finance_cash_flow', lambda f: draw_cash_flow(f, res),
         f"Cash flow of a 1 MW / 2 MWh battery traded by {summary[best]['label'].replace(' · ', ', ')}", src,
         folder=draft)
    save('finance_sensitivity', lambda f: draw_tornado(f, base, tornado), 'Sensitivity of the NPV to the main inputs',
         src, folder=draft)
    (draft / 'READ_ME.txt').write_text('These use the placeholder inputs of the Finance page (250 EUR/kWh, 8% WACC, ...).\n'
                                       'Replace every input with a cited value on the Finance page before using a figure.\n',
                                       encoding='utf-8')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print('Recorded results:')
    for key, (_title, draw, caption, source) in charts.TEMPLATES.items():
        save(key, draw, caption, source)
    print('Study design:')
    save('data_windows', data_windows,
         'Data windows of the study: development, confirmatory test, second untouched period and live paper test',
         'own study based on the test protocol', height_cm=6)
    save('live_agent_start', live_starts,
         'First live delivery day of each agent: the reserved windows leave no earlier prices to forecast from',
         'own study', height_cm=5)
    print('June 2026 (validation), every agent on the same days:')
    recs = june_records()
    summary = summarize_period(recs)
    save('june_cumulative_profit', lambda f: june_cumulative(f, recs),
         'Cumulative profit by agent in June 2026 (validation month), 1 MW / 2 MWh battery', height_cm=8)
    save('june_share_of_bound', lambda f: june_share(f, summary),
         'Profit of each agent as a share of the perfect-foresight bound, June 2026 (validation month)', height_cm=8)
    charts.thesis_style()
    save('june_30_day', lambda f: charts.lab_day(f, recs[-1]),
         'Realized price, LEAR forecast and stored energy of four agents on 30 June 2026', height_cm=9)
    print('Reproduction:')
    reproduction_table()
    print('Live test:')
    live_figures()
    print('Finance (draft, placeholder inputs):')
    finance_drafts()
    (OUT / 'all_figures.tex').write_text('\n'.join(blocks), encoding='utf-8', newline='\n')
    print('Done:', OUT)


if __name__ == '__main__':
    sys.exit(main())
