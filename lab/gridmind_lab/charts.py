"""Thesis figures from the result files, in one style, with the LaTeX that places them.

Style follows the FEM thesis rules (edition 12): Times,
sized for the 15 cm text width, exported at 300 dpi (PNG) and as vector PDF. The caption
and the "Source:" line belong in LaTeX (\\caption, \\figsource), not inside the image.
"""
import json
import re

import numpy as np
import pandas as pd
from matplotlib import rcParams
from matplotlib.figure import Figure

from .config import REPO
from .style import AGENT_COLORS, AMBER, BLUE, INK

CM = 1 / 2.54
TEXT_WIDTH_CM = 15.0


def thesis_style():
    rcParams.update({
        'font.family': 'serif', 'font.serif': ['Times New Roman', 'Times', 'DejaVu Serif'],
        'font.size': 10, 'axes.titlesize': 10, 'axes.labelsize': 10, 'legend.fontsize': 9,
        'xtick.labelsize': 9, 'ytick.labelsize': 9, 'axes.linewidth': 0.8,
        'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True,
        'grid.color': '#D5DCD8', 'grid.linewidth': 0.6, 'savefig.dpi': 300, 'pdf.fonttype': 42,
    })


def new_figure(height_cm=7.5):
    thesis_style()
    return Figure(figsize=(TEXT_WIDTH_CM * CM, height_cm * CM), layout='constrained')


def load(rel):
    return json.loads((REPO / rel).read_text(encoding='utf-8'))


# ---------------------------------------------------------------- templates (result files)
def forecast_profit(fig):
    wf = load('results/polish_forecast/results.json')['walk_forward']
    prof = load('results/polish_profile/results.json')['methods']['profile_7d']
    rows = [('Last week\'s prices', wf['naive_d7']), ('Yesterday\'s prices', wf['naive_d1']),
            ('Gradient boosting', wf['gbm']), ('LEAR-style LASSO', wf['lear']),
            ('Average of last 7 days', {'eur_per_day': prof['eur_per_day'], 'mae': prof['mae_eur_mwh']})]
    ax = fig.add_subplot()
    y = np.arange(len(rows))
    vals = [r[1]['eur_per_day'] for r in rows]
    ax.barh(y, vals, color=['#C9D6DE', '#A9C3D3', '#5F8FB3', BLUE, '#7FA7C2'], height=0.6)
    ax.axvline(wf['oracle_eur_per_day'], color=INK, ls='--', lw=1)
    ax.text(wf['oracle_eur_per_day'], len(rows) - 0.4, ' real prices known', va='center', fontsize=8)
    for i, (_, r) in enumerate(rows):
        ax.text(vals[i] + 2, i, f"{vals[i]:.2f}  (MAE {r['mae']:.1f})", va='center', fontsize=8.5)
    ax.set_yticks(y, [r[0] for r in rows])
    ax.set_xlim(0, wf['oracle_eur_per_day'] * 1.22)
    ax.set_xlabel('MILP profit at realized prices, EUR/day (January–June 2026)')
    ax.grid(axis='y', visible=False)


def error_vs_profit(fig):
    sens = load('results/polish_controls/results.json')['sensitivity']
    wf = load('results/polish_forecast/results.json')['walk_forward']
    prof = load('results/polish_profile/results.json')['methods']['profile_7d']
    ax = fig.add_subplot()
    sc = [r for r in sens['lear_error_scaled'] if r['scale'] <= 1.0]
    ax.plot([r['mae_eur_mwh'] for r in sc], [r['eur_per_day'] for r in sc], '-o', color=BLUE, ms=3.5,
            label='real prices + scaled LEAR error')
    nz = sens['independent_noise']
    ax.plot([r['mae_eur_mwh'] for r in nz], [r['eur_per_day'] for r in nz], '-s', color=AMBER, ms=3.5,
            label='real prices + independent noise')
    # (label, MAE, EUR/day, label offset in points): offsets keep the close points readable
    pts = [('yesterday\'s prices', wf['naive_d1']['mae'], wf['naive_d1']['eur_per_day'], (8, -12)),
           ('LEAR', wf['lear']['mae'], wf['lear']['eur_per_day'], (-14, -14)),
           ('boosting', wf['gbm']['mae'], wf['gbm']['eur_per_day'], (-12, 9)),
           ('7-day average', prof['mae_eur_mwh'], prof['eur_per_day'], (8, 6))]
    for name, x, yv, off in pts:
        ax.plot(x, yv, 'D', color=INK, ms=4)
        ax.annotate(name, (x, yv), xytext=off, textcoords='offset points', fontsize=8)
    ax.set_xlabel('Mean absolute forecast error, EUR/MWh')
    ax.set_ylabel('MILP profit, EUR/day')
    ax.legend(frameon=False, loc='lower left')


