"""Experiments page: run every thesis experiment, watch its log and compare with the recorded result."""
import json
import math
from datetime import datetime

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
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

DEV = 'data/polish/prices/days'

# Runs all four verifiers even when one exits early, and fails if any of them fails.
VERIFY_ALL = '''
import runpy, sys
failed = []
for name in ["verify_defense_evidence", "verify_follow_up", "verify_later_period", "verify_saved_ledger"]:
    print("==", name, flush=True)
    sys.argv = [name]
    try:
        runpy.run_path(f"scripts/{name}.py", run_name="__main__")
    except SystemExit as e:
        if e.code:
            failed.append(name)
print("FAILED: " + ", ".join(failed) if failed else "All four verifiers passed.")
sys.exit(1 if failed else 0)
'''

# id, title, what it answers, approximate time, script and arguments ({out} = new run folder),
# recorded result folder in the repository, kind: 'run' | 'check' | 'test'
EXPERIMENTS = [
    ('pilot', 'Development-period pilot', 'Price spreads, negative prices, the perfect-foresight ceiling',
     '< 1 min', ['scripts/polish_pilot.py', '--days', DEV, '--start', '2025-10-01', '--end', '2026-06-30', '--out', '{out}'],
     'results/polish_pilot', 'run'),
    ('forecast', 'Walk-forward forecast comparison', 'Naive, LEAR and boosting: error and profit of their schedules',
     '5–15 min', ['scripts/polish_forecast_eval.py', '--days', DEV, '--out', '{out}'], 'results/polish_forecast', 'run'),
    ('forecast_exog', 'Forecasts with load and generation inputs', 'Does the load forecast add profit?',
     '10–20 min', ['scripts/polish_forecast_eval.py', '--days', DEV, '--features', 'data/polish/features', '--out', '{out}'],
     'results/polish_forecast_exog', 'run'),
    ('profile', 'Mean-profile forecasts', 'Do 7/14/28-day averages earn as much as LEAR?',
     '1–2 min', ['scripts/polish_profile_eval.py', '--days', DEV, '--out', '{out}'], 'results/polish_profile', 'run'),
    ('controls', 'Simple controllers and error sensitivity', 'Threshold rule; how forecast error turns into lost euros',
     '1–3 min', ['scripts/polish_controls_eval.py', '--days', DEV, '--out', '{out}'], 'results/polish_controls', 'run'),
    ('risk', 'Downside risk of the controllers', 'CVaR 5%, losing days and worst days from the recorded daily profits',
     '< 1 min', ['scripts/polish_risk_eval.py', '--out', '{out}'], 'results/polish_risk', 'run'),
    ('profit_forecast', 'Past-profit forecast selection (Cem)', 'Choosing the forecaster by recent profit',
     '< 1 min', ['scripts/polish_profit_forecast_eval.py', '--out', '{out}'], 'results/polish_profit_forecast', 'run'),
    ('forecast_selection', 'Selection by profit vs. by error (Cem)', 'Which selection rule earns more?',
     '< 1 min', ['scripts/compare_forecast_selection.py', '--out', '{out}'], 'results/forecast_selection_comparison', 'run'),
    ('ppo', 'PPO against MILP (300 updates)', 'Five PPO seeds on the LEAR forecast, June validation',
     '10–30 min', ['scripts/polish_rl_eval.py', '--days', DEV, '--out', '{out}'], 'results/polish_rl', 'run'),
    ('ppo_ablation', 'PPO budget and no-forecast arms', '1,000 and 2,000 updates; PPO without the forecast',
     '30–90 min', ['scripts/polish_rl_ablation.py', '--days', DEV, '--out', '{out}'], 'results/polish_rl_ablation', 'run'),
    ('rehearsal', 'Test pipeline rehearsal (June)', 'The one-shot test run on June; must reproduce the June numbers',
     '< 1 min', ['scripts/polish_test_run.py', 'rehearse', '--days', DEV, '--out', '{out}'],
     'results/polish_test_rehearsal', 'run'),
    ('test_lock', 'TEST: lock hashes', 'Locks protocol, code, checkpoints and test data before the test',
     '< 1 min', ['scripts/polish_test_run.py', 'lock', '--days', DEV], None, 'test'),
    ('test_run', 'TEST: run once', 'The confirmatory July–August test, exactly once',
     '< 1 min', ['scripts/polish_test_run.py', 'run', '--days', DEV], None, 'test'),
    ('verify_data', 'Check ENTSO-E files against their hashes', 'Are the local prices the ones the results used?',
     '< 1 min', ['scripts/verify_polish_data.py'], None, 'check'),
    ('verify_evidence', 'Verify the thesis evidence chain', 'Manifest, locks and recorded results (4 verifiers)',
     '1–3 min', ['-c', VERIFY_ALL], None, 'check'),
    ('tests', 'Automated tests', 'The full pytest suite', '1–2 min', ['-m', 'pytest', '-q'], None, 'check'),
]


