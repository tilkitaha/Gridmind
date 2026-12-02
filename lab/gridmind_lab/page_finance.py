"""Finance page: what a simulated trading result is worth as an investment (NPV, IRR, payback, LCOS)."""
import json
from dataclasses import asdict
from datetime import datetime

import numpy as np
from matplotlib.ticker import FuncFormatter
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import output
from .engine import finance
from .engine.publish import publish
from .style import AGENT_COLORS, AMBER, BLUE, INK, RED
from .widgets import Canvas, swatch

# field, label, unit, minimum, maximum, decimals
FIELDS = [
    ('capex_eur_per_kwh', 'Energy CAPEX', 'EUR/kWh', 0, 5000, 0),
    ('capex_eur_per_kw', 'Power CAPEX', 'EUR/kW', 0, 5000, 0),
    ('capex_fixed_eur', 'Fixed project cost', 'EUR', 0, 1e9, 0),
    ('om_pct_capex', 'Fixed O&&M', '% of CAPEX a year', 0, 20, 2),
    ('fee_eur_per_mwh_charged', 'Charges on bought energy', 'EUR/MWh', 0, 500, 2),
    ('fee_eur_per_mwh_discharged', 'Charges on sold energy', 'EUR/MWh', 0, 500, 2),
    ('other_income_eur_per_mw_year', 'Other income (capacity, reserves)', 'EUR/MW a year', 0, 1e6, 0),
    ('discount_rate_pct', 'Discount rate (WACC)', '%', -50, 50, 2),
    ('tax_rate_pct', 'Income tax', '%', 0, 99, 1),
    ('calendar_life_years', 'Calendar life', 'years', 1, 40, 0),
    ('cycle_life', 'Cycle life', 'full cycles', 1, 100000, 0),
    ('fade_pct_per_year', 'Capacity fade', '% a year', 0, 50, 2),
    ('margin_change_pct_per_year', 'Trading margin change', '% a year', -50, 50, 2),
    ('end_value_pct_capex', 'End-of-life value', '% of CAPEX', 0, 100, 1),
    ('days_per_year', 'Trading days', 'per year', 1, 366, 0),
]
THOUSANDS = FuncFormatter(lambda v, _pos: f'{v / 1000:,.0f}'.replace(',', ' '))
PPO_TRAINED_UNTIL = '2026-06-01'          # first day the PPO checkpoints did not train on
SOURCE = ('own study; NPV and IRR after Brealey, Myers and Allen (2020), LCOS after Schmidt et al. (2019); '
          'trading from ENTSO-E Transparency Platform 12.1.D')


def eur(v):
    return '—' if v is None or not np.isfinite(v) else f'{v:,.0f} EUR'.replace(',', ' ')


def years(v):
    return 'not reached' if v is None else f'{v:.1f} years'


# ---------------------------------------------------------------- figures (also redrawn by Chart studio)
def draw_cash_flow(fig, res):
    ax = fig.add_subplot()
    rows = res['years']
    t = [r['year'] for r in rows]
    cf = [r['cash_flow'] for r in rows]
    ax.bar(t, cf, color=[RED if v < 0 else BLUE for v in cf], width=0.7, label='cash flow')
    ax.plot(t, np.cumsum([r['discounted'] for r in rows]), color=AMBER, lw=1.6, marker='o', ms=3,
            label='cumulative discounted cash flow')
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xlabel('Year')
    ax.set_ylabel('Thousand EUR')
    ax.yaxis.set_major_formatter(THOUSANDS)
    ax.legend(frameon=False, loc='lower right')


def draw_tornado(fig, base, rows):
    ax = fig.add_subplot()
    for i, r in enumerate(rows):
        ax.barh(i, r['high'] - r['low'], left=r['low'], color=BLUE, height=0.6)
    ax.axvline(base, color=INK, lw=1)
    ax.set_yticks(range(len(rows)), [r['label'] for r in rows])
    ax.xaxis.set_major_formatter(THOUSANDS)
    ax.set_xlabel('NPV, thousand EUR (base case at the line)')


def draw_agents(fig, results):
    ax = fig.add_subplot()
    items = sorted(results.items(), key=lambda kv: kv[1]['npv_eur'])
    ax.barh(range(len(items)), [r['npv_eur'] for _, r in items],
            color=[AGENT_COLORS.get(k, INK) for k, _ in items], height=0.6)
    ax.set_yticks(range(len(items)), [r['label'] for _, r in items])
    ax.axvline(0, color=INK, lw=0.8)
    ax.xaxis.set_major_formatter(THOUSANDS)
    ax.set_xlabel('NPV, thousand EUR')