def ppo_budget(fig):
    base = load('results/polish_rl/results.json')
    abl = load('results/polish_rl_ablation/results.json')['arms']
    arms = [('300', [r['june_eur_per_day'] for r in base['runs']]),
            ('1,000', [r['june_eur_per_day'] for r in abl['forecast_1000']['runs']]),
            ('2,000', [r['june_eur_per_day'] for r in abl['forecast_2000']['runs']])]
    rule = load('results/polish_controls/results.json')['controllers']['june']['rule_lear_k10']['eur_per_day']
    ax = fig.add_subplot()
    for i, (_, vals) in enumerate(arms):
        ax.scatter(np.full(len(vals), i) + np.linspace(-0.12, 0.12, len(vals)), vals, color='#C7752A', s=18, zorder=3)
        ax.plot([i - 0.25, i + 0.25], [np.mean(vals)] * 2, color=INK, lw=2)
    for yv, label, col in [(base['baselines_june']['oracle']['eur_per_day'], 'real prices known', '#8FA3B0'),
                           (base['baselines_june']['milp_lear']['eur_per_day'], 'MILP, same forecast', BLUE),
                           (rule, 'threshold rule', '#8A5A00')]:
        ax.hlines(yv, -0.5, 2.4, color=col, ls='--', lw=1)
        ax.text(2.45, yv, f'{label} ({yv:.0f})', va='center', fontsize=8, color=col)
    ax.set_xticks(range(3), [a[0] for a in arms])
    ax.set_xlim(-0.5, 3.6)
    ax.set_xlabel('PPO training updates (dots: five seeds; bar: mean)')
    ax.set_ylabel('Profit, EUR/day (June 2026)')