def numbers(obj, prefix=''):
    """Flatten every number in a JSON result into {path: value}."""
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(numbers(v, f'{prefix}.{k}' if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(numbers(v, f'{prefix}[{i}]'))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out[prefix] = float(obj)
    return out


def compare(new_dir, recorded_dir):
    """How many numbers in results.json differ from the recorded result (ignoring hashes and times)."""
    new, old = new_dir / 'results.json', core.REPO / recorded_dir / 'results.json'
    if not new.exists() or not old.exists():
        return None
    a, b = numbers(json.loads(new.read_text(encoding='utf-8'))), numbers(json.loads(old.read_text(encoding='utf-8')))
    common = [k for k in a if k in b]
    differ = [k for k in common if not math.isclose(a[k], b[k], rel_tol=1e-9, abs_tol=1e-9)]
    return len(common), differ


class ExperimentsPage(QWidget):
    def __init__(self, status):
        super().__init__()
        self.status, self.proc, self.current = status, None, None
        lay = QVBoxLayout(self)
        head = QLabel('Experiments')
        head.setObjectName('title')
        sub = QLabel('Every experiment of the thesis, run into a new folder under outputs/runs of GridMind Lab and '
                     'compared number by number with the result recorded in the repository. The July–August test '
                     'stays locked until the protocol is frozen.')
        sub.setObjectName('subtitle')
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)
        self.table = QTableWidget(len(EXPERIMENTS), 4)
        self.table.setHorizontalHeaderLabels(['Experiment', 'What it answers', 'Time', 'Recorded result'])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._selected)
        frozen = core.protocol_frozen()
        for i, (_eid, title, what, time, _args, recorded, kind) in enumerate(EXPERIMENTS):
            locked = kind == 'test' and not frozen
            cells = [title + ('   (locked: protocol not frozen)' if locked else ''), what, time, recorded or '—']
            for j, v in enumerate(cells):
                item = QTableWidgetItem(v)
                if locked:
                    item.setForeground(Qt.GlobalColor.gray)
                self.table.setItem(i, j, item)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.table)
        bottom = QWidget()
        bv = QVBoxLayout(bottom)
        row = QHBoxLayout()
        self.run_btn = QPushButton('Run selected')
        self.run_btn.setObjectName('primary')
        self.run_btn.clicked.connect(self.run)
        self.stop_btn = QPushButton('Stop')
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(lambda: self.proc and self.proc.kill())
        self.open_btn = QPushButton('Open runs folder')
        self.open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(core.output_root() / 'runs'))))
        self.result = QLabel('')
        self.result.setWordWrap(True)
        for w in (self.run_btn, self.stop_btn, self.open_btn):
            row.addWidget(w)
        row.addWidget(self.result, 1)
        bv.addLayout(row)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setPlaceholderText('Select an experiment above and press Run selected. Its output appears here.')
        bv.addWidget(self.log)
        split.addWidget(bottom)
        split.setSizes([330, 300])
        lay.addWidget(split, 1)
        self.table.selectRow(0)

    def _selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        kind = EXPERIMENTS[row][6]
        locked = kind == 'test' and not core.protocol_frozen()
        self.run_btn.setEnabled(not locked and self.proc is None)
        self.run_btn.setToolTip('Freeze configs/polish_test_protocol.json first' if locked else '')

    def run(self):
        row = self.table.currentRow()
        eid, title, _what, _time, args, recorded, kind = EXPERIMENTS[row]
        if kind == 'test' and not core.protocol_frozen():
            return
        out = core.output_root() / 'runs' / f'{eid}_{datetime.now():%Y%m%d_%H%M%S}'
        argv = [a.replace('{out}', str(out)) for a in args]
        self.current = (eid, title, out, recorded)
        self.log.clear()
        self.log.appendPlainText(f'$ python {" ".join(argv)}\n')
        self.result.setText(f'Running: {title}…')
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status(f'Running experiment: {title}')
        self.proc = core.python_process(argv, self._out, self._finished, token=core.get_token())

    def _out(self, text):
        self.log.insertPlainText(text)
        self.log.ensureCursorVisible()

    def _finished(self, code):
        _eid, title, out, recorded = self.current
        self.proc = None
        self.stop_btn.setEnabled(False)
        self._selected()
        if code != 0:
            self.result.setText(f'{title}: stopped with exit code {code}. See the log.')
            self.status(f'{title} failed')
            return
        msg = f'{title}: finished.'
        if recorded:
            cmp = compare(out, recorded)
            if cmp is None:
                msg += ' No results.json to compare.'
            elif not cmp[1]:
                msg += f' All {cmp[0]} numbers match the recorded result in {recorded}.'
            else:
                msg += f' {len(cmp[1])} of {cmp[0]} numbers differ from {recorded}, e.g. {cmp[1][:3]}.'
            msg += f' Output: {out}'
        self.result.setText(msg)
        self.status(msg[:140])
