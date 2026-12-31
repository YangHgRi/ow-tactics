"""Collect a complete snapshot or render a local archive without network access."""
import argparse
import shutil
import sys
from datetime import datetime, UTC
from pathlib import Path

from snapshots import DATA, ROOT, SNAPSHOT_VERSION, latest, load, pack, save_with_status


def _error_text(error):
    return f'{type(error).__name__}: {error}'


def report_failure(stage, error, detail=None):
    from monitoring import write_summary

    text = _error_text(error)
    lines = [
        f'## OW Tactics {stage} failed',
        '',
        f'**Error:** `{text}`',
    ]
    if detail:
        lines.extend(['', detail])
    write_summary('\n'.join(lines))
    print(f'::error title=OW Tactics {stage} failed::{text.replace(chr(10), " ")}', file=sys.stderr)
    print(text, file=sys.stderr)


def update(reuse=True, force=False):
    from collector import collect
    from monitoring import (
        configured_heroes, format_unknown_warning, unknown_heroes,
        write_github_output, write_summary,
    )

    previous = latest()
    archive = load(previous) if previous else None
    result = collect(archive if reuse and not force else None, force=force)
    configured = configured_heroes()
    if result is None:
        unknown = unknown_heroes(archive['heroes'], configured)
        warning = format_unknown_warning(unknown)
        if warning:
            print(f'::warning title=Unknown CounterWatch hero::{warning}')
            print(warning)
        print(f'Reusing validated snapshot: {previous}')
        lines = [
            '## OW Tactics data update',
            '',
            '- Result: **unchanged** (source date matches latest archive; full collection skipped)',
            f'- Source date: **{archive["date"]}**',
            f'- Snapshot: `{previous}` (version {archive.get("version", 1)})',
            '- Publishing: skipped because the daily source is unchanged',
        ]
        if warning:
            lines.append(f'- Warning: {warning}')
        write_summary('\n'.join(lines))
        write_github_output(changed=False, source_date=archive['date'], status='unchanged')
        return {'changed': False, 'date': archive['date'], 'path': previous}

    day, heroes, rows = result
    collected = datetime.now(UTC).isoformat(timespec='seconds')
    snapshot = pack(day, collected, heroes, rows)
    if archive:
        missing = sorted(set(archive['heroes']) - set(heroes))
        if missing:
            raise ValueError(f'Incomplete roster: missing archived heroes {missing}')
        if day < previous.stem:
            raise ValueError(f'Stale source date {day} is older than archived {previous.stem}')
    path, changed = save_with_status(snapshot)
    unknown = unknown_heroes(heroes, configured)
    warning = format_unknown_warning(unknown)
    if warning:
        print(f'::warning title=Unknown CounterWatch hero::{warning}')
        print(warning)
    print(path)
    if changed:
        result_text = 'updated' if not force else 'updated (forced collection)'
        publish_text = 'enabled'
    else:
        result_text = 'unchanged (collected data matches existing archive)'
        publish_text = 'enabled (forced run)' if force else 'skipped because nothing changed'
    lines = [
        '## OW Tactics data update',
        '',
        f'- Result: **{result_text}**',
        f'- Source date: **{day}**',
        f'- Snapshot: `{path}` (version {SNAPSHOT_VERSION})',
        f'- Publishing: {publish_text}',
    ]
    if warning:
        lines.append(f'- Warning: {warning}')
    write_summary('\n'.join(lines))
    write_github_output(changed=changed, source_date=day, status='updated' if changed else 'unchanged')
    return {'changed': changed, 'date': day, 'path': path}