def monthly_profit(fig):
    d = pd.read_csv(REPO / 'results/polish_profile/daily.csv', parse_dates=['day'])
    g = d.groupby(d.day.dt.month)[['oracle', 'lear', 'profile_7d', 'naive_d1']].mean()
    ax = fig.add_subplot()
    x, w = np.arange(len(g)), 0.2
    for k, (col, label, color) in enumerate([('oracle', 'real prices known', '#8FA3B0'), ('lear', 'LEAR', BLUE),
                                             ('profile_7d', '7-day average', '#7FA7C2'), ('naive_d1', 'yesterday', '#C9D6DE')]):
        ax.bar(x + (k - 1.5) * w, g[col], w, label=label, color=color)
    ax.set_xticks(x, ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'][:len(g)])
    ax.set_ylabel('MILP profit, EUR/day')
    ax.legend(frameon=False, ncol=4, loc='upper left')
    ax.grid(axis='x', visible=False)


def pilot_spread(fig):
    d = pd.read_csv(REPO / 'results/polish_pilot/daily.csv', parse_dates=['day'])
    ax = fig.add_subplot()
    ax.plot(d.day, d.spread_eur_mwh, color='#A9C3D3', lw=0.8, label='daily spread')
    ax.plot(d.day, d.spread_eur_mwh.rolling(7, min_periods=1).mean(), color=BLUE, lw=1.6, label='7-day mean')
    ax.set_ylabel('Max − min price, EUR/MWh')
    ax.legend(frameon=False)
    fig.autofmt_xdate()


# ---------------------------------------------------------------- figures from a lab run
def lab_day(fig, record, agents=('ceiling', 'milp_lear', 'ppo_11', 'rule')):
    t = np.arange(96) / 4
    ax1, ax2 = fig.subplots(2, 1, sharex=True, height_ratios=[1, 1.1])
    ax1.plot(t, record['price'], color=INK, lw=1.2, label='realized price')
    name = next((k for k in ('lear', 'profile', 'yesterday') if k in record['forecast']), None)
    if name:
        names = {'lear': 'LEAR', 'profile': '7-day average', 'yesterday': "yesterday's prices"}
        ax1.plot(t, record['forecast'][name], color=BLUE, lw=1, ls='--', label=f'forecast ({names[name]})')
    ax1.set_ylabel('EUR/MWh')
    ax1.legend(frameon=False, ncol=2, loc='upper left')
    b = record['battery']
    e0 = b['energy_mwh'] * b['target_fraction']
    for key in agents:
        a = record['agents'].get(key)
        if a and a['available']:                       # stored energy at the end of each quarter-hour, from 00:00
            ax2.plot(np.arange(97) / 4, [e0, *a['soc']], lw=1.3, color=AGENT_COLORS.get(key, INK),
                     label=a['label'].replace(' · ', ', '))
    ax2.set_ylabel('Stored energy, MWh')
    ax2.set_xlabel('Hour of the delivery day')
    ax2.set_xticks(range(0, 25, 3))
    ax2.legend(frameon=False, fontsize=7.5, ncol=2, loc='upper center', bbox_to_anchor=(0.5, -0.32))


def lab_period(fig, records, agents=('ceiling', 'milp_lear', 'milp_profile', 'ppo_11', 'rule')):
    days = pd.to_datetime([r['day'] for r in records])
    ax = fig.add_subplot()
    for key in agents:
        vals = [r['agents'][key]['total_eur'] if r['agents'][key]['available'] else np.nan for r in records]
        if not np.all(np.isnan(vals)):
            ax.plot(days, np.nancumsum(vals), lw=1.4, color=AGENT_COLORS.get(key, INK), label=records[0]['agents'][key]['label'])
    ax.set_ylabel('Cumulative profit, EUR')
    ax.legend(frameon=False, fontsize=8)
    fig.autofmt_xdate()


TEMPLATES = {
    'forecast_profit': ('Forecasters ranked by the profit of their schedule', forecast_profit,
                        'MILP profit by forecaster, January–June 2026, with the mean absolute error',
                        'own study based on ENTSO-E Transparency Platform 12.1.D'),
    'error_vs_profit': ('Forecast error against lost profit', error_vs_profit,
                        'Forecast error against MILP profit: scaled LEAR error, independent noise and the forecasters',
                        'own study based on ENTSO-E Transparency Platform 12.1.D'),
    'ppo_budget': ('PPO training budget against MILP', ppo_budget,
                   'Profit of PPO by training budget against MILP and the threshold rule, June 2026 (validation)',
                   'own study'),
    'monthly_profit': ('Profit by month and forecaster', monthly_profit,
                       'Mean daily MILP profit by month and forecaster, January–June 2026',
                       'own study based on ENTSO-E Transparency Platform 12.1.D'),
    'pilot_spread': ('Daily price spread, development period', pilot_spread,
                     'Daily spread of Polish day-ahead prices, October 2025 – June 2026',
                     'own study based on ENTSO-E Transparency Platform 12.1.D'),
}


def slug(text):
    return re.sub(r'[^a-z0-9]+', '_', text.lower())[:64].strip('_') or 'figure'


def latex_snippet(name, caption, source, width='\\textwidth'):
    """Figure block following the FEM rules (caption below, source line, chapter numbering)."""
    caption = caption.rstrip('.')                     # no full stop at the end of a caption
    return (f'\\begin{{figure}}[ht]\n  \\centering\n  \\includegraphics[width={width}]{{figures/{name}.pdf}}\n'
            f'  \\caption{{{caption}}}\\label{{fig:{name}}}\n  \\figsource{{{source}}}\n\\end{{figure}}\n')


def export(fig, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    png, pdf = folder / f'{name}.png', folder / f'{name}.pdf'
    fig.savefig(png, dpi=300)
    fig.savefig(pdf)
    return png, pdf
