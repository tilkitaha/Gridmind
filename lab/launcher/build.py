"""Build "GridMind Lab.exe" next to lab.json, in a build-only virtual environment.

  python launcher\\build.py            (any Python 3.12; PyInstaller goes into launcher\\.buildenv)

The thesis repository's .venv is not touched. The exe is a small launcher (see launcher.py).
"""
import shutil
import subprocess
import sys
import venv
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = HERE.parent
ENV = HERE / '.buildenv'
PYINSTALLER = '6.11.1'
NAME = 'GridMind Lab'


def main():
    py = ENV / 'Scripts' / 'python.exe'
    if not py.exists():
        venv.create(ENV, with_pip=True)
        subprocess.run([str(py), '-m', 'pip', 'install', '--quiet', f'pyinstaller=={PYINSTALLER}'], check=True)
    work = HERE / 'build'
    subprocess.run([str(py), '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed',
                    '--name', NAME, '--icon', str(HERE / 'gridmind_lab.ico'),
                    '--distpath', str(work / 'dist'), '--workpath', str(work / 'tmp'), '--specpath', str(work),
                    str(HERE / 'launcher.py')], check=True)
    target = HOME / f'{NAME}.exe'
    shutil.copyfile(work / 'dist' / f'{NAME}.exe', target)
    print(target)


if __name__ == '__main__':
    sys.exit(main())
