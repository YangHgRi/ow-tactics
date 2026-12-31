"""Build the static CounterWatch reference page from a normalized snapshot."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote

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
    source_date = snapshot["date"]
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
    }
    return {
        "meta": meta,
        "snapshot": snapshot,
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


def _icon(brand: str, *, inset: int, radius: int) -> str:
    size = 32 - 2 * inset
    mark = brand.replace("<svg ", f'<svg x="{inset}" y="{inset}" width="{size}" height="{size}" ', 1)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        f'<rect width="32" height="32" rx="{radius}" fill="#ffce00"/>'
        f'{mark}</svg>'
    )


def write_pwa_assets(directory: Path) -> str:
    """Build the manifest and offline cache from the same versioned icon URLs."""
    from resvg_py import svg_to_bytes

    brand = (ASSETS_DIR / "brand.svg").read_text(encoding="utf-8")
    manifest = json.loads((SRC_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
    urls = {}
    for icon in manifest["icons"]:
        name = icon["src"]
        size = int(icon["sizes"].split("x")[0])
        maskable = icon.get("purpose") == "maskable"
        svg = _icon(brand, inset=5 if maskable else 3, radius=0 if maskable else 5)
        png = svg_to_bytes(svg_string=svg, width=size, height=size, skip_system_fonts=True)
        digest = hashlib.sha256(png).hexdigest()[:12]
        url = f"{Path(name).stem}.{digest}.png"
        (directory / url).write_bytes(png)
        urls[name] = icon["src"] = url

    (directory / "manifest.webmanifest").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    worker = (SRC_DIR / "sw.js").read_text(encoding="utf-8")
    worker = worker.replace("__ICON_URLS__", json.dumps(list(urls.values())))
    (directory / "sw.js").write_text(worker, encoding="utf-8")
    return urls["icon-192.png"]


def render(snapshot: dict, dates: list[str]) -> str:
    """Return the complete self-contained HTML page for the given snapshot."""
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        raise ValueError(f"template missing {PLACEHOLDER} placeholder")
    brand = (ASSETS_DIR / "brand.svg").read_text(encoding="utf-8")
    template = template.replace("__BRAND__", brand)
    template = template.replace("__FAVICON__", quote(_icon(brand, inset=2, radius=5)))
    template = template.replace("__STYLES_CSS__", (SRC_DIR / "styles.css").read_text(encoding="utf-8"))
    for component in ("calendar", "sheet"):
        for ext in ("css", "html", "js"):
            token = f"__{component.upper()}_{ext.upper()}__"
            content = (SRC_DIR / f"{component}.{ext}").read_text(encoding="utf-8")
            template = template.replace(token, content)
    for script in ("navigation", "offline", "roster", "matchups", "app"):
        template = template.replace(f"__{script.upper()}_JS__", (SRC_DIR / f"{script}.js").read_text(encoding="utf-8"))
    payload = _build_data(snapshot)
    payload["dates"] = dates
    return template.replace(PLACEHOLDER, _serialize_data(payload), 1)
