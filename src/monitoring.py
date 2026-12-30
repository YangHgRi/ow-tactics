"""Monitor hero configuration and reconcile GitHub issues for unknown heroes."""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from site_builder import HEROES_PATH, PORTRAITS_PATH, ROLE_CODES, _load_json, _resolve_slug

LABEL = 'hero-config'
LABEL_COLOR = 'd93f0b'
LABEL_DESCRIPTION = 'CounterWatch hero present in source data but missing complete local configuration'
BOT_LOGIN = 'github-actions[bot]'
MARKER_RE = re.compile(r'<!--\s*ow-tactics:unknown-hero:([A-Za-z0-9][A-Za-z0-9_.-]*)\s*-->')


def configured_heroes(heroes_path=HEROES_PATH, portraits_path=PORTRAITS_PATH):
    """Return display-ready heroes configured in assets, keyed by source slug.

    This mirrors the conditions site_builder uses before showing a hero: a valid
    role, Chinese name, subrole label and a resolvable portrait.
    """
    roster = _load_json(heroes_path)
    portraits = _load_json(portraits_path)
    known = {}
    for role in roster:
        role_code = ROLE_CODES.get(role.get('en'))
        if not role_code:
            continue
        for subrole in role.get('subroles', []):
            subrole_zh = subrole.get('zh') or ''
            if not subrole_zh:
                continue
            for hero in subrole.get('heroes', []):
                en = hero.get('en') or ''
                zh = hero.get('zh') or ''
                slug = _resolve_slug(en, portraits)
                if not zh or not slug or not portraits.get(slug) or slug in known:
                    continue
                known[slug] = {
                    'slug': slug,
                    'en': en,
                    'zh': zh,
                    'role': role_code,
                    'role_source': (role.get('en') or '').lower(),
                    'role_zh': role.get('zh', ''),
                    'subrole_zh': subrole_zh,
                }
    return known


def unknown_heroes(heroes, configured=None):
    configured = configured_heroes() if configured is None else configured
    return sorted(set(heroes) - set(configured))


def _issue_body(slug):
    return (
        f'<!-- ow-tactics:unknown-hero:{slug} -->\n'
        f"CounterWatch's 5V5 roster includes **`{slug}`**, but this repository does not have "
        'a complete display configuration for it yet. The hero is archived in snapshots and '
        'hidden from the page.\n\n'
        'To make it displayable:\n\n'
        f'- add an entry for `{slug}` in `assets/heroes.json` (Chinese name, role and subrole)\n'
        f'- add a portrait for `{slug}` in `assets/portraits.json`\n'
        '- push to `main`; the next run rebuilds the page and closes this issue automatically.\n'
    )


def _issue_title(slug):
    return f'New CounterWatch hero needs configuration: {slug}'


@dataclass
class ReconcileReport:
    unknown: list[str] = field(default_factory=list)
    actions: list[tuple[str, str, int | None]] = field(default_factory=list)
    skipped: str | None = None


class GitHubClient:
    """Small GitHub REST client with retries for transient failures."""

    def __init__(self, repository, token, api_url=None, timeout=30, retries=4, sleep=time.sleep):
        self.repository = repository
        self.token = token
        self.api_url = (api_url or os.environ.get('GITHUB_API_URL') or 'https://api.github.com').rstrip('/')
        self.timeout = timeout
        self.retries = retries
        self.sleep = sleep

    def request(self, method, path, payload=None):
        url = self.api_url + path
        data = json.dumps(payload).encode('utf-8') if payload is not None else None
        headers = {
            'Accept': 'application/vnd.github+json',
            'Authorization': f'Bearer {self.token}',
            'Content-Type': 'application/json',
            'User-Agent': 'ow-tactics-monitor',
            'X-GitHub-Api-Version': '2022-11-28',
        }
        for attempt in range(self.retries):
            try:
                request = Request(url, data=data, headers=headers, method=method)
                with urlopen(request, timeout=self.timeout) as response:
                    body = response.read()
                return json.loads(body) if body else None
            except HTTPError as error:
                body = error.read().decode('utf-8', 'replace')[:400]
                transient = error.code in (408, 429) or 500 <= error.code < 600
                if not transient or attempt == self.retries - 1:
                    raise RuntimeError(f'GitHub API {method} {path} failed: HTTP {error.code} {body}') from error
                self.sleep(2 ** attempt)
            except (OSError, HTTPException, UnicodeDecodeError, json.JSONDecodeError) as error:
                if attempt == self.retries - 1:
                    raise RuntimeError(f'GitHub API {method} {path} failed: {error}') from error
                self.sleep(2 ** attempt)

    def ensure_label(self):
        labels = self.request('GET', f'/repos/{self.repository}/labels?per_page=100') or []
        if any(item.get('name') == LABEL for item in labels):
            return
        self.request('POST', f'/repos/{self.repository}/labels', {
            'name': LABEL, 'color': LABEL_COLOR, 'description': LABEL_DESCRIPTION,
        })

    def list_issues(self):
        issues = []
        page = 1
        while True:
            batch = self.request(
                'GET', f'/repos/{self.repository}/issues?state=all&per_page=100&page={page}'
            ) or []
            issues.extend(item for item in batch if 'pull_request' not in item)
            if len(batch) < 100:
                break
            page += 1
        return issues

    def create_issue(self, slug):
        return self.request('POST', f'/repos/{self.repository}/issues', {
            'title': _issue_title(slug), 'body': _issue_body(slug), 'labels': [LABEL],
        })

    def create_comment(self, number, body):
        self.request('POST', f'/repos/{self.repository}/issues/{number}/comments', {'body': body})

    def update_issue(self, number, **fields):
        return self.request('PATCH', f'/repos/{self.repository}/issues/{number}', fields)


