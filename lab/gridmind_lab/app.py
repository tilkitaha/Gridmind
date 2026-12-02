"""GridMind Lab main window: sidebar navigation, pages, screenshots and status."""
import sys
from datetime import datetime

from PySide6.QtCore import QLocale, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import core
from .page_charts import ChartsPage
from .page_data import DataPage
from .page_experiments import ExperimentsPage
from .page_finance import FinancePage
from .page_lab import LabPage
from .page_live import LivePage
from .style import AMBER, BLUE, QSS


def app_icon(size=64):
    """Half charge, half discharge: the two colours of every chart in the app."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(4, 4, size - 8, size - 8), size * 0.18, size * 0.18)
    p.setClipPath(clip)
    p.fillRect(QRectF(0, 0, size / 2, size), QColor(BLUE))
    p.fillRect(QRectF(size / 2, 0, size / 2, size), QColor(AMBER))
    p.end()
    return QIcon(pix)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('GridMind Lab')
        self.setWindowIcon(app_icon())
        self.resize(1440, 900)
        say = self.statusBar().showMessage
        self.pages = {'Simulation lab': LabPage(say), 'Live test': LivePage(say), 'Finance': FinancePage(say),
                      'Data': DataPage(say), 'Experiments': ExperimentsPage(say), 'Chart studio': ChartsPage(say)}
        p = self.pages
        lab, live, fin, data, charts = p['Simulation lab'], p['Live test'], p['Finance'], p['Data'], p['Chart studio']
        def to_charts(data, kind):
            charts.receive(data, kind)
            self.nav.setCurrentRow(list(p).index('Chart studio'))

        lab.to_charts.connect(to_charts)
        fin.to_charts.connect(to_charts)
        fin.want_period.connect(lambda a, b: lab.run_range(a, b) or fin.receive_failed())
        lab.period_ready.connect(fin.receive_period)
        lab.run_failed.connect(fin.receive_failed)
        for slot in (lab.refresh_days, self.refresh_status, live.refresh):
            data.data_changed.connect(slot)
        self.stack = QStackedWidget()
        for page in self.pages.values():
            self.stack.addWidget(page)
        body = QWidget()
        h = QHBoxLayout(body)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._sidebar())
        page_area = QWidget()
        pv = QVBoxLayout(page_area)
        pv.setContentsMargins(20, 14, 20, 10)
        pv.addWidget(self.stack)
        h.addWidget(page_area, 1)
        self.setCentralWidget(body)
        QShortcut(QKeySequence('Ctrl+Shift+S'), self, activated=lambda: self.screenshot(page_only=True))
        QShortcut(QKeySequence('Ctrl+Alt+S'), self, activated=lambda: self.screenshot(page_only=False))
        for i in range(len(self.pages)):
            QShortcut(QKeySequence(f'Ctrl+{i + 1}'), self, activated=lambda i=i: self.nav.setCurrentRow(i))
        self.refresh_status()
        self.statusBar().showMessage(f'Outputs: {core.output_root()}')

    def _sidebar(self):
        side = QFrame(objectName='sidebar')
        side.setFixedWidth(210)
        v = QVBoxLayout(side)
        v.setContentsMargins(0, 18, 0, 14)
        v.setSpacing(0)
        brand = QHBoxLayout()
        brand.setContentsMargins(18, 0, 18, 0)
        mark = QLabel()
        mark.setPixmap(app_icon(28).pixmap(28, 28))
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel('GridMind Lab', objectName='brand')
        sub = QLabel('Thesis workbench', objectName='brandsub')
        names.addWidget(title)
        names.addWidget(sub)
        brand.addWidget(mark)
        brand.addSpacing(8)
        brand.addLayout(names, 1)
        v.addLayout(brand)
        v.addSpacing(22)
        self.nav = QListWidget(objectName='nav')
        self.nav.addItems(list(self.pages))
        for i in range(self.nav.count()):
            self.nav.item(i).setToolTip(f'Ctrl+{i + 1}')
        self.nav.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        v.addWidget(self.nav, 1)
        self.protocol_chip = QLabel(objectName='chip')
        self.token_chip = QLabel(objectName='chip')
        for chip in (self.protocol_chip, self.token_chip):
            chip.setWordWrap(True)
            v.addWidget(chip)
        v.addSpacing(10)
        for text, page_only, tip in [('Capture page', True, 'Ctrl+Shift+S · the current page only, for the thesis'),
                                     ('Capture window', False, 'Ctrl+Alt+S · the whole window')]:
            b = QPushButton(text, objectName='sidebutton')
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, po=page_only: self.screenshot(page_only=po))
            v.addWidget(b)
        return side

    def refresh_status(self):
        frozen = core.protocol_frozen()
        self.protocol_chip.setText('● Test protocol frozen' if frozen else '● Test locked: protocol is a draft')
        source = core.token_source()
        self.token_chip.setText('● ENTSO-E token saved' if source else '● No ENTSO-E token yet')
        self.token_chip.setProperty('state', 'ok' if source else 'warn')
        self.protocol_chip.setProperty('state', 'ok' if frozen else 'info')
        for chip in (self.protocol_chip, self.token_chip):
            chip.style().unpolish(chip)
            chip.style().polish(chip)

    def screenshot(self, page_only=True, scale=2):
        """Render at twice the size, so text stays sharp in the printed thesis."""
        target = self.stack.currentWidget() if page_only else self
        img = QImage(target.size() * scale, QImage.Format.Format_ARGB32)
        img.setDevicePixelRatio(scale)
        img.fill(Qt.GlobalColor.white)
        target.render(img)
        page = self.nav.currentItem().text().lower().replace(' ', '_')
        path = core.output_root() / 'screenshots' / f'{datetime.now():%Y%m%d_%H%M%S}_{page}.png'
        img.save(str(path))
        self.statusBar().showMessage(f'Screenshot saved: {path}', 8000)
        return path


def main(splash=None):
    # English number format (2.000, not 2,000) so screenshots read the same in the English thesis
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom))
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName('GridMind Lab')
    app.setWindowIcon(app_icon())
    app.setStyleSheet(QSS)
    if splash:
        splash.showMessage('Loading prices and agents…', Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter,
                           QColor('#D9E1E6'))
        app.processEvents()
    win = MainWindow()
    win.show()
    if splash:
        splash.finish(win)
    return app.exec()
