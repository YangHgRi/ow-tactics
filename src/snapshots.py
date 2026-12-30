"""Archive each unordered pair once, keeping both source observations."""
import json
import math
from datetime import date, datetime
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'counters'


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
    snapshot = dict(date=day, collected_at=collected, mode='5V5', rank='all',
                    heroes=heroes, matchups=pairs)
    validate(snapshot)
    return snapshot


def validate(snapshot):
    day = date.fromisoformat(snapshot['date'])
    timestamp = datetime.fromisoformat(snapshot['collected_at'])
    if timestamp.tzinfo is None or day > timestamp.date() or day.isoformat() != snapshot['date']:
        raise ValueError('Invalid snapshot dates')
    if (snapshot['mode'], snapshot['rank']) != ('5V5', 'all'):
        raise ValueError('Expected 5V5, all ranks')
    heroes = snapshot['heroes']
    if len(heroes) < 2 or heroes != sorted(set(heroes)):
        raise ValueError('Invalid roster')
    for expected, pair in zip(combinations(heroes, 2), snapshot['matchups'], strict=True):
        if expected != (pair['a'], pair['b']) or not math.isfinite(pair['score']):
            raise ValueError(f'Invalid matchup: {expected}')
        for key in ('a_vs_b', 'b_vs_a'):
            side = pair[key]
            if side['confidence'] not in ('Limited', 'Good', 'High', 'Very high'):
                raise ValueError(f'Invalid confidence: {expected}')
            if not isinstance(side['signal'], (str, type(None))) or not isinstance(side['players'], int) or side['players'] < 1:
                raise ValueError(f'Invalid observation: {expected}')


def load(path):
    snapshot = json.loads(path.read_text(encoding='utf-8'))
    validate(snapshot)
    if path.stem != snapshot['date']:
        raise ValueError('Filename does not match source date')
    return snapshot


def latest():
    return max(DATA.glob('????/??/????-??-??.json'), default=None)


def save(snapshot):
    day = snapshot['date']
    path = DATA / day[:4] / day[5:7] / f'{day}.json'
    if path.exists():
        previous = load(path)
        if previous['matchups'] == snapshot['matchups']:
            return path
    path.parent.mkdir(parents=True, exist_ok=True)
    # One line per pair keeps daily archives compact and corrections reviewable.
    header = {k: v for k, v in snapshot.items() if k != 'matchups'}
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8', newline='\n') as out:
        out.write(json.dumps(header, indent=2)[:-2] + ',\n  "matchups": [\n')
        for i, pair in enumerate(snapshot['matchups']):
            if i:
                out.write(',\n')
            out.write('    ' + json.dumps(pair, ensure_ascii=False, allow_nan=False))
        out.write('\n  ]\n}\n')
    tmp.replace(path)
    return path