def reconcile_issues():
    from monitoring import (
        configured_heroes, format_unknown_warning, reconcile, write_summary,
    )

    previous = latest()
    if not previous:
        raise FileNotFoundError('No snapshots available; run update first')
    snapshot = load(previous)
    configured = configured_heroes()
    lines = [
        '## OW Tactics unknown hero check',
        '',
        f'- Snapshot: `{previous}` ({snapshot["date"]})',
    ]
    try:
        report = reconcile(snapshot['heroes'], configured=configured)
    except Exception as error:
        # A GitHub API outage should not block publishing good data, but it
        # must be visible in the run summary and annotation.
        text = _error_text(error)
        warning = format_unknown_warning(list(set(snapshot['heroes']) - set(configured)))
        lines.extend([
            f'- GitHub issue sync: **failed** ({text})',
        ])
        if warning:
            lines.append(f'- Warning: {warning}')
        write_summary('\n'.join(lines))
        print(f'::warning title=GitHub issue sync failed::{text.replace(chr(10), " ")}', file=sys.stderr)
        print(text, file=sys.stderr)
        return {'error': text, 'unknown': sorted(set(snapshot['heroes']) - set(configured))}

    warning = format_unknown_warning(report.unknown)
    if warning:
        lines.append(f'- Warning: {warning}')
        print(f'::warning title=Unknown CounterWatch hero::{warning}')
    if report.skipped:
        lines.append(f'- GitHub issue sync: skipped ({report.skipped})')
    elif report.unknown:
        lines.append(f'- Unknown heroes: {", ".join(f"`{slug}`" for slug in report.unknown)}')
    else:
        lines.append('- Unknown heroes: none')
    if report.actions:
        lines.append('')
        lines.append('| Issue action | Hero | Issue |')
        lines.append('| --- | --- | --- |')
        for action, slug, number in report.actions:
            lines.append(f'| {action} | `{slug}` | #{number} |')
    else:
        lines.append('- Issue changes: none')
    write_summary('\n'.join(lines))
    return {
        'unknown': report.unknown,
        'actions': report.actions,
        'skipped': report.skipped,
    }


def build(path, output):
    from site_builder import render

    explicit = path is not None
    archives = sorted(DATA.glob('????/??/????-??-??.json')) if not explicit else []
    path = path or (archives[-1] if archives else None)
    if not path:
        raise FileNotFoundError('No snapshots available; run update first')
    snapshot = load(path)
    for archive in archives[:-1]:
        dest = output.parent / 'data' / archive.relative_to(DATA)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(archive, dest)
    page = render(snapshot, [p.stem for p in archives] or [path.stem])
    if '__COUNTERWATCH_DATA__' in page or 'id="cw-data"' not in page:
        raise ValueError('Missing embedded matchup data')
    output.parent.mkdir(parents=True, exist_ok=True)
    if not explicit and archives:
        for asset in ('preview.png', 'icon-192.png', 'icon-512.png', 'maskable-512.png'):
            shutil.copyfile(ROOT / 'assets' / asset, output.parent / asset)
        for resource in ('sw.js', 'manifest.webmanifest'):
            shutil.copyfile(ROOT / 'src' / resource, output.parent / resource)
        page = page.replace('<!-- app-links -->',
                            '<link rel="manifest" href="manifest.webmanifest">\n'
                            '<link rel="apple-touch-icon" href="icon-192.png">')
    output.write_text(page, encoding='utf-8')
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    updater = commands.add_parser('update', help='Collect and archive CW data')
    updater.add_argument('--force', action='store_true',
                         help='Collect all matchups even when the source date matches the latest archive')
    commands.add_parser('reconcile', help='Reconcile GitHub issues for unknown heroes')
    builder = commands.add_parser('build', help='Build an offline page from the latest or specified snapshot')
    builder.add_argument('snapshot', nargs='?', type=Path)
    builder.add_argument('--output', type=Path, default=ROOT / 'dist' / 'index.html')
    args = parser.parse_args()
    if args.command == 'update':
        try:
            update(reuse=True, force=args.force)
        except Exception as error:
            report_failure(
                'update', error,
                'The existing archive was left untouched and no deployment was published.',
            )
            sys.exit(1)
    elif args.command == 'reconcile':
        try:
            reconcile_issues()
        except Exception as error:
            report_failure('reconcile', error, 'No data was modified.')
            sys.exit(1)
    else:
        try:
            build(args.snapshot, args.output)
        except Exception as error:
            report_failure(
                'build', error,
                'The archive was not modified; the previous successful deployment remains live.',
            )
            sys.exit(1)
