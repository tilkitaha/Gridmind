"""Simulation lab: any battery, any day or period, every agent; day playback in real time."""
import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSplitter,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import charts, datasource
from .core import run_task
from .engine.agents import FORECASTS, roster
from .engine.protocol import load_policies
from .engine.simulation import simulate_day, summarize_period
from .style import AGENT_COLORS, BLUE, INK
from .widgets import BatteryForm, Canvas, swatch

AGENTS = [('ceiling', 'Perfect foresight (ceiling)'), ('milp_lear', 'MILP · LEAR'), ('milp_profile', 'MILP · 7-day average'),
          ('milp_yesterday', "MILP · yesterday's prices"),
          ('ppo_11', 'PPO seed 11'), ('ppo_22', 'PPO seed 22'), ('ppo_33', 'PPO seed 33'), ('ppo_44', 'PPO seed 44'),
          ('ppo_55', 'PPO seed 55'), ('rule', 'Threshold rule'), ('idle', 'Do nothing')]
T = 96


def times():
    return [f'{q // 4:02d}:{(q % 4) * 15:02d}' for q in range(T)]


class LabPage(QWidget):
    to_charts = Signal(object, str)         # (record or list of records, kind)
    period_ready = Signal(object)           # {summary, battery, first, last, days} after a period run
    run_failed = Signal()

    def __init__(self, status):
        super().__init__()
        self.status, self.records, self.record, self.step = status, [], None, 0
        self._policies = None
        self.timer = QTimer(self, timeout=self._tick)
        self.clock = QTimer(self, timeout=self._follow_clock)
        split = QSplitter()
        split.addWidget(self._left())
        split.addWidget(self._right())
        split.setStretchFactor(1, 1)
        lay = QVBoxLayout(self)
        head = QLabel('Simulation lab')
        head.setObjectName('title')
        sub = QLabel('Enter any battery, pick a day or a period, and run every agent on the same prices. '
                     'Schedules are fixed on the forecast and scored at realized prices.')
        sub.setObjectName('subtitle')
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)
        lay.addWidget(split, 1)
        self.refresh_days()

    # ------------------------------------------------------------ layout
    def _left(self):
        box = QWidget()
        v = QVBoxLayout(box)
        self.battery = BatteryForm()
        v.addWidget(self.battery)
        when = QGroupBox('Days')
        g = QGridLayout(when)
        self.single, self.period = QRadioButton('One day'), QRadioButton('Period')
        self.single.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.single)
        grp.addButton(self.period)
        self.day, self.start, self.end = QComboBox(), QComboBox(), QComboBox()
        g.addWidget(self.single, 0, 0)
        g.addWidget(self.day, 0, 1)
        g.addWidget(self.period, 1, 0)
        g.addWidget(self.start, 1, 1)
        g.addWidget(QLabel('to'), 2, 0, alignment=Qt.AlignmentFlag.AlignRight)
        g.addWidget(self.end, 2, 1)
        v.addWidget(when)
        ag = QGroupBox('Agents to show')
        ga = QGridLayout(ag)
        self.checks = {}
        for i, (key, label) in enumerate(AGENTS):
            c = QCheckBox(label)
            c.setChecked(True)
            c.toggled.connect(self._redraw)
            ga.addWidget(c, i // 2, i % 2)
            self.checks[key] = c
        v.addWidget(ag)
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(box)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # the run button and the note stay visible below the scrolling form
        panel = QWidget()
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.addWidget(scroll, 1)
        self.run_btn = QPushButton('Run simulation')
        self.run_btn.setObjectName('primary')
        self.run_btn.setMinimumHeight(36)
        self.run_btn.clicked.connect(self.run)
        pv.addWidget(self.run_btn)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)            # indeterminate while a simulation runs
        self.busy.setTextVisible(False)
        self.busy.hide()
        pv.addWidget(self.busy)
        self.note = QLabel('')
        self.note.setObjectName('note')
        self.note.setWordWrap(True)
        pv.addWidget(self.note)
        panel.setMinimumWidth(460)
        return panel

    def _right(self):
        self.tabs = QTabWidget()
        # day playback
        play = QWidget()
        pv = QVBoxLayout(play)
        bar = QHBoxLayout()
        self.btns = {}
        sp = QStyle.StandardPixmap
        for key, icon, tip in [('start', sp.SP_MediaSkipBackward, 'Back to 00:00'),
                               ('back', sp.SP_MediaSeekBackward, 'Previous quarter-hour'),
                               ('play', sp.SP_MediaPlay, 'Play / pause'),
                               ('next', sp.SP_MediaSeekForward, 'Next quarter-hour'),
                               ('end', sp.SP_MediaSkipForward, 'Whole day')]:
            b = QPushButton()
            b.setIcon(self.style().standardIcon(icon))
            b.setToolTip(tip)
            b.setFixedWidth(46)
            bar.addWidget(b)
            self.btns[key] = b
        self.btns['start'].clicked.connect(lambda: self.set_step(0))
        self.btns['back'].clicked.connect(lambda: self.set_step(self.step - 1))
        self.btns['next'].clicked.connect(lambda: self.set_step(self.step + 1))
        self.btns['end'].clicked.connect(lambda: self.set_step(T))
        self.btns['play'].clicked.connect(self.toggle_play)
        self.speed = QComboBox()
        self.speed.addItems(['1 step/s', '4 steps/s', '16 steps/s'])
        self.speed.setCurrentIndex(1)
        bar.addWidget(self.speed)
        self.follow = QCheckBox('Follow the clock (live day)')
        self.follow.toggled.connect(self._toggle_follow)
        bar.addWidget(self.follow)
        bar.addStretch(1)
        self.clock_label = QLabel('00:00 · step 0 / 96')
        self.clock_label.setStyleSheet('font-family: Consolas; font-size: 13pt; font-weight: 600;')
        bar.addWidget(self.clock_label)
        pv.addLayout(bar)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, T)
        self.slider.valueChanged.connect(self.set_step)
        pv.addWidget(self.slider)
        self.day_canvas = Canvas(9)
        ax = self.day_canvas.figure.add_subplot()
        ax.text(0.5, 0.5, 'Choose a battery and a day, then press Run simulation', ha='center', va='center',
                transform=ax.transAxes, color='#5F6B74', fontsize=11)
        ax.set_axis_off()
        pv.addWidget(self.day_canvas, 3)
        self.live_table = self._table(['Agent', 'Now', 'Stored', 'EUR so far'])
        pv.addWidget(self.live_table, 2)
        self.tabs.addTab(play, 'Day playback')
        self.day_canvas.setFocusPolicy(Qt.FocusPolicy.ClickFocus)      # click the chart, then use the keys
        for key, action in [(Qt.Key.Key_Space, self.toggle_play), (Qt.Key.Key_Right, lambda: self.set_step(self.step + 1)),
                            (Qt.Key.Key_Left, lambda: self.set_step(self.step - 1)), (Qt.Key.Key_Home, lambda: self.set_step(0)),
                            (Qt.Key.Key_End, lambda: self.set_step(T))]:
            sc = QShortcut(QKeySequence(key), play, activated=action)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.btns['play'].setToolTip('Play / pause (Space)')
        self.btns['back'].setToolTip('Previous quarter-hour (Left)')
        self.btns['next'].setToolTip('Next quarter-hour (Right)')
        self.btns['start'].setToolTip('Back to 00:00 (Home)')
        self.btns['end'].setToolTip('Whole day (End)')
        # results
        res = QWidget()
        rv = QVBoxLayout(res)
        self.result_table = self._table(['Agent', 'EUR/day', 'Share of ceiling', 'Losing days', 'Days', 'Note'])
        rv.addWidget(self.result_table)
        self.period_canvas = Canvas(8)
        rv.addWidget(self.period_canvas)
        row = QHBoxLayout()
        send_day = QPushButton('Send this day to Chart studio')
        send_day.clicked.connect(lambda: self.record and self.to_charts.emit(self.record, 'day'))
        send_period = QPushButton('Send this period to Chart studio')
        send_period.clicked.connect(lambda: len(self.records) > 1 and self.to_charts.emit(self.records, 'period'))
        row.addWidget(send_day)
        row.addWidget(send_period)
        row.addStretch(1)
        rv.addLayout(row)
        self.tabs.addTab(res, 'Results')
        return self.tabs

    def _table(self, headers):
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        return t

    # ------------------------------------------------------------ data
    def refresh_days(self):
        self.all_days = datasource.days()
        labels = [f"{d}  ({'development' if k == 'dev' else 'live'})" for k, d in self.all_days]
        for combo in (self.day, self.start, self.end):
            combo.clear()
            combo.addItems(labels)
        if labels:
            # newest live day if there is one, otherwise the last development day
            self.day.setCurrentIndex(len(labels) - 1)
            june = [i for i, (k, d) in enumerate(self.all_days) if k == 'dev' and d.startswith('2026-06')]
            self.start.setCurrentIndex(june[0] if june else 0)
            self.end.setCurrentIndex(june[-1] if june else len(labels) - 1)
        self.run_btn.setEnabled(bool(labels))
        if not labels:
            self.note.setText('No price files on this computer yet. On the Data page, press Download '
                              'development prices (needs a free ENTSO-E token).')
            return
        self.note.setText(f'{len(self.all_days)} days available. Development days: January–June 2026; '
                          'June selected the PPO checkpoints, so June results are validation, not a test.')

    def policies(self):
        if self._policies is None:
            self._policies = load_policies()
        return self._policies

    def run_range(self, first, last):
        """Select the period [first, last] (development or live days) and run it, e.g. for the finance page."""
        keys = [d for _, d in self.all_days]
        inside = [i for i, d in enumerate(keys) if first <= d <= last]
        if not inside:
            self.note.setText(f'No price days between {first} and {last}.')
            return False
        self.period.setChecked(True)
        self.start.setCurrentIndex(inside[0])
        self.end.setCurrentIndex(inside[-1])
        return self.run()

    def run(self):
        try:
            spec = self.battery.battery()
        except ValueError as e:
            self.note.setText(f'Fix the battery first: {e}')
            return False
        if not self.all_days:
            self.note.setText('No price days found. Download prices on the Data page first.')
            return False
        if self.single.isChecked():
            chosen = [self.all_days[self.day.currentIndex()]]
        else:
            a, b = sorted((self.start.currentIndex(), self.end.currentIndex()))
            chosen = self.all_days[a:b + 1]
        slots = self.battery.rule_slots.value()
        self.run_btn.setEnabled(False)
        self.run_btn.setText(f'Running {len(chosen)} day(s)…')
        self.busy.show()
        self.status(f'Running {len(chosen)} day(s)…')

        def work():
            pol = self.policies()
            out = []
            for kind, d in chosen:
                price, fc = datasource.inputs(kind, d)
                out.append(simulate_day(d, price, spec, fc=fc, roster=roster(pol, slots), mode=kind))
            return out

        run_task(work, done=self._done, failed=self._failed)
        return True

    def _idle(self):
        self.run_btn.setEnabled(bool(self.all_days))
        self.run_btn.setText('Run simulation')
        self.busy.hide()

    def _failed(self, msg):
        self._idle()
        self.run_failed.emit()
        self.status('Simulation failed')
        self.note.setText(msg.splitlines()[0])

    def _done(self, records):
        self._idle()
        self.records, self.record = records, records[-1]
        self.status(f'Simulated {len(records)} day(s): {records[0]["day"]} – {records[-1]["day"]}')
        self._fill_results()
        self.set_step(T)
        self.tabs.setCurrentIndex(0 if len(records) == 1 else 1)
        if len(records) > 1:
            self.period_ready.emit({'summary': summarize_period(records), 'battery': records[0]['battery'],
                                    'first': records[0]['day'], 'last': records[-1]['day'], 'days': len(records)})

    # ------------------------------------------------------------ results
    def _fill_results(self):
        summary = summarize_period(self.records)
        rows = [k for k, _ in AGENTS if k in summary]
        t = self.result_table
        t.setRowCount(len(rows))
        for i, key in enumerate(rows):
            s = summary[key]
            vals = [s['label']] + ([f"{s['eur_per_day']:.2f}", f"{s['share_of_bound_pct']:.1f}%", str(s['losing_days']),
                                    str(s['days']), ''] if s['available'] else
                                   ['—', '—', '—', '0', self.records[0]['agents'][key].get('reason', '')])
            for j, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if j:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                else:
                    item.setIcon(swatch(AGENT_COLORS[key]))
                t.setItem(i, j, item)
        fig = self.period_canvas.reset()
        if len(self.records) > 1:
            charts.lab_period(fig, self.records, [k for k in self.checks if self.checks[k].isChecked()])
        else:
            ax = fig.add_subplot()
            ax.text(0.5, 0.5, 'Run a period to see cumulative profit over several days',
                    ha='center', va='center', transform=ax.transAxes, color='#5F6B74')
            ax.set_axis_off()
        self.period_canvas.draw_idle()

    # ------------------------------------------------------------ playback
    def toggle_play(self):
        if self.timer.isActive():
            self.timer.stop()
        else:
            if self.step >= T:
                self.set_step(0)
            self.timer.start(int(1000 / [1, 4, 16][self.speed.currentIndex()]))
        self._play_icon()

    def _play_icon(self):
        sp = QStyle.StandardPixmap
        self.btns['play'].setIcon(self.style().standardIcon(sp.SP_MediaPause if self.timer.isActive() else sp.SP_MediaPlay))

    def _tick(self):
        if self.step >= T:
            self.timer.stop()
            self._play_icon()
            return
        self.set_step(self.step + 1)

    def _toggle_follow(self, on):
        if on:
            self.timer.stop()
            self._follow_clock()
            self.clock.start(20000)
        else:
            self.clock.stop()

    def _follow_clock(self):
        now = pd.Timestamp.now(tz='Europe/Warsaw')
        if not self.record or self.record['day'] != str(now.date()):
            self.note.setText(f'Follow the clock needs today\'s live day ({now.date()}); run it from the Data page '
                              'after the prices are published.')
            self.follow.setChecked(False)
            return
        self.set_step(min(T, (now.hour * 60 + now.minute) // 15 + 1))

    def set_step(self, s):
        self.step = max(0, min(T, int(s)))
        if self.slider.value() != self.step:
            self.slider.blockSignals(True)
            self.slider.setValue(self.step)
            self.slider.blockSignals(False)
        self._redraw()

    def _visible(self):
        return [k for k, _ in AGENTS if k in self.record['agents'] and self.checks[k].isChecked()
                and self.record['agents'][k]['available']]

    def _redraw(self):
        rec = self.record
        if not rec:
            return
        step, tt = self.step, times()
        self.clock_label.setText(f"{rec['day']}  {tt[step] if step < T else '24:00'} · step {step} / 96")
        fig = self.day_canvas.reset()
        ax1, ax2 = fig.subplots(2, 1, sharex=True, height_ratios=[1, 1.15])
        x = np.arange(T) / 4
        ax1.plot(x, rec['price'], color=INK, lw=1.3, label='realized price')
        name = next((k for k in ('lear', 'profile', 'yesterday') if k in rec['forecast']), None)
        if name:
            ax1.plot(x, rec['forecast'][name], color=BLUE, lw=1, ls='--', label=f'forecast ({FORECASTS[name][0]})')
        ax1.set_ylabel('EUR/MWh')
        ax1.legend(frameon=False, ncol=2, loc='upper left', fontsize=8)
        b = rec['battery']
        e0 = b['energy_mwh'] * b['target_fraction']
        for key in self._visible():
            soc = [e0] + rec['agents'][key]['soc']
            xs = np.arange(T + 1) / 4
            ax2.plot(xs, soc, color=AGENT_COLORS[key], lw=0.8, alpha=0.25)
            ax2.plot(xs[:step + 1], soc[:step + 1], color=AGENT_COLORS[key], lw=1.6, label=rec['agents'][key]['label'])
        for ax in (ax1, ax2):
            ax.axvline(step / 4, color=INK, lw=1.2)
            ax.axvspan(step / 4, 24, color='#D5DCD8', alpha=0.35, lw=0)
        ax2.axhline(b['energy_mwh'] * b['min_fraction'], color='#8FA3B0', ls=':', lw=0.8)
        ax2.axhline(b['energy_mwh'] * b['max_fraction'], color='#8FA3B0', ls=':', lw=0.8)
        ax2.set_ylabel('Stored energy, MWh')
        ax2.set_xlabel('Hour of the delivery day')
        ax2.set_xticks(range(0, 25, 3))
        ax2.set_xlim(0, 24)
        ax2.legend(frameon=False, fontsize=7, loc='upper left', bbox_to_anchor=(1.01, 1.0))
        self.day_canvas.draw_idle()
        rows = []
        for key, _ in AGENTS:
            a = rec['agents'].get(key)
            if not a or not self.checks[key].isChecked():
                continue
            if not a['available']:
                rows.append((key, a['label'], a.get('reason', ''), '', float('-inf')))
                continue
            eur = float(np.sum(a['step_eur'][:step]))
            p = a['power'][step - 1] if step else 0.0
            now = '— idle' if abs(p) < 1e-6 else (f'▲ {p:.3g} MW' if p > 0 else f'▼ {-p:.3g} MW')
            soc = a['soc'][step - 1] if step else e0
            rows.append((key, a['label'], now, f'{soc:.3g} MWh', eur))
        rows.sort(key=lambda r: -r[4])
        t = self.live_table
        t.setRowCount(len(rows))
        for i, (key, label, now, soc, eur) in enumerate(rows):
            for j, v in enumerate([label, now, soc, '—' if eur == float('-inf') else f'{eur:,.2f}']):
                item = QTableWidgetItem(v)
                if j == 0:
                    item.setIcon(swatch(AGENT_COLORS[key]))
                if j == 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                t.setItem(i, j, item)
