"""Put a result from the app into results/ of the thesis repository, where it can be committed.

A published folder is never overwritten, and an ORIGIN.json records how it was made: app
version, time, inputs. Raw ENTSO-E prices are refused, because the ENTSO-E Terms of Use do not
allow them to be redistributed (docs/ENTSOE_DATA_USE.md).
"""
import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from ..config import HOME, REPO

RESULTS = REPO / 'results'
PRICE_MARKERS = ('value_eur_mwh', 'realized_price')    # column names of ENTSO-E price series
CATEGORIES = ('lab', 'finance', 'live_paper_trading')


def app_version():
    try:
        out = subprocess.run(['git', '-C', str(HOME), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True,
                             timeout=10, check=True)
        dirty = subprocess.run(['git', '-C', str(HOME), 'status', '--porcelain'], capture_output=True, text=True,
                               timeout=10, check=True).stdout.strip()
        return out.stdout.strip() + ('+changes' if dirty else '')
    except (OSError, subprocess.SubprocessError):
        return 'unknown'


def looks_like_prices(content):
    """True for a file, table or text that carries an ENTSO-E price series."""
    if isinstance(content, Path):
        text = content.read_text(encoding='utf-8', errors='ignore')
    elif isinstance(content, (dict, list)):
        text = json.dumps(content, default=str)
    else:
        text = str(content)
    return any(marker in text for marker in PRICE_MARKERS)


def publish(category, name, files, inputs, note=''):
    """files: {file name: Path to copy | dict or list to write as JSON | str to write as text}."""
    if category not in CATEGORIES:
        raise ValueError(f'Unknown category {category}')
    safe = ''.join(c if c.isalnum() or c in '-_' else '_' for c in name).strip('_')
    target = RESULTS / category / safe
    if target.exists():
        raise FileExistsError(f'{target.relative_to(REPO)} already exists; results are never overwritten')
    for fname, content in files.items():
        if looks_like_prices(content):
            raise PermissionError(f'{fname} looks like ENTSO-E prices, which are not redistributed')
    target.mkdir(parents=True)
    for fname, content in files.items():
        dst = target / fname
        if isinstance(content, Path):
            shutil.copyfile(content, dst)
        elif isinstance(content, (dict, list)):
            dst.write_text(json.dumps(content, indent=2, default=float), encoding='utf-8', newline='\n')
        else:
            dst.write_text(str(content), encoding='utf-8', newline='\n')
    origin = {'made_by': 'GridMind Lab (lab/ in this repository)', 'app_version': app_version(),
              'created_utc': datetime.now(UTC).isoformat(timespec='seconds'), 'note': note, 'inputs': inputs}
    (target / 'ORIGIN.json').write_text(json.dumps(origin, indent=2, default=float), encoding='utf-8', newline='\n')
    return target
