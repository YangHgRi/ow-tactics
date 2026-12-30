import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, UTC
from itertools import combinations
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

import collector
import main
import monitoring
import snapshots
from bs4 import BeautifulSoup


def make_rows(heroes, score=3.5, date=('2026-12-30',)):
    rows = []
    for a, b in combinations(sorted(heroes), 2):
        rows.append(dict(hero_slug=a, target_slug=b, score=score, tag='Wins the 1v1',
                         confidence='High', confidence_player_count=100))
        rows.append(dict(hero_slug=b, target_slug=a, score=-score, tag=None,
                         confidence='Good', confidence_player_count=50))
    return rows


def make_snapshot(day='2026-12-30', collected='2026-12-30T08:00:00+00:00',
                  heroes=('ana', 'ashe'), score=3.5):
    return snapshots.pack(day, collected, list(heroes), make_rows(heroes, score))


def roster_page(heroes):
    # heroes: list of (slug, display_name, role)
    links = ''.join(
        f'<a href="/stats/overwatch/heroes/{slug}"><div class="truncate">{name}</div>'
        f'<p>{role.title()}</p></a>' for slug, name, role in heroes
    )
    return BeautifulSoup(f'<html><body>{links}</body></html>', 'html.parser')


def counter_page(target, rows, day_text='December 30, 2026', mode='5V5',
                 article_date='2026-12-30T07:45:00Z'):
    # rows: list of (slug, display_name, role, score_text, confidence, players, tag)
    by_role = {}
    for slug, name, role, score, confidence, players, tag in rows:
        by_role.setdefault(role, []).append((slug, name, score, confidence, players, tag))
    sections = []
    for role, items in by_role.items():
        lis = []
        for slug, name, score, confidence, players, tag in items:
            tag_html = f'<span class="border-border/60">{tag}</span>' if tag else ''
            lis.append(
                f'<li><a href="/stats/overwatch/heroes/{slug}">'
                f'<span class="text-lg font-semibold">{score}</span>'
                f'<span class="text-white font-medium">{name}</span></a>'
                f'<abbr title="{confidence} confidence: {players:,} players">x</abbr>{tag_html}</li>'
            )
        sections.append(f'<section id="{role}-counters"><ol>{"".join(lis)}</ol></section>')
    html = (
        f'<html><body><nav><a aria-current="page">{mode}</a></nav>'
        f'<p>Source: Counterwatch community stats - all ranks, updated {day_text}</p>'
        f'<script type="application/ld+json">'
        f'{{"@type":"Article","dateModified":"{article_date}"}}</script>'
        f'{"".join(sections)}</body></html>'
    )
    return BeautifulSoup(html, 'html.parser')


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_data = snapshots.DATA
        snapshots.DATA = Path(self.tmp.name) / 'counters'

    def tearDown(self):
        snapshots.DATA = self.old_data
        self.tmp.cleanup()

    def test_pack_sets_version_and_validates_legacy(self):
        snapshot = make_snapshot()
        self.assertEqual(snapshot['version'], snapshots.SNAPSHOT_VERSION)
        legacy = {k: v for k, v in snapshot.items() if k != 'version'}
        snapshots.validate(legacy)
        path = snapshots.DATA / '2026/12/2026-12-30.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(legacy), encoding='utf-8')
        loaded = snapshots.load(path)
        self.assertNotIn('version', loaded)

    def test_reject_malformed_snapshots(self):
        base = make_snapshot()
        cases = [
            dict(base, version=99),
            dict(base, version=True),
            dict(base, date='2026-12-31'),  # collected_at earlier than source date
            dict(base, heroes=['ana']),
            dict(base, heroes=['ashe', 'ana']),
            dict(base, matchups=base['matchups'][:-1]),
            dict(base, mode='6V6'),
        ]
        bad_score = json.loads(json.dumps(base))
        bad_score['matchups'][0]['score'] = float('nan')
        cases.append(bad_score)
        bad_side = json.loads(json.dumps(base))
        bad_side['matchups'][0]['a_vs_b']['players'] = 0
        cases.append(bad_side)
        bad_conf = json.loads(json.dumps(base))
        bad_conf['matchups'][0]['a_vs_b']['confidence'] = 'Unknown'
        cases.append(bad_conf)
        for case in cases:
            with self.assertRaises(ValueError):
                snapshots.validate(case)

    def test_save_is_atomic_and_reports_changes(self):
        snapshot = make_snapshot()
        path, changed = snapshots.save_with_status(snapshot)
        self.assertTrue(changed)
        self.assertEqual(snapshots.load(path), snapshot)
        same = make_snapshot(collected='2026-12-30T09:00:00+00:00')
        path2, changed2 = snapshots.save_with_status(same)
        self.assertEqual(path2, path)
        self.assertFalse(changed2)
        self.assertEqual(snapshots.load(path)['collected_at'], snapshot['collected_at'])

        updated = make_snapshot(collected='2026-12-30T09:00:00+00:00', score=4.0)
        _, changed3 = snapshots.save_with_status(updated)
        self.assertTrue(changed3)
        self.assertEqual(snapshots.load(path)['matchups'][0]['score'], 4.0)

        invalid = make_snapshot()
        invalid['heroes'] = ['ana']
        with self.assertRaises(ValueError):
            snapshots.save_with_status(invalid)
        self.assertEqual(snapshots.load(path)['matchups'][0]['score'], 4.0)

    def test_upgrade_legacy_file_on_real_change(self):
        legacy = make_snapshot()
        legacy.pop('version')
        path = snapshots.DATA / '2026/12/2026-12-30.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(legacy), encoding='utf-8')
        new = make_snapshot(collected='2026-12-30T10:00:00+00:00', score=5.0)
        _, changed = snapshots.save_with_status(new)
        self.assertTrue(changed)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['version'], 2)


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.roster = {
            'ana': ('Ana', 'support'),
            'ashe': ('Ashe', 'damage'),
            'newhero': ('New Hero', 'damage'),
        }
        self.configured = {
            'ana': {'role_source': 'support'},
            'ashe': {'role_source': 'damage'},
        }

    def test_roster_and_source_date_validation(self):
        page = roster_page([('ana', 'Ana', 'support'), ('ashe', 'Ashe', 'damage')])
        self.assertEqual(collector.roster_from(page), {'ana': ('Ana', 'support'), 'ashe': ('Ashe', 'damage')})
        duplicate = roster_page([('ana', 'Ana', 'support'), ('ana', 'Ana', 'support')])
        with self.assertRaises(ValueError):
            collector.roster_from(duplicate)
        invalid_role = roster_page([('ana', 'Ana', 'healer')])
        with self.assertRaises(ValueError):
            collector.roster_from(invalid_role)
        page = counter_page('ana', [('ashe', 'Ashe', 'damage', '+2.0', 'High', 1200, None)],
                            article_date='2026-12-29T07:45:00Z')
        with self.assertRaisesRegex(ValueError, 'Inconsistent article'):
            collector.source_date(page)

    def test_validate_roster_rejects_missing_or_role_changed_known_hero(self):
        roster = {'ana': ('Ana', 'support')}
        with self.assertRaisesRegex(ValueError, 'missing configured heroes'):
            collector.validate_roster(roster, self.configured)
        roster = {'ana': ('Ana', 'damage'), 'ashe': ('Ashe', 'damage')}
        with self.assertRaisesRegex(ValueError, 'Role mismatch'):
            collector.validate_roster(roster, self.configured)

    def test_parse_page_accepts_unicode_minus_and_rejects_incomplete(self):
        rows = [
            ('ashe', 'Ashe', 'damage', '−3.5', 'Very high', 1234, 'Wins 1v1'),
            ('newhero', 'New Hero', 'damage', '±1.0', 'Limited', 50, None),
        ]
        page = counter_page('ana', rows)
        stamp, parsed = collector.parse_page(page, 'ana', self.roster)
        self.assertEqual(stamp, '2026-12-30')
        by_slug = {row['hero_slug']: row for row in parsed}
        self.assertEqual(by_slug['ashe']['score'], -3.5)
        self.assertEqual(by_slug['ashe']['confidence_player_count'], 1234)
        self.assertEqual(by_slug['newhero']['score'], 1.0)

        # Missing an opponent is incomplete coverage.
        partial = counter_page('ana', rows[:1])
        with self.assertRaises(collector.CoverageError):
            collector.parse_page(partial, 'ana', self.roster)

        # Malformed score/confidence or wrong mode are rejected.
        for bad in [
            counter_page('ana', [('ashe', 'Ashe', 'damage', 'NaN', 'High', 100, None),
                                 rows[1]]),
            counter_page('ana', [('ashe', 'Ashe', 'damage', '+2', 'High', 100, None),
                                 ('newhero', 'New Hero', 'damage', '+1', 'Nope', 100, None)]),
            counter_page('ana', rows, mode='6V6'),
        ]:
            with self.assertRaises(ValueError):
                collector.parse_page(bad, 'ana', self.roster)

        wrong_identity = counter_page('ana', [
            ('ashe', 'Wrong Name', 'damage', '+2', 'High', 100, None),
            rows[1],
        ])
        with self.assertRaisesRegex(ValueError, 'inconsistent identity'):
            collector.parse_page(wrong_identity, 'ana', self.roster)

    def test_fetch_retries_transient_errors_but_not_404(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'<html><body>ok</body></html>'

        def err(code):
            return HTTPError('https://example.test', code, 'err', {}, None)

        sleeps = []
        with mock.patch.object(collector, 'urlopen',
                               side_effect=[err(503), OSError('reset'), Response()]) as urlopen, \
                mock.patch.object(collector.time, 'sleep', sleeps.append):
            page = collector.fetch('heroes')
        self.assertEqual(page.get_text(strip=True), 'ok')
        self.assertEqual(urlopen.call_count, 3)
        self.assertEqual(sleeps, [1, 2])

        with mock.patch.object(collector, 'urlopen', side_effect=err(404)) as urlopen, \
                mock.patch.object(collector.time, 'sleep') as sleep:
            with self.assertRaises(HTTPError):
                collector.fetch('heroes')
        self.assertEqual(urlopen.call_count, 1)
        sleep.assert_not_called()

    def test_collect_archives_unknown_hero_and_rejects_missing_known(self):
        roster_heroes = [('ana', 'Ana', 'support'), ('ashe', 'Ashe', 'damage'),
                         ('newhero', 'New Hero', 'damage')]
        pages = {
            'heroes': roster_page(roster_heroes),
            'counters/ana': counter_page('ana', [
                ('ashe', 'Ashe', 'damage', '+3.0', 'High', 100, 'Wins 1v1'),
                ('newhero', 'New Hero', 'damage', '-2.0', 'Good', 60, None),
            ]),
            'counters/ashe': counter_page('ashe', [
                ('ana', 'Ana', 'support', '-3.0', 'High', 100, None),
                ('newhero', 'New Hero', 'damage', '+1.0', 'Good', 60, None),
            ]),
            'counters/newhero': counter_page('newhero', [
                ('ana', 'Ana', 'support', '+2.0', 'Good', 60, None),
                ('ashe', 'Ashe', 'damage', '-1.0', 'Good', 60, None),
            ]),
        }
        with mock.patch.object(collector, 'fetch', side_effect=lambda p: pages[p]), \
                mock.patch.object(monitoring, 'configured_heroes', return_value=self.configured):
            day, heroes, rows = collector.collect()
        self.assertEqual(day, '2026-12-30')
        self.assertIn('newhero', heroes)
        snapshot = snapshots.pack(day, '2026-12-30T08:00:00+00:00', heroes, rows)
        self.assertIn('newhero', snapshot['heroes'])
        self.assertEqual(len(snapshot['matchups']), 3)

        # A configured hero missing from the source roster is a hard failure.
        with mock.patch.object(collector, 'fetch', side_effect=lambda p: pages[p]), \
                mock.patch.object(monitoring, 'configured_heroes', return_value={
                    'ana': {'role_source': 'support'},
                    'missing': {'role_source': 'tank'},
                }):
            with self.assertRaisesRegex(ValueError, 'missing configured heroes'):
                collector.collect()

    def test_collect_reuses_same_date_unless_forced(self):
        archive = make_snapshot(heroes=('ana', 'ashe'))
        probe = counter_page('ana', [('ashe', 'Ashe', 'damage', '+3.5', 'High', 100, None)])
        calls = []
        with mock.patch.object(collector, 'fetch', side_effect=lambda p: calls.append(p) or probe):
            self.assertIsNone(collector.collect(archive))
        self.assertEqual(calls, ['counters/ana'])

        roster_page_obj = roster_page([
            ('ana', 'Ana', 'support'), ('ashe', 'Ashe', 'damage')])
        pages = {
            'heroes': roster_page_obj,
            'counters/ana': probe,
            'counters/ashe': counter_page('ashe', [
                ('ana', 'Ana', 'support', '-3.5', 'High', 100, None)]),
        }
        calls.clear()
        with mock.patch.object(collector, 'fetch', side_effect=lambda p: calls.append(p) or pages[p]), \
                mock.patch.object(monitoring, 'configured_heroes', return_value=self.configured):
            result = collector.collect(archive, force=True)
        self.assertIsNotNone(result)
        self.assertIn('heroes', calls)
        self.assertEqual(set(calls), {'heroes', 'counters/ana', 'counters/ashe'})


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode('utf-8') if self.payload is not None else b''


class FakeGitHub:
    def __init__(self, issues=None):
        self.issues = list(issues or [])
        self.comments = []
        self.labels = []
        self.next_number = max([i['number'] for i in self.issues], default=0) + 1
        self.dry = False

    def ensure_label(self):
        self.labels.append(monitoring.LABEL)

    def list_issues(self):
        return [dict(issue) for issue in self.issues]

    def create_issue(self, slug):
        issue = {
            'number': self.next_number,
            'state': 'open',
            'title': monitoring._issue_title(slug),
            'body': monitoring._issue_body(slug),
            'user': {'login': monitoring.BOT_LOGIN},
        }
        self.next_number += 1
        self.issues.append(issue)
        return issue

    def create_comment(self, number, body):
        self.comments.append((number, body))

    def update_issue(self, number, **fields):
        for issue in self.issues:
            if issue['number'] == number:
                issue.update(fields)
                return issue
        raise AssertionError(f'unknown issue {number}')


class IssueReconcileTests(unittest.TestCase):
    def setUp(self):
        self.configured = {'ana': {}, 'ashe': {}}

    def test_issue_lifecycle_dedup_reopen_and_close(self):
        fake = FakeGitHub()
        report = monitoring.reconcile(['ana', 'ashe', 'newhero'], configured=self.configured, client=fake)
        self.assertEqual(report.unknown, ['newhero'])
        self.assertEqual(report.actions, [('opened', 'newhero', 1)])
        self.assertEqual(len(fake.issues), 1)
        self.assertEqual(fake.issues[0]['title'], 'New CounterWatch hero needs configuration: newhero')
        self.assertIn('<!-- ow-tactics:unknown-hero:newhero -->', fake.issues[0]['body'])

        # Repeated runs do not duplicate the issue.
        report = monitoring.reconcile(['ana', 'ashe', 'newhero'], configured=self.configured, client=fake)
        self.assertEqual(report.actions, [])
        self.assertEqual(len(fake.issues), 1)

        # Config ready closes the issue automatically.
        ready = {'ana': {}, 'ashe': {}, 'newhero': {}}
        report = monitoring.reconcile(['ana', 'ashe', 'newhero'], configured=ready, client=fake)
        self.assertEqual(report.unknown, [])
        self.assertEqual(report.actions, [('closed', 'newhero', 1)])
        self.assertEqual(fake.issues[0]['state'], 'closed')
        self.assertTrue(any('Closing automatically' in body for _, body in fake.comments))

        # Config removed again reopens the same issue instead of creating another.
        report = monitoring.reconcile(['ana', 'ashe', 'newhero'], configured=self.configured, client=fake)
        self.assertEqual(report.actions, [('reopened', 'newhero', 1)])
        self.assertEqual(len(fake.issues), 1)
        self.assertEqual(fake.issues[0]['state'], 'open')

    def test_duplicate_open_issues_are_collapsed_and_closed_ones_ignored(self):
        body = monitoring._issue_body('newhero')
        bot = {'login': monitoring.BOT_LOGIN}
        fake = FakeGitHub([
            {'number': 5, 'state': 'closed', 'body': body, 'user': bot},
            {'number': 7, 'state': 'open', 'body': body, 'user': bot},
            {'number': 9, 'state': 'open', 'body': body, 'user': bot},
            {'number': 11, 'state': 'open', 'body': 'unrelated issue', 'user': bot},
            {'number': 12, 'state': 'open', 'body': body, 'user': {'login': 'some-user'}},
        ])
        report = monitoring.reconcile(['newhero'], configured={}, client=fake)
        self.assertEqual(report.actions, [('deduplicated', 'newhero', 9)])
        self.assertEqual(fake.issues[0]['state'], 'closed')
        self.assertEqual(fake.issues[1]['state'], 'open')  # oldest open kept
        self.assertEqual(fake.issues[2]['state'], 'closed')  # newer duplicate closed
        self.assertEqual(fake.issues[3]['state'], 'open')  # unrelated untouched
        self.assertEqual(fake.issues[4]['state'], 'open')  # user-authored issue ignored

    def test_dry_run_and_missing_credentials_skip_api(self):
        report = monitoring.reconcile(['newhero'], configured={}, dry_run=True)
        self.assertEqual(report.unknown, ['newhero'])
        self.assertEqual(report.skipped, 'dry-run')
        self.assertEqual(report.actions, [])

        with mock.patch.dict(os.environ, {}, clear=True):
            report = monitoring.reconcile(['newhero'], configured={})
        self.assertEqual(report.skipped, 'missing GitHub credentials')

    def test_github_client_retries_transient_and_fails_fast(self):
        sleeps = []
        client = monitoring.GitHubClient('o/r', 'token', api_url='https://api.example',
                                         sleep=sleeps.append)
        responses = [
            HTTPError('https://api.example', 502, 'bad', {}, None),
            FakeResponse([]),
        ]
        with mock.patch.object(monitoring, 'urlopen', side_effect=responses) as urlopen:
            self.assertEqual(client.list_issues(), [])
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(sleeps, [1])
        request = urlopen.call_args_list[0].args[0]
        self.assertEqual(request.get_header('Authorization'), 'Bearer token')

        with mock.patch.object(monitoring, 'urlopen',
                               side_effect=HTTPError('https://api.example', 403, 'no', {}, None)) as urlopen, \
                mock.patch.object(client, 'sleep', sleeps.append):
            with self.assertRaisesRegex(RuntimeError, 'HTTP 403'):
                client.list_issues()
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(sleeps, [1])

    def test_configured_heroes_requires_complete_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            heroes = Path(tmp) / 'heroes.json'
            portraits = Path(tmp) / 'portraits.json'
            heroes.write_text(json.dumps([{
                'zh': '重装', 'en': 'Tank',
                'subroles': [{'zh': '斗士', 'en': 'Bruiser', 'heroes': [
                    {'zh': '安娜', 'en': 'Ana'},
                    {'zh': '', 'en': 'Ashe'},
                    {'zh': '新英雄', 'en': 'New Hero'},
                ]}],
            }]), encoding='utf-8')
            portraits.write_text(json.dumps({'ana': 'data', 'ashe': 'data'}), encoding='utf-8')
            known = monitoring.configured_heroes(heroes, portraits)
        self.assertEqual(set(known), {'ana'})
        self.assertEqual(known['ana']['role_source'], 'tank')
        self.assertEqual(monitoring.unknown_heroes(['ana', 'ashe', 'newhero'], known),
                         ['ashe', 'newhero'])


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_data = snapshots.DATA
        self.old_main_data = main.DATA
        snapshots.DATA = Path(self.tmp.name) / 'counters'
        main.DATA = snapshots.DATA
        self.old_cwd = os.getcwd()

    def tearDown(self):
        snapshots.DATA = self.old_data
        main.DATA = self.old_main_data
        self.tmp.cleanup()

    def _write_archive(self, snapshot):
        path = snapshots.DATA / snapshot['date'][:4] / snapshot['date'][5:7] / f'{snapshot["date"]}.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot), encoding='utf-8')
        return path

    def test_update_reports_changed_and_skips_redundant_publish(self):
        legacy = make_snapshot(heroes=('ana', 'ashe'))
        legacy.pop('version')
        path = self._write_archive(legacy)
        new_day = make_snapshot(day='2026-12-31', collected='2026-12-31T08:00:00+00:00',
                                heroes=('ana', 'ashe'), score=4.0)
        output = Path(self.tmp.name) / 'github_output'
        with mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(output)}, clear=False), \
                mock.patch('collector.collect', return_value=('2026-12-31', ['ana', 'ashe'], make_rows(['ana', 'ashe'], 4.0))), \
                mock.patch.object(main, 'datetime') as dt:
            dt.now.return_value = datetime(2026, 12, 31, 8, 0, tzinfo=UTC)
            with redirect_stdout(io.StringIO()):
                result = main.update()
        self.assertTrue(result['changed'])
        self.assertTrue(path.exists())
        new_path = snapshots.DATA / '2026/12/2026-12-31.json'
        self.assertTrue(new_path.exists())
        self.assertEqual(snapshots.load(new_path)['version'], 2)
        output_text = output.read_text(encoding='utf-8')
        self.assertIn('changed=true', output_text)
        self.assertIn('source_date=2026-12-31', output_text)

        # Same-date reuse path reports changed=false and skips publishing.
        output.write_text('', encoding='utf-8')
        with mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(output)}, clear=False), \
                mock.patch('collector.collect', return_value=None):
            with redirect_stdout(io.StringIO()):
                result = main.update()
        self.assertFalse(result['changed'])
        self.assertIn('changed=false', output.read_text(encoding='utf-8'))

        # Forced collection that matches the archive also skips publishing.
        output.write_text('', encoding='utf-8')
        with mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(output)}, clear=False), \
                mock.patch('collector.collect', return_value=('2026-12-31', ['ana', 'ashe'],
                                                              make_rows(['ana', 'ashe'], 4.0))), \
                mock.patch.object(main, 'datetime') as dt:
            dt.now.return_value = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
            with redirect_stdout(io.StringIO()):
                result = main.update(force=True)
        self.assertFalse(result['changed'])
        self.assertIn('changed=false', output.read_text(encoding='utf-8'))

    def test_update_failure_preserves_archive_and_writes_summary(self):
        old = make_snapshot(heroes=('ana', 'ashe'))
        path = self._write_archive(old)
        before = path.read_bytes()
        summary = Path(self.tmp.name) / 'summary.md'
        with mock.patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary)}, clear=False), \
                mock.patch('collector.collect', side_effect=collector.CoverageError('ana: missing opponents')):
            with redirect_stderr(io.StringIO()):
                with self.assertRaises(collector.CoverageError):
                    main.update()
            main.report_failure('update', collector.CoverageError('ana: missing opponents'),
                                'The existing archive was left untouched and no deployment was published.')
        self.assertEqual(path.read_bytes(), before)
        text = summary.read_text(encoding='utf-8')
        self.assertIn('OW Tactics update failed', text)
        self.assertIn('missing opponents', text)

    def test_build_explicit_snapshot_does_not_require_preview(self):
        snapshot = make_snapshot(heroes=('ana', 'ashe'))
        path = self._write_archive(snapshot)
        output = Path(self.tmp.name) / 'dist' / 'index.html'
        with mock.patch('site_builder.render', return_value='<html id="cw-data"></html>') as render:
            main.build(path, output)
        self.assertTrue(output.exists())
        self.assertFalse((output.parent / 'preview.png').exists())
        render.assert_called_once()

    def test_build_regular_copies_preview_and_archives(self):
        old = make_snapshot(day='2026-12-29', collected='2026-12-29T08:00:00+00:00',
                            heroes=('ana', 'ashe'))
        new = make_snapshot(day='2026-12-30', heroes=('ana', 'ashe'), score=4.0)
        self._write_archive(old)
        self._write_archive(new)
        output = Path(self.tmp.name) / 'dist' / 'index.html'
        with mock.patch('site_builder.render', return_value='<html id="cw-data"></html>') as render:
            main.build(None, output)
        self.assertTrue((output.parent / 'preview.png').exists())
        self.assertTrue((output.parent / 'data/2026/12/2026-12-29.json').exists())
        render.assert_called_once()
        dates = render.call_args.args[1]
        self.assertEqual(dates, ['2026-12-29', '2026-12-30'])


if __name__ == '__main__':
    unittest.main()
