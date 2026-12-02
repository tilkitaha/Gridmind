"""Start GridMind Lab with the thesis repository's Python (the launcher exe calls this).

A splash screen appears first: loading the libraries and the development prices takes a few
seconds, more on a cold start.
"""
import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))

from PySide6.QtCore import QLocale, QRectF  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QSplashScreen  # noqa: E402

from gridmind_lab.config import REPO  # noqa: E402


def splash_screen():
    pix = QPixmap(420, 220)
    pix.fill(QColor('#101C26'))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    mark = QPainterPath()                             # the app icon: half charge blue, half discharge amber
    mark.addRoundedRect(QRectF(40, 62, 48, 48), 9, 9)
    p.setClipPath(mark)
    p.fillRect(QRectF(40, 62, 24, 48), QColor('#23638A'))
    p.fillRect(QRectF(64, 62, 24, 48), QColor('#D8941A'))
    p.setClipping(False)
    p.setPen(QColor('white'))
    p.setFont(QFont('Segoe UI', 20, QFont.Weight.DemiBold))
    p.drawText(QRectF(104, 58, 300, 34), 'GridMind Lab')
    p.setPen(QColor('#9FB0BB'))
    p.setFont(QFont('Segoe UI', 10))
    p.drawText(QRectF(106, 92, 300, 24), 'Thesis workbench')
    p.end()
    return QSplashScreen(pix)


if __name__ == '__main__':
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedKingdom))
    app = QApplication(sys.argv)
    splash = splash_screen()
    splash.show()
    app.processEvents()
    os.chdir(REPO)                                   # repository scripts expect to run from its root
    sys.path.insert(1, str(REPO / 'src'))
    from gridmind_lab.app import main
    sys.exit(main(splash))
