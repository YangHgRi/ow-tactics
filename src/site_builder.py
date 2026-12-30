"""Build the static CounterWatch reference page from a normalized snapshot."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SRC_DIR.parent
ASSETS_DIR = PROJECT_DIR / "assets"
TEMPLATE_PATH = SRC_DIR / "template.html"
HEROES_PATH = ASSETS_DIR / "heroes.json"
PORTRAITS_PATH = ASSETS_DIR / "portraits.json"

PLACEHOLDER = "__COUNTERWATCH_DATA__"
MIN_EXCLUSIVE_SCORE = 1.0
WINDOW_WEEKS = 26
SOURCE_URL = "https://www.counterwatch.gg/stats/overwatch/counters"

ROLE_CODES = {"Tank": "T", "Damage": "C", "Support": "S"}
CONFIDENCE_LEVELS = ["Limited", "Good", "High", "Very high"]
CONFIDENCE_SHORT = {"Limited": "L", "Good": "G", "High": "H", "Very high": "VH"}
SIGNAL_LABELS = {
    "Wins the 1v1": "单挑",
    "Wins teamfights": "团战",
    "Wins 1v1s and teamfights": "混合",
    "Team pressure": "团战",
    "Mixed threat": "混合",
}
SIGNAL_NONE_LABEL = "无"


def _slug_candidates(en: str) -> list[str]:
    ascii_text = unicodedata.normalize("NFKD", en).encode("ascii", "ignore").decode("ascii")
    ascii_text = ascii_text.replace(":", "").replace(".", "").replace("'", "").replace("\u2019", "")
    base = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    if not base:
        return []
    candidates = [base]
    compact = base.replace("-", "")
    if compact and compact != base:
        candidates.append(compact)
    return candidates


def _resolve_slug(en: str, portraits: dict[str, str]) -> str | None:
    for candidate in _slug_candidates(en):
        if candidate in portraits:
            return candidate
    return None


def _load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _norm_text(value: str) -> str:
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii").casefold()


def _build_data(snapshot: dict) -> dict:
    roster = _load_json(HEROES_PATH)
    portraits = _load_json(PORTRAITS_PATH)

    allowed_slugs = set(snapshot["heroes"])

    roles_payload: list[dict] = []
    heroes_payload: dict[str, dict] = {}

    for role in roster:
        role_code = ROLE_CODES.get(role.get("en"))
        if not role_code:
            continue
        subroles_payload = []
        role_heroes = []
        for subrole in role.get("subroles", []):
            subroles_payload.append({"zh": subrole.get("zh", ""), "en": subrole.get("en", "")})
            for hero in subrole.get("heroes", []):
                en = hero.get("en") or ""
                zh = hero.get("zh") or ""
                slug = _resolve_slug(en, portraits)
                if not zh or slug not in allowed_slugs or not portraits.get(slug) or not subrole.get("zh"):
                    continue
                allowed_slugs.remove(slug)
                role_heroes.append(
                    {
                        "slug": slug,
                        "en": en,
                        "zh": zh,
                        "role": role_code,
                        "role_zh": role.get("zh", ""),
                        "subrole_zh": subrole.get("zh", ""),
                        "portrait": portraits[slug],
                        "countered": {"T": [], "C": [], "S": []},
                        "counterer": {"T": [], "C": [], "S": []},
                    }
                )
        role_heroes.sort(key=lambda item: (_norm_text(item["en"]), item["en"]))
        if not role_heroes:
            continue
        for item in role_heroes:
            heroes_payload[item["slug"]] = item
        roles_payload.append(
            {
                "code": role_code,
                "zh": role.get("zh", ""),
                "en": role.get("en", ""),
                "subroles": subroles_payload,
                "hero_slugs": [item["slug"] for item in role_heroes],
            }
        )

    if not heroes_payload:
        raise ValueError("No displayable heroes")
    edge_count = 0
    for matchup in snapshot["matchups"]:
        a, b = matchup["a"], matchup["b"]
        score = matchup["score"]
        if abs(score) <= MIN_EXCLUSIVE_SCORE or a not in heroes_payload or b not in heroes_payload:
            continue
        if score < 0:
            a, b = b, a
        side = matchup["a_vs_b" if score > 0 else "b_vs_a"]
        counterer, target = heroes_payload[a], heroes_payload[b]
        for hero, direction, other in ((target, "countered", counterer), (counterer, "counterer", target)):
            hero[direction][other["role"]].append({
                "slug": other["slug"], "zh": other["zh"], "en": other["en"],
                "score": abs(score), "players": side["players"],
                "signal": SIGNAL_LABELS.get(side["signal"], side["signal"]),
                "confidence": side["confidence"],
                "confidence_short": CONFIDENCE_SHORT[side["confidence"]],
            })
        edge_count += 1

    def entry_sort_key(entry: dict):
        return (-entry["score"], _norm_text(entry["en"]), entry["en"])

    for hero in heroes_payload.values():
        for direction in ("countered", "counterer"):
            for code in ("T", "C", "S"):
                hero[direction][code].sort(key=entry_sort_key)

    source_date = snapshot.get("date") or ""
    meta = {
        "title": "英雄克制速查",
        "snapshot_date": source_date,
        "source_date": source_date,
        "collected_at": snapshot.get("collected_at") or "",
        "mode": snapshot.get("mode") or "5V5",
        "rank": snapshot.get("rank") or "all",
        "rank_scope": "全分段",
        "window_weeks": WINDOW_WEEKS,
        "source_url": SOURCE_URL,
        "hero_count": len(heroes_payload),
        "edge_count": edge_count,
    }
    return {
        "meta": meta,
        "config": {
            "min_exclusive_score": MIN_EXCLUSIVE_SCORE,
            "labels": {"countered": "严父", "counterer": "孝子"},
            "signal_labels": SIGNAL_LABELS,
            "signal_none_label": SIGNAL_NONE_LABEL,
            "confidence_levels": CONFIDENCE_LEVELS,
            "confidence_short_labels": CONFIDENCE_SHORT,
            "sort_heroes_by": "english_name",
        },
        "roles": roles_payload,
        "heroes": heroes_payload,
    }


def _serialize_data(data: dict) -> str:
    return (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def render(snapshot: dict) -> str:
    """Return the complete self-contained HTML page for the given snapshot."""
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        raise ValueError(f"template missing {PLACEHOLDER} placeholder")
    payload = _build_data(snapshot)
    return template.replace(PLACEHOLDER, _serialize_data(payload), 1)
