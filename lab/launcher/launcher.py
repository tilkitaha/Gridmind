"""GridMind Lab.exe: start the app with the thesis repository's Python, without a console window.

The exe holds no research code. It reads lab.json next to itself, finds the repository's
.venv and runs run_lab.py with pythonw.exe, so the app, the experiments and the live test
all use the one environment the thesis results were made with. Standard library only.
"""
import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path


def home():
    """The GridMind Lab folder: where the exe (or this script's parent folder) lives."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def fail(message):
    ctypes.windll.user32.MessageBoxW(None, message, 'GridMind Lab', 0x10)
    return 1


def main():
    root = home()
    settings = root / 'lab.json'
    try:
        cfg = json.loads(settings.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        return fail(f'Cannot read {settings}:\n{e}')
    repo = Path(os.environ.get('GRIDMIND_REPO') or cfg.get('thesis_repo', ''))
    pythonw = repo / '.venv' / 'Scripts' / 'pythonw.exe'
    script = root / 'run_lab.py'
    if not pythonw.exists():
        return fail(f'The thesis repository\'s Python was not found:\n{pythonw}\n\n'
                    f'Set "thesis_repo" in {settings} to the Gridmind folder that contains .venv.')
    if not script.exists():
        return fail(f'{script} is missing.')
    subprocess.Popen([str(pythonw), str(script)], cwd=str(root), close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    return 0


if __name__ == '__main__':
    sys.exit(main())
