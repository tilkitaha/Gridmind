"""Write launcher/gridmind_lab.ico from the app's own mark (run with the thesis repository's Python)."""
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME))

from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication([])
from gridmind_lab.app import app_icon  # noqa: E402

out = HOME / 'launcher' / 'gridmind_lab.ico'
pixmap = app_icon(256).pixmap(256, 256)
if not pixmap.save(str(out), 'ICO'):
    raise SystemExit('Qt could not write the icon')
print(out)
