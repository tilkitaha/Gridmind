"""Where the thesis repository is and where the app writes.

The app lives in lab/ of the repository and reads the repository it sits in (code, protocol,
checkpoints, recorded results, local ENTSO-E files). A local, uncommitted lab.json or the
GRIDMIND_REPO variable can point it elsewhere. It writes only: its own outputs (OUTPUT,
git-ignored), live prices under data/polish/live (git-ignored; only their hashes are committed),
and results the user publishes into results/ of the repository.
"""
import json
import os
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
_settings = HOME / 'lab.json'
_cfg = json.loads(_settings.read_text(encoding='utf-8')) if _settings.exists() else {}

_IN_REPO = (HOME.parent / 'src' / 'gridmind_research').is_dir()                # lab/ inside the repository
REPO = Path(os.environ.get('GRIDMIND_REPO') or _cfg.get('thesis_repo')
            or (HOME.parent if _IN_REPO else HOME.parent / 'Gridmind')).resolve()
OUTPUT = Path(_cfg.get('outputs') or HOME / 'outputs').resolve()
PYTHON = REPO / '.venv' / 'Scripts' / 'python.exe'       # runs the repository's experiment scripts


def output(sub):
    path = OUTPUT / sub
    path.mkdir(parents=True, exist_ok=True)
    return path
