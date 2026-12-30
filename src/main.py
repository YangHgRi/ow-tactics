"""Collect a complete snapshot or render a local archive without network access."""
import argparse
import shutil
from datetime import datetime, UTC
from pathlib import Path

from snapshots import DATA, ROOT, latest, load, pack, save


def update(reuse):
    from collector import collect
    previous = latest()
    archive = load(previous) if previous else None
    result = collect(archive if reuse else None)
    if result is None:
        print(f'Reusing validated snapshot: {previous}')
        return
    day, heroes, rows = result
    collected = datetime.now(UTC).isoformat(timespec='seconds')
    snapshot = pack(day, collected, heroes, rows)
    if archive:
        missing = set(archive['heroes']) - set(heroes)
        if missing or day < previous.stem:
            raise ValueError(f'Stale or incomplete roster: {day}, missing {sorted(missing)}')
    print(save(snapshot))


def build(path, output):
    from site_builder import render
    archives = sorted(DATA.glob('????/??/????-??-??.json')) if not path else []
    path = path or (archives[-1] if archives else None)
    if not path:
        raise FileNotFoundError('No snapshots available; run update first')
    page = render(load(path), [p.stem for p in archives] or [path.stem])
    if '__COUNTERWATCH_DATA__' in page or 'id="cw-data"' not in page:
        raise ValueError('Missing embedded matchup data')
    output.parent.mkdir(parents=True, exist_ok=True)
    for archive in archives[:-1]:
        dest = output.parent / 'data' / archive.relative_to(DATA)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(archive, dest)
    output.write_text(page, encoding='utf-8')
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    updater = commands.add_parser('update', help='Collect and archive CW data')
    updater.add_argument('--reuse-current', action='store_true',
                         help='Read one CW page and reuse the latest snapshot if its source date matches')
    builder = commands.add_parser('build', help='Build an offline page from the latest or specified snapshot')
    builder.add_argument('snapshot', nargs='?', type=Path)
    builder.add_argument('--output', type=Path, default=ROOT / 'dist' / 'index.html')
    args = parser.parse_args()
    if args.command == 'update':
        update(args.reuse_current)
    else:
        build(args.snapshot, args.output)
