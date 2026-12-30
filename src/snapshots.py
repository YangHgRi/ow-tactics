"""Archive each unordered pair once, keeping both source observations."""
import json
import math
from datetime import date, datetime
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'counters'
SNAPSHOT_VERSION = 2
CONFIDENCE_LEVELS = ('Limited', 'Good', 'High', 'Very high')


def observation(row):
    return {'signal': row['tag'], 'confidence': row['confidence'],
            'players': row['confidence_player_count']}


def pack(day, collected, heroes, rows):
    heroes = sorted(heroes)
    lookup = {(r['hero_slug'], r['target_slug']): r for r in rows}
    if len(lookup) != len(rows):
        raise ValueError('Duplicate directed observation')
    pairs = []
    for a, b in combinations(heroes, 2):
        if (a, b) not in lookup or (b, a) not in lookup:
            raise ValueError(f'Incomplete source coverage: {a} / {b}')
        left, right = lookup[a, b], lookup[b, a]
        if left['score'] != -right['score']:
            raise ValueError(f'Inconsistent scores: {a} / {b}')
        pairs.append(dict(a=a, b=b, score=left['score'],
                          a_vs_b=observation(left), b_vs_a=observation(right)))
    if len(lookup) != 2 * len(pairs):
        raise ValueError('Unexpected directed observations outside roster')
    snapshot = dict(version=SNAPSHOT_VERSION, date=day, collected_at=collected,
                    mode='5V5', rank='all', heroes=heroes, matchups=pairs)
    validate(snapshot)
    return snapshot


def validate(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError('Snapshot must be an object')
    version = snapshot.get('version', 1)
    if type(version) is not int or not 1 <= version <= SNAPSHOT_VERSION:
        raise ValueError(f'Unsupported snapshot version: {version!r}')
    day_text = snapshot.get('date')
    collected_text = snapshot.get('collected_at')
    if not isinstance(day_text, str) or not isinstance(collected_text, str):
        raise ValueError('Missing snapshot dates')
    day = date.fromisoformat(day_text)
    timestamp = datetime.fromisoformat(collected_text)
    if timestamp.tzinfo is None or day > timestamp.date() or day.isoformat() != day_text:
        raise ValueError('Invalid snapshot dates')
    if (snapshot.get('mode'), snapshot.get('rank')) != ('5V5', 'all'):
        raise ValueError('Expected 5V5, all ranks')
    heroes = snapshot.get('heroes')
    if (not isinstance(heroes, list) or len(heroes) < 2
            or not all(isinstance(h, str) and h for h in heroes)
            or heroes != sorted(set(heroes))):
        raise ValueError('Invalid roster')
    matchups = snapshot.get('matchups')
    if not isinstance(matchups, list):
        raise ValueError('Invalid matchups')
    for expected, pair in zip(combinations(heroes, 2), matchups, strict=True):
        if (not isinstance(pair, dict) or expected != (pair.get('a'), pair.get('b'))
                or type(pair.get('score')) not in (int, float)
                or not math.isfinite(pair['score'])):
            raise ValueError(f'Invalid matchup: {expected}')
        for key in ('a_vs_b', 'b_vs_a'):
            side = pair.get(key)
            if not isinstance(side, dict):
                raise ValueError(f'Invalid observation: {expected}')
            if side.get('confidence') not in CONFIDENCE_LEVELS:
                raise ValueError(f'Invalid confidence: {expected}')
            players = side.get('players')
            if (not isinstance(side.get('signal'), (str, type(None)))
                    or type(players) is not int or players < 1):
                raise ValueError(f'Invalid observation: {expected}')


def load(path):
    snapshot = json.loads(path.read_text(encoding='utf-8'))
    validate(snapshot)
    if path.stem != snapshot['date']:
        raise ValueError('Filename does not match source date')
    return snapshot


def latest():
    return max(DATA.glob('????/??/????-??-??.json'), default=None)


def path_for(day):
    return DATA / day[:4] / day[5:7] / f'{day}.json'


def save_with_status(snapshot):
    validate(snapshot)
    day = snapshot['date']
    path = path_for(day)
    if path.exists():
        previous = load(path)
        if previous['matchups'] == snapshot['matchups']:
            return path, False
    path.parent.mkdir(parents=True, exist_ok=True)
    # One line per pair keeps daily archives compact and corrections reviewable.
    header = {k: v for k, v in snapshot.items() if k != 'matchups'}
    tmp = path.with_suffix('.tmp')
    try:
        with tmp.open('w', encoding='utf-8', newline='\n') as out:
            out.write(json.dumps(header, indent=2)[:-2] + ',\n  "matchups": [\n')
            for i, pair in enumerate(snapshot['matchups']):
                if i:
                    out.write(',\n')
                out.write('    ' + json.dumps(pair, ensure_ascii=False, allow_nan=False))
            out.write('\n  ]\n}\n')
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path, True


def save(snapshot):
    path, _ = save_with_status(snapshot)
    return path
