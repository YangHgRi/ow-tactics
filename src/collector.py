"""Read CounterWatch 5V5 all-ranks pages. Pair validation lives in snapshots."""
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

from snapshots import CONFIDENCE_LEVELS

BASE = 'https://www.counterwatch.gg/stats/overwatch/'


class CoverageError(ValueError):
    """The source lists fewer opponents than the roster requires."""


def fetch(path):
    request = Request(BASE + path, headers={
        'User-Agent': 'OW-Tactics/1.0 (+https://github.com/YangHgRi/ow-tactics)',
        'Accept-Language': 'en-US', 'Cache-Control': 'no-cache',
    })
    for attempt in range(4):
        try:
            with urlopen(request, timeout=35) as response:
                return BeautifulSoup(response.read().decode('utf-8'), 'html.parser')
        except (OSError, HTTPException, UnicodeDecodeError) as error:
            if attempt == 3:
                raise
            delay = 2 ** attempt
            if isinstance(error, HTTPError):
                if error.code < 500 and error.code not in (408, 429):
                    raise
                headers = error.headers or {}
                retry = headers.get('Retry-After', '')
                if retry.isdecimal():
                    delay = max(delay, int(retry))
            time.sleep(delay)


def roster_from(page):
    roster = {}
    for link in page.select('a[href^="/stats/overwatch/heroes/"]'):
        name, role = link.select_one('div.truncate'), link.find('p')
        if not name or not role:
            continue
        slug = link['href'].rstrip('/').split('/')[-1]
        identity = name.get_text(strip=True), role.get_text(strip=True).lower()
        if not identity[0] or identity[1] not in ('tank', 'damage', 'support') or slug in roster:
            raise ValueError(f'Invalid roster entry: {slug}')
        roster[slug] = identity
    if not roster:
        raise ValueError('Missing hero roster')
    return roster


def validate_roster(roster, configured):
    """Ensure every configured hero is present with the expected role."""
    missing = sorted(set(configured) - set(roster))
    if missing:
        raise ValueError(f'Source roster missing configured heroes: {missing}')
    for slug, hero in configured.items():
        expected_role = hero.get('role_source')
        if expected_role and roster[slug][1] != expected_role:
            raise ValueError(
                f"Role mismatch for configured hero {slug}: "
                f"source {roster[slug][1]!r}, config {expected_role!r}"
            )


def source_date(page):
    source = page.find(string=re.compile(r'Source:\s*Counterwatch community stats', re.I))
    match = re.search(r'all ranks,\s*updated (\w+) (\d+), (\d{4})', source or '', re.I)
    if not match:
        raise ValueError('Missing all-ranks source date')
    month, day, year = match.groups()
    stamp = datetime.strptime(f'{month[:3]} {day} {year}', '%b %d %Y').date().isoformat()
    for script in page.select('script[type="application/ld+json"]'):
        data = json.loads(script.string)
        for item in data if isinstance(data, list) else data.get('@graph', [data]):
            if item.get('@type') == 'Article' and item.get('dateModified', '')[:10] != stamp:
                raise ValueError('Inconsistent article and source dates')
    return stamp


def parse_page(page, target, roster):
    active = page.select('[aria-current="page"]')
    if not any(re.match(r'5V5\b', el.get_text(' ', strip=True), re.I) for el in active):
        raise ValueError(f'{target}: expected 5V5')
    stamp = source_date(page)
    sections = page.select('section[id$="-counters"]')
    if not sections:
        raise ValueError(f'{target}: missing counter sections')
    rows = []
    for section in sections:
        role = section['id'].removesuffix('-counters')
        for li in section.select('ol > li'):
            link = li.select_one('a[href^="/stats/overwatch/heroes/"]')
            score = li.select_one('span.text-lg.font-semibold')
            name = li.select_one('span.text-white.font-medium')
            info = li.select_one('abbr[title]')
            if not all((link, score, name, info)):
                raise ValueError(f'{target}: incomplete counter row')
            slug = link['href'].rstrip('/').split('/')[-1]
            if roster.get(slug) != (name.get_text(strip=True), role):
                raise ValueError(f'{target}: inconsistent identity for {slug}')
            support = re.match(r'(.+?) confidence: ([\d,]+) players?\b', info['title'])
            if not support or support[1] not in CONFIDENCE_LEVELS:
                raise ValueError(f'{target}/{slug}: unexpected confidence: {info["title"]}')
            players = int(support[2].replace(',', ''))
            if players < 1:
                raise ValueError(f'{target}/{slug}: invalid player count: {info["title"]}')
            try:
                value = float(score.get_text(strip=True).replace('−', '-').replace('±', ''))
            except ValueError as error:
                raise ValueError(f'{target}/{slug}: invalid score') from error
            if not math.isfinite(value):
                raise ValueError(f'{target}/{slug}: invalid score')
            tag = li.find('span', class_='border-border/60')
            rows.append(dict(target_slug=target, hero_slug=slug,
                             score=value,
                             tag=(tag.get_text(strip=True) or None) if tag else None,
                             confidence=support[1], confidence_player_count=players))
    listed = {row['hero_slug'] for row in rows}
    if target in listed or len(listed) != len(rows):
        raise ValueError(f'{target}: invalid or duplicated opponent')
    missing = roster.keys() - listed - {target}
    if missing:
        raise CoverageError(f'{target}: missing opponents {sorted(missing)}')
    return stamp, rows


def collect(archive=None, force=False):
    from monitoring import configured_heroes

    probe = None
    slug = None
    if archive and not force:
        slug = archive['heroes'][0]
        probe = fetch('counters/' + slug)
        if source_date(probe) == archive['date']:
            return None

    configured = configured_heroes()
    roster = roster_from(fetch('heroes'))
    validate_roster(roster, configured)

    def read_hero(hero):
        page = probe if probe is not None and hero == slug else fetch('counters/' + hero)
        return parse_page(page, hero, roster)

    dates, rows = set(), []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for stamp, page_rows in pool.map(read_hero, roster):
            dates.add(stamp)
            rows.extend(page_rows)
    if len(dates) != 1:
        raise ValueError(f'Mixed source dates: {sorted(dates)}')
    return dates.pop(), list(roster), rows
