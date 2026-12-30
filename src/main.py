"""Collect a complete snapshot or render a local archive without network access."""
import argparse
from datetime import datetime, UTC
from pathlib import Path

from snapshots import ROOT, latest, load, pack, save


def update():
    from collector import collect
    day, heroes, rows = collect()
    collected = datetime.now(UTC).isoformat(timespec='seconds')
    snapshot = pack(day, collected, heroes, rows)
    previous = latest()
    if previous:
        missing = set(load(previous)['heroes']) - set(heroes)
        if missing or day < previous.stem:
            raise ValueError(f'Stale or incomplete roster: {day}, missing {sorted(missing)}')
    print(save(snapshot))


def build(path, output):
    from site_builder import render
    if not path:
        raise FileNotFoundError('No snapshots available; run update first')
    page = render(load(path))
    if '__COUNTERWATCH_DATA__' in page or 'id="cw-data"' not in page:
        raise ValueError('Missing embedded matchup data')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding='utf-8')
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('update', help='Collect and archive CW data')
    builder = commands.add_parser('build', help='Build an offline page from the latest or specified snapshot')
    builder.add_argument('snapshot', nargs='?', type=Path)
    builder.add_argument('--output', type=Path, default=ROOT / 'dist' / 'index.html')
    args = parser.parse_args()
    if args.command == 'update':
        update()
    else:
        build(args.snapshot or latest(), args.output)
