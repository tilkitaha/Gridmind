"""Daily PDF report of the live paper test, written after each scored day to a folder on the desktop.

The report follows the writing rules of the thesis (fem-thesis-rules): Times New Roman,
numbered bold headings, impersonal wording, every figure and table with a caption and a
"Source:" line. It is a local working document: it shows the day's ENTSO-E prices, so it is
not committed to the repository (the ledger, without prices, is).
"""
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.dates import DateFormatter, DayLocator
from matplotlib.figure import Figure

from ..charts import thesis_style
from ..config import HOME
from ..style import AGENT_COLORS, BLUE, INK, MUTED, RED
from . import live

A4 = (8.27, 11.69)
SOURCE = 'Source: own study based on ENTSO-E Transparency Platform 12.1.D'
LABELS = {'ceiling': 'Perfect foresight (bound)', 'milp_lear': 'MILP, LEAR forecast', 'milp_profile': 'MILP, 7-day average',
          'milp_yesterday': "MILP, yesterday's prices", 'rule': 'Threshold rule, LEAR', 'idle': 'Do nothing'}


def settings():
    path = HOME / 'lab.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def folder():
    """Desktop folder for the reports (lab.json "reports" overrides it)."""
    path = Path(settings().get('reports') or Path.home() / 'Desktop' / 'GridMind Lab Reports')
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_days():
    return int(settings().get('live_test_days', 15))


def label(key, chain):
    if key in LABELS:
        return LABELS[key]
    named = {e['agent']: e['label'] for e in chain if e['kind'] in ('commit', 'skip')}
    return named.get(key, key).replace(' · ', ', ')


def tables(chain):
    """Scores as a frame (day, agent, eur) and the first committed day."""
    rows = [{'day': pd.Timestamp(e['day']), 'agent': e['agent'], 'eur': e['eur']}
            for e in chain if e['kind'] in ('score', 'bound')]
    first = min((pd.Timestamp(e['day']) for e in chain if e['kind'] in ('commit', 'skip')), default=None)
    return pd.DataFrame(rows), first


# ---------------------------------------------------------------- page drawing helpers
class Page:
    """An A4 page filled from the top: headings, paragraphs, tables and figures with captions."""

    def __init__(self, pdf, number):
        self.pdf, self.number = pdf, number
        self.fig = Figure(figsize=A4)
        self.y = 0.94

    def text(self, s, size=11, bold=False, gap=0.022, color=INK, x=0.1):
        self.fig.text(x, self.y, s, fontsize=size, fontweight='bold' if bold else 'normal', color=color, va='top',
                      wrap=True)
        self.y -= gap * max(1, s.count('\n') + 1)

    def paragraph(self, s, size=11, color=INK, width=92):
        """Wrapped body text; smaller type fits more characters on a line."""
        self.text(_wrap(s, width if size >= 11 else int(width * 1.15)), size=size, color=color,
                  gap=0.0185 * size / 11)
        self.y -= 0.012

    def heading(self, s):
        self.y -= 0.01
        self.text(s, size=13, bold=True, gap=0.03)

    def table(self, header, rows, widths, caption, source='Source: own study'):
        self.text(caption, size=10, gap=0.022)               # table caption above (FEM rule)
        x0, row_h = 0.1, 0.019
        xs = np.cumsum([x0, *widths[:-1]])
        for x, h, w in zip(xs, header, widths, strict=True):
            self.fig.text(x + (w - 0.01 if h != header[0] else 0), self.y, h, fontsize=9, fontweight='bold',
                          ha='right' if h != header[0] else 'left', va='top')
        self.y -= row_h
        self.fig.add_artist(_line(self.y + 0.004))
        for r in rows:
            for x, v, w, i in zip(xs, r, widths, range(len(r)), strict=True):
                self.fig.text(x + (w - 0.01 if i else 0), self.y, str(v), fontsize=9, ha='right' if i else 'left',
                              va='top', color=RED if isinstance(v, str) and v.startswith('-') and i else INK)
            self.y -= row_h
        self.fig.add_artist(_line(self.y + 0.004))
        self.y -= 0.004
        self.text(source, size=9, gap=0.03, color=MUTED)    # source line below, left-aligned

    def figure(self, draw, height, caption, source=SOURCE):
        ax_h = height / A4[1] * A4[1]
        rect = [0.12, self.y - ax_h / A4[1] * 1.0 + 0.01, 0.78, ax_h / A4[1] - 0.03]
        draw(self.fig, rect)
        self.y = rect[1] - 0.045
        self.fig.text(0.5, self.y, caption, fontsize=10, ha='center', va='top', wrap=True)   # caption below
        self.y -= 0.022
        self.fig.text(0.5, self.y, source, fontsize=9, ha='center', va='top', color=MUTED)
        self.y -= 0.035

    def close(self):
        self.fig.text(0.9, 0.04, str(self.number), fontsize=10, ha='right')                  # page number, outer edge
        self.pdf.savefig(self.fig)