def _issue_slug(issue):
    match = MARKER_RE.search(issue.get('body') or '')
    return match[1] if match else None


def reconcile(heroes, configured=None, client=None, dry_run=False):
    """Open/reopen one issue per unknown hero and close issues once configured."""
    configured = configured_heroes() if configured is None else configured
    unknown = unknown_heroes(heroes, configured)
    report = ReconcileReport(unknown=unknown)
    if dry_run:
        report.skipped = 'dry-run'
        return report
    if client is None:
        repository = os.environ.get('GITHUB_REPOSITORY')
        token = os.environ.get('GITHUB_TOKEN')
        if not repository or not token:
            report.skipped = 'missing GitHub credentials'
            return report
        client = GitHubClient(repository, token)

    client.ensure_label()

    by_slug = {}
    for issue in client.list_issues():
        if (issue.get('user') or {}).get('login') != BOT_LOGIN:
            continue
        slug = _issue_slug(issue)
        if slug:
            by_slug.setdefault(slug, []).append(issue)
    for issues in by_slug.values():
        issues.sort(key=lambda item: item['number'])

    # Deduplicate pre-existing open issues by keeping the oldest one.
    for slug, issues in by_slug.items():
        open_issues = [issue for issue in issues if issue.get('state') == 'open']
        for duplicate in open_issues[1:]:
            number = duplicate['number']
            client.create_comment(number, f'Duplicate of #{open_issues[0]["number"]}; closing.')
            client.update_issue(number, state='closed')
            report.actions.append(('deduplicated', slug, number))

    for slug in unknown:
        issues = by_slug.get(slug, [])
        open_issues = [issue for issue in issues if issue.get('state') == 'open']
        if open_issues:
            continue
        if issues:
            number = issues[0]['number']
            client.create_comment(
                number,
                'The hero is no longer fully configured or is still reported by CounterWatch; '
                'reopening the configuration task.',
            )
            client.update_issue(number, state='open')
            report.actions.append(('reopened', slug, number))
        else:
            created = client.create_issue(slug)
            report.actions.append(('opened', slug, created['number']))

    ready = set(configured)
    for slug in sorted(ready):
        for issue in by_slug.get(slug, []):
            if issue.get('state') != 'open':
                continue
            number = issue['number']
            client.create_comment(
                number,
                'The hero now has a complete entry in `assets/heroes.json` and a portrait in '
                '`assets/portraits.json`, so it is included on the page. Closing automatically.',
            )
            client.update_issue(number, state='closed')
            report.actions.append(('closed', slug, number))
    return report


def write_summary(markdown):
    path = os.environ.get('GITHUB_STEP_SUMMARY')
    if path:
        with open(path, 'a', encoding='utf-8') as out:
            out.write(markdown.rstrip() + '\n\n')


def write_github_output(values=None, **extra):
    values = {**(values or {}), **extra}
    path = os.environ.get('GITHUB_OUTPUT')
    if not path:
        return
    with open(path, 'a', encoding='utf-8') as out:
        for key, value in values.items():
            if value is True:
                text = 'true'
            elif value is False:
                text = 'false'
            else:
                text = str(value).replace('\r', ' ').replace('\n', ' ')
            out.write(f'{key}={text}\n')


def format_unknown_warning(unknown):
    if not unknown:
        return ''
    heroes = ', '.join(f'`{slug}`' for slug in unknown)
    return f'Unknown heroes archived but hidden from the page: {heroes}'
