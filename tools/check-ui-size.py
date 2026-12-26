"""Check the combined size of each kind of built frontend code."""
from pathlib import Path
import sys

DIST = Path(__file__).resolve().parents[1] / 'output/tauri-redunar/ui/dist'
LIMITS = {'JavaScript': 280 * 1024, 'CSS': 295 * 1024, 'HTML': 6 * 1024}
KINDS = {'.js': 'JavaScript', '.mjs': 'JavaScript', '.css': 'CSS', '.html': 'HTML'}


def check(directory):
    totals = dict.fromkeys(LIMITS, 0)
    if not (directory / 'index.html').is_file() or not (directory / 'index.html').stat().st_size:
        raise ValueError('Missing or empty frontend entry point.')
    for path in directory.rglob('*'):
        kind = KINDS.get(path.suffix.lower())
        if kind and path.is_file():
            totals[kind] += path.stat().st_size
    failed = []
    for kind, size in totals.items():
        print(f'{kind}: {size} bytes (limit {LIMITS[kind]})')
        if not 0 < size <= LIMITS[kind]:
            failed.append(kind)
    if failed:
        raise ValueError('Missing or oversized frontend output: ' + ', '.join(failed))


if __name__ == '__main__':
    try:
        check(DIST)
    except (OSError, ValueError) as error:
        sys.exit(str(error))
