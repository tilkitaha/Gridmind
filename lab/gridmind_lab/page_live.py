"""Live test page: the agents' day-ahead paper trading, committed before the gate and scored after."""
import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import core
from .config import HOME, output
from .engine import live, schedule
from .engine.agents import FORECASTS, roster
from .engine.protocol import live_start
from .style import AGENT_COLORS, INK
from .widgets import Canvas, swatch

# first delivery day each forecast can serve, counted from the first live day
OFFSET = {'yesterday': 1, 'profile': 7, 'lear': 7, None: 1}


class LivePage(QWidget):
    def __init__(self, status):
        super().__init__()
        self.status, self.proc = status, None
        lay = QVBoxLayout(self)
        head = QLabel('Live test', objectName='title')
        sub = QLabel('Paper trading on the Polish day-ahead market. Every morning each agent fixes its schedule for '
                     'tomorrow before the 12:00 gate; after the prices are published the schedule is scored. The '
                     'ledger in results/live_paper_trading is hash-chained, so no entry can be changed later. No '
                     'order is sent to any market.', objectName='subtitle')
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)
        cards = QHBoxLayout()
        cards.addWidget(self._gate_box(), 1)
        cards.addWidget(self._ledger_box(), 1)
        cards.addWidget(self._schedule_box(), 1)
        lay.addLayout(cards)
        split = QSplitter(Qt.Orientation.Vertical)
        top = QSplitter()
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(['Agent', 'Starts on', 'Scored days', 'EUR/day', '% of ceiling', 'Total EUR'])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        top.addWidget(self.table)
        self.canvas = Canvas(7)
        top.addWidget(self.canvas)
        top.setSizes([820, 560])
        split.addWidget(top)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setPlaceholderText('Commit, score and schedule messages appear here, with the last lines of '
                                    'outputs/logs/live.log.')
        split.addWidget(self.log)
        split.setSizes([420, 160])
        lay.addWidget(split, 1)
        self.clock = QTimer(self, timeout=self._tick)
        self.clock.start(1000)
        self.refresh()

    # ------------------------------------------------------------ cards
    def _gate_box(self):
        box = QGroupBox('Next decision')
        v = QVBoxLayout(box)
        self.gate_text = QLabel()
        self.gate_text.setWordWrap(True)
        self.countdown = QLabel(objectName='countdown')
        v.addWidget(self.gate_text)
        v.addWidget(self.countdown)
        row = QHBoxLayout()
        self.commit_btn = QPushButton('Commit now', objectName='primary')
        self.commit_btn.setToolTip('Download missing prices and fix every agent\'s schedule for the next open day')
        self.commit_btn.clicked.connect(lambda: self._run('commit'))
        self.score_btn = QPushButton('Score published days')
        self.score_btn.clicked.connect(lambda: self._run('score'))
        row.addWidget(self.commit_btn)
        row.addWidget(self.score_btn)
        v.addLayout(row)
        return box

    def _ledger_box(self):
        box = QGroupBox('Ledger')
        v = QVBoxLayout(box)
        self.ledger_text = QLabel()
        self.ledger_text.setWordWrap(True)
        v.addWidget(self.ledger_text)
        row = QHBoxLayout()
        check = QPushButton('Check the chain')
        check.clicked.connect(self._verify)
        folder = QPushButton('Open folder')
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(live.LEDGER.parent))))
        row.addWidget(check)
        row.addWidget(folder)
        v.addLayout(row)
        return box

    def _schedule_box(self):
        box = QGroupBox('Daily schedule (Windows Task Scheduler)')
        g = QGridLayout(box)
        self.sched_text = QLabel()
        self.sched_text.setWordWrap(True)
        g.addWidget(self.sched_text, 0, 0, 1, 2)
        self.install_btn = QPushButton('Install')
        self.install_btn.setToolTip('commit at 10:00 and score at 14:30 Warsaw time every day, and both at every sign-in')
        self.install_btn.clicked.connect(self._install)
        self.remove_btn = QPushButton('Remove')
        self.remove_btn.clicked.connect(self._remove)
        g.addWidget(self.install_btn, 1, 0)
        g.addWidget(self.remove_btn, 1, 1)
        return box

    # ------------------------------------------------------------ state
    def refresh(self):
        self._tick()
        chain = live.read()
        ok, problems = live.verify()
        days = sorted({e['day'] for e in chain if e['kind'] == 'commit'})
        scored = sorted({e['day'] for e in chain if e['kind'] == 'bound'})
        self.ledger_text.setText(f'{len(chain)} entries · {len(days)} day(s) committed, {len(scored)} scored · '
                                 + ('chain intact' if ok else f'CHAIN BROKEN: {problems[0]}')
                                 + (f'\nLast scored day: {scored[-1]}' if scored else '\nNo day scored yet.'))
        self._refresh_schedule()
        self._fill_table(chain)
        self._plot(chain)
        self._tail()

    def _tick(self):
        now = live.now_utc()
        day = live.next_delivery_day(now)
        start = live_start() + pd.Timedelta(days=1)
        if day < start:
            first_gate = live.gate(start).tz_convert(live.ZONE)
            self.gate_text.setText(f'The live test starts with delivery day {start.date()}: the first schedules are '
                                   f'fixed on {first_gate:%Y-%m-%d} before 12:00 Warsaw time.')
            left = live.gate(start) - now
        else:
            g = live.gate(day).tz_convert(live.ZONE)
            done = any(e['day'] == str(day.date()) and e['kind'] in ('commit', 'skip') for e in live.read())
            self.gate_text.setText(f'Delivery day {day.date()} · gate {g:%Y-%m-%d %H:%M} Warsaw · '
                                   + ('committed' if done else 'not committed yet'))
            left = live.gate(day) - now
        secs = int(left.total_seconds())
        self.countdown.setText(f'{secs // 86400} d {secs % 86400 // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d} '
                               'until the gate')

    def _refresh_schedule(self):
        """Task Scheduler is asked on a worker thread: PowerShell takes about a second."""
        self.sched_text.setText('Checking Task Scheduler…')
        core.run_task(schedule.status, done=self._show_schedule,
                      failed=lambda msg: self.sched_text.setText(f'Task Scheduler not available: {msg.splitlines()[0]}'))

    def _show_schedule(self, st):
        if st:
            self.sched_text.setText('\n'.join(f'{k}: {v}' for k, v in sorted(st.items())))
        else:
            self.sched_text.setText(f'Not installed. Once installed: commit at {schedule.local_time("10:00")} and '
                                    f'score at {schedule.local_time("14:30")} local time every day, and both at sign-in.')
        self.install_btn.setEnabled(not st)
        self.remove_btn.setEnabled(bool(st))

    def _fill_table(self, chain):
        standings = live.standings()
        start = live_start()
        agents = [('ceiling', 'Perfect foresight (ceiling, a bound)', None)]
        agents += [(a.key, a.label, a.forecast) for a in roster({f'ppo_{s}': None for s in (11, 22, 33, 44, 55)})]
        bound = {e['day']: e['eur'] for e in chain if e['kind'] == 'bound'}
        self.table.setRowCount(len(agents))
        for i, (key, label, fc) in enumerate(agents):
            first = start + pd.Timedelta(days=OFFSET[fc])
            r = standings.get(key)
            if key == 'ceiling' and bound:
                r = {'days': len(bound), 'eur_per_day': np.mean(list(bound.values())), 'share_of_bound_pct': 100.0,
                     'eur': sum(bound.values())}
            cells = [label, str(first.date()), str(r['days']) if r else '0',
                     f"{r['eur_per_day']:.2f}" if r else '—', f"{r['share_of_bound_pct']:.1f}" if r else '—',
                     f"{r['eur']:.2f}" if r else '—']
            for j, c in enumerate(cells):
                item = QTableWidgetItem(c)
                if j:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if j == 0:
                    item.setIcon(swatch(AGENT_COLORS.get(key, INK)))
                    if fc:
                        item.setToolTip(f'Forecast: {FORECASTS[fc][0]} ({FORECASTS[fc][1]})')
                self.table.setItem(i, j, item)

    def _plot(self, chain):
        fig = self.canvas.reset()
        ax = fig.add_subplot()
        scores = pd.DataFrame([e for e in chain if e['kind'] in ('score', 'bound')])
        if scores.empty:
            ax.text(0.5, 0.5, 'Cumulative EUR per agent appears here after the first scored day',
                    ha='center', va='center', transform=ax.transAxes, color='#56626B')
            ax.set_axis_off()
        else:
            scores['day'] = pd.to_datetime(scores['day'])
            for key, g in scores.groupby('agent'):
                g = g.sort_values('day')
                ax.plot(g['day'], g['eur'].cumsum(), color=AGENT_COLORS.get(key, INK), lw=1.4,
                        ls='--' if key == 'ceiling' else '-', label=key)
            ax.set_ylabel('Cumulative EUR')
            ax.legend(frameon=False, fontsize=7, ncol=2, loc='upper left')
            fig.autofmt_xdate()
        self.canvas.draw_idle()

    def _tail(self):
        path = output('logs') / 'live.log'
        if path.exists():
            lines = path.read_text(encoding='utf-8', errors='replace').splitlines()[-12:]
            self.log.setPlainText('\n'.join(lines))
            self.log.moveCursor(self.log.textCursor().MoveOperation.End)

    # ------------------------------------------------------------ actions
    def _run(self, step):
        if self.proc is not None:
            return
        for b in (self.commit_btn, self.score_btn):
            b.setEnabled(False)
        self.status(f'Live test: {step}…')
        self.proc = core.python_process([HOME / 'live_task.py', step], lambda t: None, lambda code: self._ran(step, code))

    def _ran(self, step, code):
        self.proc = None
        for b in (self.commit_btn, self.score_btn):
            b.setEnabled(True)
        self.refresh()
        self.status(f'Live test: {step} finished' + ('' if code == 0 else f' (exit code {code}, see the log)'))

    def _verify(self):
        ok, problems = live.verify()
        self.log.appendPlainText('Ledger chain intact.' if ok else 'Ledger problems:\n' + '\n'.join(problems))

    def _install(self):
        try:
            schedule.install()
            self.log.appendPlainText('Daily schedule installed in Task Scheduler (folder "GridMind Lab").')
        except Exception as e:  # noqa: BLE001
            self.log.appendPlainText(f'Could not install the schedule: {e}')
        self._refresh_schedule()

    def _remove(self):
        try:
            schedule.remove()
            self.log.appendPlainText('Daily schedule removed.')
        except Exception as e:  # noqa: BLE001
            self.log.appendPlainText(f'Could not remove the schedule: {e}')
        self._refresh_schedule()