class FinancePage(QWidget):
    to_charts = Signal(object, str)
    want_period = Signal(str, str)          # ask the simulation lab to run [first, last]

    def __init__(self, status):
        super().__init__()
        self.status, self.period, self.result = status, None, None
        lay = QVBoxLayout(self)
        head = QLabel('Finance', objectName='title')
        sub = QLabel('The trading result of a simulated period, turned into an investment case: cash flows, NPV, '
                     'IRR, payback and the levelised cost of storage. Every value is entered by hand; the defaults '
                     'are placeholders to be replaced by cited values.', objectName='subtitle')
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)
        split = QSplitter()
        split.addWidget(self._left())
        split.addWidget(self._right())
        split.setSizes([560, 860])
        lay.addWidget(split, 1)
        self._empty()

    # ------------------------------------------------------------ layout
    def _left(self):
        box = QWidget()
        v = QVBoxLayout(box)
        trade = QGroupBox('Trading result')
        tv = QVBoxLayout(trade)
        self.period_text = QLabel()
        self.period_text.setWordWrap(True)
        tv.addWidget(self.period_text)
        self.agent = QComboBox()
        self.agent.currentIndexChanged.connect(self.recompute)
        tv.addWidget(self.agent)
        self.run_btn = QPushButton('Simulate January–June 2026 with the lab battery')
        self.run_btn.clicked.connect(self._ask_period)
        tv.addWidget(self.run_btn)
        v.addWidget(trade)
        inv = QGroupBox('Investment and costs')
        form = QFormLayout(inv)
        self.boxes = {}
        defaults = finance.Inputs()
        for key, label, unit, lo, hi, dec in FIELDS:
            b = QDoubleSpinBox()
            b.setRange(lo, hi)
            b.setDecimals(dec)
            b.setSuffix(f' {unit}')
            b.setValue(getattr(defaults, key))
            b.setKeyboardTracking(False)
            b.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            b.valueChanged.connect(self.recompute)
            form.addRow(label, b)
            self.boxes[key] = b
        v.addWidget(inv)
        note = QLabel('Wear: the simulation subtracts a wear cost per MWh; here it is replaced by the cycle '
                      'life and the capacity fade, so it is not counted twice. Taxes: straight-line '
                      'depreciation over the life, no loss carry-forward.', objectName='note')
        note.setWordWrap(True)
        v.addWidget(note)
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(box)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(540)
        return scroll

    def _right(self):
        right = QWidget()
        v = QVBoxLayout(right)
        grid = QGridLayout()
        grid.setHorizontalSpacing(32)
        self.metrics = {}
        for i, (key, label) in enumerate([('npv', 'Net present value'), ('irr', 'Internal rate of return'),
                                          ('payback', 'Payback: simple · discounted'), ('lcos', 'LCOS against sale price'),
                                          ('breakeven', 'Break-even energy CAPEX'), ('life', 'Life')]):
            cell = QVBoxLayout()
            value = QLabel('—', objectName='metric')
            cell.addWidget(QLabel(label, objectName='metriclabel'))
            cell.addWidget(value)
            grid.addLayout(cell, i // 3, i % 3)
            self.metrics[key] = value
        v.addLayout(grid)
        self.warning = QLabel(objectName='note')
        self.warning.setWordWrap(True)
        v.addWidget(self.warning)
        self.tabs = QTabWidget()
        self.flow_canvas, self.tornado_canvas, self.agents_canvas = Canvas(7), Canvas(7), Canvas(7)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(['Year', 'Trading margin', 'Charges', 'Other income', 'O&M', 'Tax',
                                              'Cash flow', 'Discounted', 'MWh sold'])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabs.addTab(self.flow_canvas, 'Cash flow')
        self.tabs.addTab(self.tornado_canvas, 'Sensitivity')
        self.tabs.addTab(self.agents_canvas, 'Agents compared')
        self.tabs.addTab(self.table, 'Year by year')
        v.addWidget(self.tabs, 1)
        row = QHBoxLayout()
        send = QPushButton('Send this chart to Chart studio')
        send.clicked.connect(self._send)
        save = QPushButton('Save results')
        save.clicked.connect(self._save)
        pub = QPushButton('Add to the thesis repository', objectName='primary')
        pub.setToolTip('Copies the results into results/finance of the repository, ready to commit; never overwrites')
        pub.clicked.connect(self._publish)
        for w in (send, save, pub):
            row.addWidget(w)
        row.addStretch(1)
        v.addLayout(row)
        src = QLabel('Sources: NPV, IRR and payback after Brealey, Myers and Allen (2020); LCOS after Schmidt et al. '
                     '(2019); 19% is the standard Polish CIT rate (CIT Act, art. 19).', objectName='note')
        src.setWordWrap(True)
        v.addWidget(src)
        return right

    # ------------------------------------------------------------ data
    def _ask_period(self):
        self.run_btn.setEnabled(False)
        self.run_btn.setText('Running in the Simulation lab…')
        self.want_period.emit('2026-01-01', '2026-06-30')

    def receive_failed(self):
        self.run_btn.setEnabled(True)
        self.run_btn.setText('Simulate January–June 2026 with the lab battery')
        self.status('The Simulation lab could not run January–June 2026; see the note under its Run button')

    def receive_period(self, period):
        # PPO was trained on January-May 2026: its profit on those days is in-sample, not a result
        if period['first'] < PPO_TRAINED_UNTIL:
            period = {**period, 'summary': {k: v for k, v in period['summary'].items() if not k.startswith('ppo_')}}
        self.period = period
        self.run_btn.setEnabled(True)
        self.run_btn.setText('Simulate January–June 2026 with the lab battery')
        b = period['battery']
        self.period_text.setText(f"{period['first']} – {period['last']} ({period['days']} days), battery "
                                 f"{b['power_mw']:g} MW / {b['energy_mwh']:g} MWh. Choose the agent whose trading is "
                                 'financed' + (' (PPO is left out: it was trained on January–May 2026):'
                                               if period['first'] < PPO_TRAINED_UNTIL else ':'))
        self.agent.blockSignals(True)
        self.agent.clear()
        for key, row in period['summary'].items():
            if row.get('available') and key not in ('idle',):
                self.agent.addItem(swatch(AGENT_COLORS.get(key, INK)), row['label'], key)
        best = max(range(self.agent.count()),
                   key=lambda i: period['summary'][self.agent.itemData(i)]['eur_per_day']
                   if self.agent.itemData(i) != 'ceiling' else -1e18, default=0)
        self.agent.setCurrentIndex(best)
        self.agent.blockSignals(False)
        self.recompute()

    def _empty(self):
        self.period_text.setText('No trading result yet. Run a period in the Simulation lab, or press the button '
                                 'below.')
        for m in self.metrics.values():
            m.setText('—')
        for c in (self.flow_canvas, self.tornado_canvas, self.agents_canvas):
            c.reset()
            c.figure.text(0.5, 0.5, 'Needs a simulated period', ha='center', va='center', color='#56626B')
            c.draw_idle()

    def inputs(self):
        b = self.period['battery']
        values = {k: box.value() for k, box in self.boxes.items()}
        values['calendar_life_years'] = int(values['calendar_life_years'])
        return finance.Inputs(energy_mwh=b['energy_mwh'], power_mw=min(b['power_mw'], b['grid_mw']), **values)

    def recompute(self):
        if not self.period or self.agent.currentData() is None:
            return
        try:
            inp = self.inputs()
            summary = self.period['summary']
            trade = finance.Trading.from_summary(summary[self.agent.currentData()])
            res = finance.evaluate(inp, trade)
            base, tornado = finance.sensitivity(inp, trade)
            by_agent = {k: {**finance.evaluate(inp, finance.Trading.from_summary(r)), 'label': r['label']}
                        for k, r in summary.items() if r.get('available') and k not in ('idle', 'ceiling')}
        except ValueError as e:
            self.warning.setText(f'Check the inputs: {e}')
            return
        self.result = {'agent': self.agent.currentData(), 'label': self.agent.currentText(), 'period': {
            k: self.period[k] for k in ('first', 'last', 'days', 'battery')}, 'evaluation': res,
            'sensitivity': {'base_npv_eur': base, 'rows': tornado},
            'agents': {k: {x: v[x] for x in ('label', 'npv_eur', 'irr_pct', 'lcos_eur_per_mwh', 'payback_years')}
                       for k, v in by_agent.items()}}
        self._show(res, base, tornado, by_agent)

    def _show(self, res, base, tornado, by_agent):
        m = self.metrics
        m['npv'].setText(eur(res['npv_eur']))
        m['npv'].setStyleSheet(f"color: {BLUE if res['npv_eur'] >= 0 else RED}")
        m['irr'].setText('—' if res['irr_pct'] is None else f"{res['irr_pct']:.1f} %")
        m['payback'].setText(f"{years(res['payback_years'])} · {years(res['discounted_payback_years'])}")
        m['lcos'].setText(f"{res['lcos_eur_per_mwh']:.0f} vs {res['sale_price_eur_per_mwh']:.0f} EUR/MWh")
        be = res['break_even_capex_eur_per_kwh']
        m['breakeven'].setText('—' if be is None else f'{be:.0f} EUR/kWh')
        m['life'].setText(f"{res['life_years']} years ({res['life_limited_by']}), {res['cycles_per_year']:.0f} cycles/yr")
        days = self.period['days']
        self.warning.setText(f'Based on {days} simulated days scaled to a year: seasons that were not simulated are '
                             'assumed to trade like these days.' if days < 365 else '')
        self._draw(self.flow_canvas, lambda f: draw_cash_flow(f, res))
        self._draw(self.tornado_canvas, lambda f: draw_tornado(f, base, tornado))
        self._draw(self.agents_canvas, lambda f: draw_agents(f, by_agent))
        rows = res['years']
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r['year'], r.get('trading_margin', 0), -r.get('fees', 0), r.get('other_income', 0), -r.get('om', 0),
                    -r.get('tax', 0), r['cash_flow'], r['discounted'], r.get('discharged_mwh', 0)]
            for j, v in enumerate(vals):
                item = QTableWidgetItem(str(v) if j == 0 else f'{v:,.0f}'.replace(',', ' '))
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, j, item)

    @staticmethod
    def _draw(canvas, fn):
        fig = canvas.reset()
        fn(fig)
        canvas.draw_idle()

    # ------------------------------------------------------------ output
    def _name(self):
        return f"finance_{self.result['agent']}_{self.period['first'][:7]}_{self.period['last'][:7]}"

    def _send(self):
        if not self.result:
            return
        res, sens, label = self.result['evaluation'], self.result['sensitivity'], self.result['label']
        b = self.period['battery']
        battery = f"{b['power_mw']:g} MW / {b['energy_mwh']:g} MWh"
        tab = self.tabs.currentIndex()
        figure = [
            ('cash flow', lambda f: draw_cash_flow(f, res),
             f'Annual and cumulative discounted cash flow of a {battery} battery traded by {label}'),
            ('sensitivity', lambda f: draw_tornado(f, sens['base_npv_eur'], sens['rows']),
             f'Sensitivity of the NPV to the main inputs, {battery} battery traded by {label}'),
            ('agents', lambda f: draw_agents(f, self.result['agents']),
             f'NPV of a {battery} battery by trading agent'),
        ][min(tab, 2)]
        self.to_charts.emit({'title': f'{figure[0]} ({label})', 'draw': figure[1], 'caption': figure[2],
                             'source': SOURCE, 'name': f'{self._name()}_{figure[0].replace(" ", "_")}'},
                            f'finance_{figure[0]}')

    def _payload(self):
        inp = asdict(self.inputs())
        cols = ('year', 'trading_margin', 'fees', 'other_income', 'om', 'tax', 'cash_flow', 'discounted', 'discharged_mwh')
        csv = ','.join(cols) + '\n'
        for r in self.result['evaluation']['years']:
            csv += ','.join(str(r['year']) if k == 'year' else f'{r.get(k, 0):.6f}' for k in cols) + '\n'
        return inp, {'results.json': self.result, 'cash_flows.csv': csv}

    def _save(self):
        if not self.result:
            return
        inp, files = self._payload()
        folder = output('finance') / f'{self._name()}_{datetime.now():%Y%m%d_%H%M%S}'
        folder.mkdir()
        (folder / 'results.json').write_text(json.dumps({**self.result, 'inputs': inp}, indent=2, default=float),
                                             encoding='utf-8')
        (folder / 'cash_flows.csv').write_text(files['cash_flows.csv'], encoding='utf-8', newline='\n')
        self.status(f'Saved {folder}')

    def _publish(self):
        if not self.result:
            return
        inp, files = self._payload()
        try:
            target = publish('finance', f'{self._name()}_{datetime.now():%Y%m%d_%H%M}', files, inp,
                             note='Finance evaluation of a simulated trading period')
        except (FileExistsError, PermissionError, ValueError) as e:
            self.status(str(e))
            return
        self.status(f'Added to the repository: {target} (commit and push it when ready)')

