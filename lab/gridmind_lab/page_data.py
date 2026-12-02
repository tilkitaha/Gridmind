"""Data page: the ENTSO-E token, local coverage, hash checks and live downloads."""
import shutil

import numpy as np
import pandas as pd
from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QDateEdit,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import core, datasource
from .engine.live_data import DEV_DAYS, LIVE, coverage, fetch_prices
from .engine.protocol import live_start, reserved_windows
from .style import BLUE, INK
from .widgets import Canvas


class DataPage(QWidget):
    data_changed = Signal()

    def __init__(self, status):
        super().__init__()
        self.status, self.proc = status, None
        lay = QVBoxLayout(self)
        head = QLabel('Data')
        head.setObjectName('title')
        sub = QLabel('ENTSO-E Transparency Platform, Polish zone. Raw prices are not open for re-use, so they stay '
                     'on this computer; only their SHA-256 hashes are in the repository.')
        sub.setObjectName('subtitle')
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)
        grid = QGridLayout()
        grid.addWidget(self._token_box(), 0, 0)
        grid.addWidget(self._fetch_box(), 1, 0)
        grid.addWidget(self._coverage_box(), 0, 1, 2, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        self.canvas = Canvas(6)
        lay.addWidget(self.canvas, 1)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setPlaceholderText('Download and hash-check messages appear here.')
        self.log.setMaximumHeight(140)
        lay.addWidget(self.log)
        self.refresh()

    # ------------------------------------------------------------ token
    def _token_box(self):
        box = QGroupBox('ENTSO-E token')
        v = QVBoxLayout(box)
        self.token_state = QLabel()
        self.token_state.setWordWrap(True)
        v.addWidget(self.token_state)
        self.token_edit = QLineEdit(placeholderText='Paste the security token here')
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        v.addWidget(self.token_edit)
        row = QHBoxLayout()
        save = QPushButton('Save in Windows Credential Manager')
        save.clicked.connect(self._save_token)
        remove = QPushButton('Remove')
        remove.clicked.connect(self._remove_token)
        row.addWidget(save)
        row.addWidget(remove)
        v.addLayout(row)
        note = QLabel('Stored encrypted by Windows, never in a file or the repository. Downloads pass it to '
                      'ENTSO-E only.')
        note.setObjectName('note')
        note.setWordWrap(True)
        v.addWidget(note)
        return box

    def _save_token(self):
        value = self.token_edit.text().strip()
        if len(value) < 20:
            self.token_state.setText('That does not look like an ENTSO-E token (too short).')
            return
        core.set_token(value)
        self.token_edit.clear()
        self.refresh()

    def _remove_token(self):
        core.delete_token()
        self.refresh()

    # ------------------------------------------------------------ fetch
    def _fetch_box(self):
        box = QGroupBox('Live download (day-ahead prices)')
        g = QGridLayout(box)
        start = live_start()
        windows = ', '.join(f'{a.date()} – {b.date()}' for a, b in reserved_windows())
        info = QLabel(f'Reserved by the test protocol, never downloaded here: {windows}. '
                      f'Live days start on {start.date()}. Tomorrow\'s prices are usually published '
                      'around 13:00 Warsaw time.')
        info.setObjectName('note')
        info.setWordWrap(True)
        g.addWidget(info, 0, 0, 1, 3)
        self.first, self.last = QDateEdit(calendarPopup=True), QDateEdit(calendarPopup=True)
        tomorrow = QDate.currentDate().addDays(1)
        floor = QDate(start.year, start.month, start.day)
        for w in (self.first, self.last):
            w.setDisplayFormat('yyyy-MM-dd')
            w.setMinimumDate(floor)
            w.setDate(max(tomorrow, floor))
        g.addWidget(QLabel('From'), 1, 0)
        g.addWidget(self.first, 1, 1)
        g.addWidget(QLabel('To'), 2, 0)
        g.addWidget(self.last, 2, 1)
        self.fetch_btn = QPushButton('Download')
        self.fetch_btn.setObjectName('primary')
        self.fetch_btn.clicked.connect(self._fetch)
        g.addWidget(self.fetch_btn, 1, 2, 2, 1)
        self.verify_btn = QPushButton('Check all files against their hashes')
        self.verify_btn.clicked.connect(self._verify)
        g.addWidget(self.verify_btn, 3, 0, 1, 3)
        return box

    def _fetch(self):
        token = core.get_token()
        if not token:
            self._say('Save the ENTSO-E token first.')
            return
        first, last = self.first.date().toString('yyyy-MM-dd'), self.last.date().toString('yyyy-MM-dd')
        if last < first:
            first, last = last, first
        self.fetch_btn.setEnabled(False)
        self.status(f'Downloading {first} – {last}…')
        core.run_task(lambda: fetch_prices(first, last, token, LIVE),
                      done=self._fetched, failed=self._fetch_failed)

    def _fetched(self, record):
        self.fetch_btn.setEnabled(True)
        ok = [d for d, h in record['days'].items() if not str(h).startswith('excluded')]
        bad = {d: h for d, h in record['days'].items() if str(h).startswith('excluded')}
        msg = f"Downloaded {len(ok)} complete day(s): {', '.join(ok) or 'none'}."
        if bad:
            msg += f' Excluded: {bad}.'
        if record.get('error'):
            msg += f" ENTSO-E answered: {record['error']} (prices may not be published yet)."
        self._say(msg)
        self.status(msg[:120])
        self.refresh()
        self.data_changed.emit()

    def _fetch_failed(self, msg):
        self.fetch_btn.setEnabled(True)
        self._say(msg.splitlines()[0])
        self.status('Download refused or failed')

    def _verify(self):
        self.verify_btn.setEnabled(False)
        self._say('Checking hashes…')
        self.proc = core.python_process(['scripts/verify_polish_data.py'], self._say,
                                        lambda code: (self.verify_btn.setEnabled(True),
                                                      self._say('Hash check passed.' if code == 0 else
                                                                'Hash check found differences or missing files.')))

    # ------------------------------------------------------------ coverage
    def _coverage_box(self):
        box = QGroupBox('What is on this computer')
        v = QVBoxLayout(box)
        self.cov = QTableWidget(0, 3)
        self.cov.setHorizontalHeaderLabels(['Month', 'Development prices', 'Live prices'])
        self.cov.verticalHeader().setVisible(False)
        self.cov.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.cov.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        v.addWidget(self.cov)
        row = QHBoxLayout()
        self.dev_state = QLabel()
        self.dev_state.setObjectName('note')
        self.dev_state.setWordWrap(True)
        self.dev_btn = QPushButton('Download development prices')
        self.dev_btn.setToolTip('October 2025 – June 2026, the days every recorded result was computed from')
        self.dev_btn.clicked.connect(self._dev_download)
        row.addWidget(self.dev_state, 1)
        row.addWidget(self.dev_btn)
        v.addLayout(row)
        return box

    def _dev_download(self):
        """The thesis prices are not in the repository; a new computer downloads them once."""
        token = core.get_token()
        if not token:
            self._say('Save the ENTSO-E token first.')
            return
        days = sorted(datasource.thesis_days())
        shutil.rmtree(datasource.REDOWNLOAD, ignore_errors=True)   # the app's own scratch folder
        self.dev_btn.setEnabled(False)
        self._say(f'Downloading development prices {days[0]} – {days[-1]}…')
        self.status('Downloading development prices…')
        self.proc = core.python_process(
            ['scripts/fetch_entsoe_prices.py', '--start', days[0], '--end', days[-1],
             '--out', datasource.REDOWNLOAD], self._say, self._dev_done, token=token)

    def _dev_done(self, code):
        self.dev_btn.setEnabled(True)
        if code != 0:
            self._say('Download stopped. Nothing was moved into place.')
            return
        same, differ, missing, kept = datasource.adopt_redownload()
        msg = f'{len(same)} day(s) identical to the files the results were computed from.'
        if differ:
            msg += f' {len(differ)} differ (ENTSO-E republished them): {", ".join(differ[:5])}.'
        if missing:
            msg += f' {len(missing)} not returned by ENTSO-E: {", ".join(missing[:5])}.'
        if kept:
            msg += f' {len(kept)} were already here and left unchanged.'
        self._say(msg)
        self.status(msg[:120])
        self.refresh()
        self.data_changed.emit()

    def refresh(self):
        src = core.token_source()
        self.token_state.setObjectName('ok' if src else 'warn')
        self.token_state.setText(f'Token found: {src}.' if src else 'No token saved. Paste it below to enable downloads.')
        self.token_state.style().unpolish(self.token_state)
        self.token_state.style().polish(self.token_state)
        dev, live = coverage(DEV_DAYS), coverage(LIVE / 'days')
        wanted = datasource.thesis_days()
        have = sum((DEV_DAYS / f'{d}.csv').exists() for d in wanted)
        self.dev_state.setText(f'Development prices: {have} of {len(wanted)} days on this computer.')
        self.dev_btn.setVisible(have < len(wanted))
        months = sorted(set(dev) | set(live))
        self.cov.setRowCount(len(months))
        for i, m in enumerate(months):
            for j, v in enumerate([m, str(dev.get(m, '')), str(live.get(m, ''))]):
                item = QTableWidgetItem(v)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.cov.setItem(i, j, item)
        self._plot_latest()

    def _plot_latest(self):
        fig = self.canvas.reset()
        ax = fig.add_subplot()
        folder = LIVE / 'days'
        files = sorted(folder.glob('????-??-??.csv')) if folder.exists() else []
        label = 'latest live day'
        if not files:
            files, label = sorted(DEV_DAYS.glob('????-??-??.csv')), 'latest development day'
        if not files:
            ax.text(0.5, 0.5, 'No price files yet', ha='center', va='center', transform=ax.transAxes)
            ax.set_axis_off()
        else:
            d = pd.read_csv(files[-1])
            ts = pd.to_datetime(d.timestamp_utc, utc=True).dt.tz_convert('Europe/Warsaw')
            ax.step(ts.dt.hour + ts.dt.minute / 60, d.value_eur_mwh, where='post', color=INK, lw=1.2)
            ax.axhline(np.mean(d.value_eur_mwh), color=BLUE, ls='--', lw=0.8)
            ax.set_title(f'{label}: {files[-1].stem} ({len(d)} quarter-hours)', loc='left', fontsize=10)
            ax.set_xlabel('Hour (Warsaw)')
            ax.set_ylabel('EUR/MWh')
            ax.set_xlim(0, 24)
        self.canvas.draw_idle()

    def _say(self, text):
        self.log.appendPlainText(text.rstrip())