def _line(y):
    from matplotlib.lines import Line2D
    return Line2D([0.1, 0.9], [y, y], lw=0.6, color=INK)


# ---------------------------------------------------------------- the report
def daily(day, ledger=live.LEDGER, out=None, prices=live.LIVE / 'days', public=False):
    """Write the report for one scored delivery day; returns its path.

    public=True leaves out every ENTSO-E price (the price panel of Figure 1, the price
    paragraph and Table 2), so the report can be committed to the public repository.
    """
    thesis_style()
    day = pd.Timestamp(day).normalize()
    chain = live.read(ledger)
    scores, first = tables(chain)
    if scores.empty or day not in set(scores['day']):
        raise LookupError(f'{day.date()} has not been scored')
    upto = scores[scores['day'] <= day]
    today = upto[upto['day'] == day].set_index('agent')['eur']
    bound_today = today.get('ceiling', np.nan)
    n_day = (day - first).days + 1
    total = test_days()
    ok, problems = live.verify(ledger)
    agents = [a for a in today.index if a != 'ceiling']
    agents.sort(key=lambda a: -today[a])
    cum = upto.groupby('agent')['eur'].sum()
    mean = upto.groupby('agent')['eur'].mean()
    days_scored = upto.groupby('agent')['day'].nunique()
    losing = upto[upto['eur'] < -1e-9].groupby('agent').size()
    bound_cum = upto[upto['agent'] == 'ceiling'].set_index('day')['eur']
    skips = {e['agent']: e['reason'] for e in chain if e['kind'] == 'skip' and e['day'] == str(day.date())}
    next_day = day + pd.Timedelta(days=1)
    next_done = [e['agent'] for e in chain if e['kind'] == 'commit' and e['day'] == str(next_day.date())]

    path = (out or folder()) / f'GridMind_daily_report_{day.date()}.pdf'
    with PdfPages(path) as pdf:
        p = Page(pdf, 1)
        p.text('GridMind Live Paper Test', size=18, bold=True, gap=0.035)
        p.text(f'Daily Report: Delivery Day {us_date(day, weekday=True)}', size=13, gap=0.03)
        p.text(f'Day {n_day} of {total}  |  Written {us_date(datetime.now())} at {us_time(datetime.now())}  |  '
               f'Ledger {"intact" if ok else "BROKEN"}', size=10, color=MUTED, gap=0.025)
        if public:
            p.text('Public version: the ENTSO-E day-ahead prices are left out because their license does not allow '
                   'redistribution.', size=9, color=MUTED, gap=0.03)
        p.y -= 0.015

        p.heading('1. Summary of the Day')
        p.paragraph(summary_text(day, today, agents, bound_today, cum, mean, first, chain))
        rows = []
        for a in ['ceiling', *agents]:
            b = bound_cum.loc[bound_cum.index.isin(upto[upto['agent'] == a]['day'])].sum()
            rows.append([label(a, chain), money(today[a]), money(cum[a]), money(mean[a]),
                         f'{100 * cum[a] / b:.1f}' if b else '—', str(int(days_scored[a])), str(int(losing.get(a, 0)))])
        p.table(['Agent', 'Day', 'Total', 'Per day', '% of bound', 'Days', 'Losses'], rows,
                [0.29, 0.09, 0.10, 0.10, 0.10, 0.06, 0.06],
                f'Table 1. Profit by agent in EUR on {us_date(day)} and since the test began on {us_date(first)}')

        p.heading('2. Status of the Test')
        p.paragraph(status_text(chain, ok, problems, day, next_day, next_done, skips, n_day, total))
        p.close()

        p = Page(pdf, 2)
        p.heading('3. Figures')
        price, _sha = live.day_price(day, prices)
        commits = {e['agent']: e['power_mw'] for e in chain if e['kind'] == 'commit' and e['day'] == str(day.date())}
        shown = shown_agents(today, commits)

        def day_plot(fig, rect):
            t = np.arange(96) / 4
            if public:                                   # schedules only: no price curve
                ax = ax2 = fig.add_axes([rect[0], rect[1], rect[2], rect[3] * 0.8])
            else:
                ax = fig.add_axes([rect[0], rect[1] + rect[3] * 0.52, rect[2], rect[3] * 0.46])
                ax2 = fig.add_axes([rect[0], rect[1], rect[2], rect[3] * 0.44], sharex=ax)
                ax.step(t, price, where='post', color=INK, lw=1.1)
                ax.set_ylabel('EUR/MWh')
                ax.tick_params(labelbottom=False)
            for a in shown:
                ax2.step(t, commits[a], where='post', lw=1.2, color=AGENT_COLORS.get(a, BLUE), label=label(a, chain))
            ax2.axhline(0, color=INK, lw=0.6)
            ax2.set_ylabel('Power, MW (+ charge)')
            ax2.set_xlabel('Time of day (Warsaw)')
            ax2.set_xticks(range(0, 25, 3), ['12 AM', '3 AM', '6 AM', '9 AM', '12 PM', '3 PM', '6 PM', '9 PM', '12 AM'])
            handles, names = ax2.get_legend_handles_labels()          # the price panel's left side is usually flat
            ax.legend(handles, names, frameon=False, fontsize=7.5, loc='upper left',
                      title=None if public else 'Schedules shown below', title_fontsize=7.5)

        if public:
            p.figure(day_plot, 3.4, f'Figure 1. Schedule{"s" if len(shown) > 1 else ""} of {len(shown)} agent{"s" if len(shown) > 1 else ""}, fixed before the gate for '
                                    f'{us_date(day)}', source='Source: own study')
        else:
            p.figure(day_plot, 4.2, f'Figure 1. Realized day-ahead price and the schedule{"s" if len(shown) > 1 else ""} of {len(shown)} agent{"s" if len(shown) > 1 else ""}, '
                                    f'{us_date(day)}')

        def cum_plot(fig, rect):
            ax = fig.add_axes(rect)
            for a, g in upto.groupby('agent'):
                g = g.sort_values('day')
                ax.plot(g['day'], g['eur'].cumsum(), marker='o', ms=3, lw=1.3, color=AGENT_COLORS.get(a, INK),
                        ls='--' if a == 'ceiling' else '-', label=label(a, chain))
            ax.set_ylabel('Cumulative profit (EUR)')
            ax.legend(frameon=False, fontsize=7, ncol=2, loc='upper left')
            ax.xaxis.set_major_locator(DayLocator(interval=max(1, len(upto['day'].unique()) // 8)))
            ax.xaxis.set_major_formatter(DateFormatter('%b %#d' if _windows() else '%b %-d'))
            ax.tick_params(axis='x', labelsize=8)

        p.figure(cum_plot, 2.7, f'Figure 2. Cumulative profit by agent since {us_date(first)}')
        p.paragraph('Note: This is a paper-trading test. Each schedule is locked in before the noon deadline on the '
                    'previous day and then scored against the published day-ahead prices; no order is ever sent to '
                    'the market. Profits already include a wear cost of €10 per MWh charged or discharged, and the '
                    'battery is rated at 1 MW / 2 MWh.', size=9, color=MUTED)
        p.close()
        if public:
            return path

        p = Page(pdf, 3)
        p.heading('4. Day-Ahead Prices')
        p.paragraph(price_text(price))
        rows = [[us_clock(q), f'{price[q]:,.2f}', us_clock(q + 24), f'{price[q + 24]:,.2f}', us_clock(q + 48),
                 f'{price[q + 48]:,.2f}', us_clock(q + 72), f'{price[q + 72]:,.2f}'] for q in range(24)]
        p.table(['Time', 'EUR/MWh', 'Time', 'EUR/MWh', 'Time', 'EUR/MWh', 'Time', 'EUR/MWh'], rows,
                [0.09, 0.11, 0.09, 0.11, 0.09, 0.11, 0.09, 0.11],
                f'Table 2. Day-ahead price for each quarter-hour, Polish bidding zone, {us_date(day)} (Warsaw time)',
                source=SOURCE)
        p.close()
    return path


# ---------------------------------------------------------------- wording (American English, a C1 student's voice)
def _windows():
    import os
    return os.name == 'nt'


def us_date(d, weekday=False):
    d = pd.Timestamp(d)
    return (f'{d:%A}, ' if weekday else '') + f'{d:%B} {d.day}, {d.year}'


def us_time(t):
    t = pd.Timestamp(t)
    return f'{(t.hour % 12) or 12}:{t.minute:02d} {"AM" if t.hour < 12 else "PM"}'


def us_clock(q):
    """Quarter-hour index as a 12-hour clock time."""
    h, m = divmod(q * 15, 60)
    return f'{(h % 12) or 12}:{m:02d} {"AM" if h < 12 else "PM"}'


def money(v):
    return f'{v:,.2f}'


def euro(v):
    return f'-€{abs(v):,.2f}' if v < 0 else f'€{v:,.2f}'


PROSE = {'milp_lear': 'the MILP agent with the LEAR forecast', 'milp_profile': 'the MILP agent with the 7-day average forecast',
         'milp_yesterday': "the MILP agent that plans on yesterday's prices", 'rule': 'the threshold rule',
         'idle': 'doing nothing'}


def prose(key):
    return PROSE.get(key) or (f'PPO (seed {key.split("_")[1]})' if key.startswith('ppo_') else key)


def shown_agents(today, commits):
    """At most four schedules in Figure 1: the day's best agent, the best of each other group, and the rule."""
    ranked = [a for a in today.sort_values(ascending=False).index if a in commits and a != 'idle']
    picks = ranked[:1]
    for group in ('milp_', 'ppo_', 'rule'):
        best = next((a for a in ranked if a.startswith(group)), None)
        if best and best not in picks:
            picks.append(best)
    return picks[:4]


def summary_text(day, today, agents, bound_today, cum, mean, first, chain):
    if not agents:
        return 'No agent traded on this day, so there is nothing to compare yet.'
    best = agents[0]
    share = 100 * today[best] / bound_today if bound_today else float('nan')
    out = [f'On {us_date(day, weekday=True)}, the best result came from {prose(best)}, which earned '
           f'{euro(today[best])}. That is about {share:.0f}% of what a trader with perfect foresight could have '
           f'made ({euro(bound_today)}), so roughly {100 - share:.0f}% of the possible profit was left on the table.']
    lost = [prose(a) for a in agents if today[a] < -1e-9]
    traded = [a for a in agents if a != 'idle']
    if lost:
        out.append(f'However, {_join(lost)} ended the day with a loss, which shows that a poor forecast can '
                   'actually cost money rather than just reduce the gain.')
    elif len(traded) > 1:
        out.append('Encouragingly, none of the agents lost money, and every trading agent beat simply doing nothing.')
    else:
        out.append('Since only one trading agent was active, a fair comparison between strategies is not possible yet.')
    if first < day:
        leader = max((a for a in cum.index if a not in ('ceiling', 'idle')), key=lambda a: cum[a], default=None)
        if leader:
            out.append(f'Looking at the whole test so far, {prose(leader)} is in the lead with '
                       f'{euro(cum[leader])} in total, or {euro(mean[leader])} per day on average.')
    return ' '.join(out)


def status_text(chain, ok, problems, day, next_day, next_done, skips, n_day, total):
    out = [f'The hash chain of the ledger is intact ({len(chain):,} entries), which means that none of the earlier '
           'entries has been changed since it was written.' if ok else
           f'Warning: the ledger check failed ({problems[0]}). The results should not be used until this is fixed.']
    if next_done:
        out.append(f'The schedules for {us_date(next_day)} were locked in before the noon deadline for '
                   f'{len(next_done)} agents.')
    else:
        out.append(f'The schedules for {us_date(next_day)} have not been fixed yet; they are due before noon '
                   f'(Warsaw time) on {us_date(day)}.')
    if skips:
        n = len(skips)
        out.append(f'{n} agent{"s are" if n > 1 else " is"} still waiting for enough price history. The test '
                   'deliberately starts from fresh prices, so the forecasts that need a full week of data '
                   '(the 7-day average and LEAR, which the PPO agents and the threshold rule also rely on) '
                   f'can only join once seven live days have been published.')
    remaining = total - n_day
    out.append(f'This was day {n_day} of the planned {total}-day test.' + (
        f' There {"are" if remaining > 1 else "is"} {remaining} day{"s" if remaining > 1 else ""} to go.'
        if remaining > 0 else ' The planned test period is now complete.'))
    return ' '.join(out)


def price_text(price):
    lo, hi = int(np.argmin(price)), int(np.argmax(price))
    spread = price[hi] - price[lo]
    return (f'Prices averaged €{price.mean():,.2f}/MWh over the day. The cheapest quarter-hour was at '
            f'{us_clock(lo)} (€{price[lo]:,.2f}/MWh) and the most expensive one at {us_clock(hi)} '
            f'(€{price[hi]:,.2f}/MWh), which gives a spread of €{spread:,.2f}/MWh. Since a battery earns money by '
            'buying cheap and selling expensive, a wide spread like this is generally good news for arbitrage. '
            'The full list of quarter-hour prices is given in Table 2.')


def _join(items):
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ', and ' + items[-1]



def _wrap(s, width):
    import textwrap
    return '\n'.join(textwrap.wrap(s, width))


PUBLIC = live.LEDGER.parent              # results/live_paper_trading in the repository


def missing_reports(ledger=live.LEDGER, where=None):
    """Scored days without a report in `where` (the desktop folder by default)."""
    scores, _ = tables(live.read(ledger))
    if scores.empty:
        return []
    where = where or folder()
    days = sorted(scores['day'].unique())
    return [d for d in days if not (where / f'GridMind_daily_report_{pd.Timestamp(d).date()}.pdf').exists()]


def publish_summary(ledger=live.LEDGER, out=PUBLIC):
    """README.md and cumulative_profit.png for GitHub: standings, status and links, without prices."""
    thesis_style()
    chain = live.read(ledger)
    scores, first = tables(chain)
    if first is None:
        return None
    ok, problems = live.verify(ledger)
    out.mkdir(parents=True, exist_ok=True)
    if scores.empty:                                     # committed, nothing published yet
        days = sorted({e['day'] for e in chain if e['kind'] == 'commit'})
        (out / 'README.md').write_text('\n'.join([
            '# Live paper test', '',
            f'The test started on {us_date(first)}. Schedules are fixed for: {", ".join(days)}. No day has been '
            'scored yet; the first result appears here after the day-ahead prices are published (about 1 PM '
            'Warsaw time on the day before delivery).', '',
            f'Ledger: {"intact" if ok else "BROKEN"} ({len(chain)} entries). How it works: '
            '[docs/GRIDMIND_LAB.md](../../docs/GRIDMIND_LAB.md).', '']), encoding='utf-8', newline='\n')
        return out / 'README.md'
    last = scores['day'].max()
    bound = scores[scores['agent'] == 'ceiling'].set_index('day')['eur']
    rows = []
    for a, g in scores.groupby('agent'):
        b = bound.loc[bound.index.isin(g['day'])].sum()
        rows.append((g['eur'].sum(), a, len(g), g['eur'].mean(), 100 * g['eur'].sum() / b if b else float('nan'),
                     int((g['eur'] < -1e-9).sum())))
    rows.sort(key=lambda r: (r[1] != 'ceiling', -r[0]))
    n_day, total = (last - first).days + 1, test_days()

    fig = Figure(figsize=(6.3, 3.4), layout='constrained')
    ax = fig.add_subplot()
    for a, g in scores.groupby('agent'):
        g = g.sort_values('day')
        ax.plot(g['day'], g['eur'].cumsum(), marker='o', ms=3, lw=1.3, color=AGENT_COLORS.get(a, INK),
                ls='--' if a == 'ceiling' else '-', label=label(a, chain))
    ax.set_ylabel('Cumulative profit (EUR)')
    ax.xaxis.set_major_locator(DayLocator(interval=max(1, n_day // 8)))
    ax.xaxis.set_major_formatter(DateFormatter('%b %#d' if _windows() else '%b %-d'))
    ax.legend(frameon=False, fontsize=7, ncol=2, loc='upper left')
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / 'cumulative_profit.png', dpi=150)

    lines = ['# Live paper test', '',
             f'Day {n_day} of {total} · last scored delivery day: **{us_date(last)}** · ledger '
             + (f'intact ({len(chain):,} entries)' if ok else f'**BROKEN**: {problems[0]}') + f' · updated '
             f'{us_date(datetime.now())}, {us_time(datetime.now())} (Warsaw)', '',
             'Every morning, each agent fixes its schedule for the next day before the 12:00 day-ahead gate. Once '
             'the prices are published, the schedule is scored. Nothing is sent to the market: this is paper '
             'trading with a 1 MW / 2 MWh battery, and profits include a wear cost of €10 per MWh moved. The test '
             f'started from fresh prices on {us_date(first)}, so the agents that need a week of history joined '
             'later (see the Days column).', '',
             '## Standings', '',
             '| Agent | Days | Total (EUR) | Per day (EUR) | % of bound | Losing days |',
             '|---|---:|---:|---:|---:|---:|']
    for tot, a, days, mean, share, losses in rows:
        lines.append(f'| {label(a, chain)} | {days} | {tot:,.2f} | {mean:,.2f} | {share:.1f} | {losses} |')
    lines += ['', '"% of bound" compares an agent with perfect foresight on the same days.', '',
              '## Cumulative profit', '', '![Cumulative profit by agent](cumulative_profit.png)', '',
              '## Daily reports', '']
    for d in sorted(scores['day'].unique(), reverse=True):
        name = f'GridMind_daily_report_{pd.Timestamp(d).date()}.pdf'
        if (out / 'reports' / name).exists():
            lines.append(f'- [{us_date(d, weekday=True)}](reports/{name})')
    lines += ['', '## Files', '',
              '- `ledger.jsonl`: the hash-chained ledger (schedules, scores, hashes). Check it with '
              '`python live_task.py status` in GridMind Lab, or recompute each SHA-256 over the entry without '
              'its `hash` field.',
              '- `../../data/polish/live/provenance.json`: SHA-256 of every downloaded price file.',
              '- ENTSO-E prices are not in this repository: their license does not allow redistribution. The '
              'public reports leave them out; anyone with an ENTSO-E token can download the same days and check '
              'them against the hashes.', '',
              'How the test and the desktop workbench work: [docs/GRIDMIND_LAB.md](../../docs/GRIDMIND_LAB.md).', '']
    (out / 'README.md').write_text('\n'.join(lines), encoding='utf-8', newline='\n')
    return out / 'README.md'
