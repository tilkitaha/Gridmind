"""Make the app and the thesis repository's research code importable, and run from the repository root."""
import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME))

from gridmind_lab.config import REPO  # noqa: E402

sys.path.insert(1, str(REPO / 'src'))
os.chdir(REPO)
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QPA_FONTDIR', 'C:/Windows/Fonts')
