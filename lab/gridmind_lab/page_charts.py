"""Chart studio: thesis figures with caption, source line and LaTeX, exported as PNG and PDF."""
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from . import charts, core
from .widgets import Canvas


class ChartsPage(QWidget):
    def __init__(self, status):
        super().__init__()
        self.status, self.lab = status, {}
        lay = QVBoxLayout(self)
        head = QLabel('Chart studio')
        head.setObjectName('title')
        sub = QLabel('Figures for the thesis in one style: Times, 15 cm text width, 300 dpi PNG and vector PDF. '
                     'The caption and the source line go into LaTeX, as the faculty rules require.')
        sub.setObjectName('subtitle')
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)
        split = QSplitter()
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setMinimumWidth(320)
        self.list.setSpacing(3)
        self.list.currentRowChanged.connect(self._pick)
        split.addWidget(self.list)
        right = QWidget()
        rv = QVBoxLayout(right)
        self.canvas = Canvas(8)
        rv.addWidget(self.canvas, 3)
        meta = QGroupBox('Figure details')
        form = QFormLayout(meta)
        self.name, self.caption, self.source = QLineEdit(), QLineEdit(), QLineEdit()
        form.addRow('File name', self.name)
        form.addRow('Caption (no full stop)', self.caption)
        form.addRow('Source line', self.source)
        rv.addWidget(meta)
        row = QHBoxLayout()
        export = QPushButton('Export PNG + PDF and LaTeX')
        export.setObjectName('primary')
        export.clicked.connect(self.export)
        copy = QPushButton('Copy LaTeX')
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.latex.toPlainText()))
        folder = QPushButton('Open figures folder')
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(core.output_root() / 'figures'))))
        for w in (export, copy, folder):
            row.addWidget(w)
        row.addStretch(1)
        rv.addLayout(row)
        self.latex = QPlainTextEdit(readOnly=True)
        self.latex.setMaximumHeight(130)
        rv.addWidget(self.latex)
        split.addWidget(right)
        split.setSizes([280, 900])
        lay.addWidget(split, 1)
        self._rebuild_list()

    def _items(self):
        items = [(k, v[0]) for k, v in charts.TEMPLATES.items()]
        if 'day' in self.lab:
            items.append(('lab_day', f"Lab: day {self.lab['day']['day']} (price and stored energy)"))
        if 'period' in self.lab:
            p = self.lab['period']
            items.append(('lab_period', f"Lab: period {p[0]['day']} – {p[-1]['day']} (cumulative profit)"))
        items += [(k, f"Finance: {v['title']}") for k, v in self.lab.items() if k.startswith('finance_')]
        return items

    def _rebuild_list(self, select=None):
        self.items = self._items()
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([t for _, t in self.items])
        self.list.blockSignals(False)
        keys = [k for k, _ in self.items]
        self.list.setCurrentRow(keys.index(select) if select in keys else 0)

    def receive(self, data, kind):
        """A day or period from the simulation lab, or a finance figure {title, draw, caption, source, name}."""
        self.lab[kind] = data
        self._rebuild_list(select=kind if kind.startswith('finance_') else f'lab_{kind}')

    def _pick(self, row):
        if row < 0:
            return
        key = self.items[row][0]
        fig = self.canvas.reset()
        b = None
        if key in charts.TEMPLATES:
            _, fn, cap, src = charts.TEMPLATES[key]
            fn(fig)
            self.name.setText(key)
        elif key.startswith('finance_'):
            f = self.lab[key]
            f['draw'](fig)
            cap, src = f['caption'], f['source']
            self.name.setText(f['name'])
        elif key == 'lab_day':
            rec = self.lab['day']
            charts.lab_day(fig, rec)
            b = rec['battery']
            cap = f"Price and stored energy on {rec['day']}, battery {b['power_mw']:g} MW / {b['energy_mwh']:g} MWh"
            src = 'own study based on ENTSO-E Transparency Platform 12.1.D'
            self.name.setText(f"lab_day_{rec['day']}")
        else:
            recs = self.lab['period']
            charts.lab_period(fig, recs)
            b = recs[0]['battery']
            cap = (f"Cumulative profit by agent, {recs[0]['day']} to {recs[-1]['day']}, "
                   f"battery {b['power_mw']:g} MW / {b['energy_mwh']:g} MWh")
            src = 'own study based on ENTSO-E Transparency Platform 12.1.D'
            self.name.setText(f"lab_period_{recs[0]['day']}_{recs[-1]['day']}")
        self.caption.setText(cap)
        self.source.setText(src)
        self.canvas.draw_idle()
        self._latex()

    def _latex(self):
        self.latex.setPlainText(charts.latex_snippet(charts.slug(self.name.text()), self.caption.text(), self.source.text()))

    def export(self):
        name = charts.slug(self.name.text())
        self.name.setText(name)
        png, pdf = charts.export(self.canvas.figure, core.output_root() / 'figures', name)
        self._latex()
        (core.output_root() / 'figures' / f'{name}.tex').write_text(self.latex.toPlainText(), encoding='utf-8', newline='\n')
        self.status(f'Exported {png.name} (300 dpi), {pdf.name} and {name}.tex to {png.parent}')
