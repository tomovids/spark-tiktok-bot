"""Pokémon TCG card data and prices from TCGdex (https://tcgdex.dev): free, no key.

Every card of the Scarlet & Violet and Mega Evolution eras is cached in data/cards/<set>.json. A set's
prices are refreshed when they are older than PRICE_MAX_AGE_H, so every post uses today's prices.
Prices: TCGplayer market price in US dollars (the number collectors quote), and the Cardmarket 1-, 7-
and 30-day sale averages (euros) for the trend: the percentage change doesn't depend on the currency.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://api.tcgdex.net/v2/en"
ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cards"
SERIES = ["sv", "me"]                      # Scarlet & Violet, Mega Evolution
SKIP_SETS = {"sve", "mee", "mfb", "svp", "mep"}      # energies, starter decks, promos
PRICE_MAX_AGE_H = 20
UA = {"User-Agent": "spark-slide-bot/1.0"}


@dataclass
class Card:
    id: str
    name: str
    number: str             # "117"
    set_id: str
    set_name: str
    set_total: int          # the printed total ("117/084" style uses the official count)
    rarity: str
    illustrator: str
    dex: list[int]
    category: str
    image: str              # base URL; + "/high.png"
    release: str            # the set's release date
    price: float | None     # TCGplayer market, USD (the highest variant)
    variant: str            # which TCGplayer variant the price is for
    low: float | None
    cm_avg1: float | None
    cm_avg7: float | None
    cm_avg30: float | None
    types: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    @property
    def code(self) -> str:
        return f"{self.number}/{self.set_total:03d}"

    @property
    def trend30(self) -> float | None:
        """% change: the last 7 days' average sale vs the last 30 days' (Cardmarket)."""
        if self.cm_avg7 and self.cm_avg30 and self.cm_avg30 > 0:
            return (self.cm_avg7 / self.cm_avg30 - 1) * 100
        return None

    @property
    def secret(self) -> bool:
        try:
            return int(self.number) > self.set_total
        except ValueError:
            return False

    def image_url(self, quality: str = "high") -> str:
        return f"{self.image}/{quality}.png"


def _get(path: str, tries: int = 4):
    for attempt in range(tries):
        try:
            r = requests.get(API + path, timeout=30, headers=UA)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"TCGdex didn't answer {path}")


def _best_price(pricing: dict | None) -> tuple[float | None, str, float | None]:
    tp = (pricing or {}).get("tcgplayer") or {}
    best = (None, "", None)
    for variant, v in tp.items():
        if not isinstance(v, dict):
            continue
        mp = v.get("marketPrice") or v.get("midPrice")
        if mp and (best[0] is None or mp > best[0]):
            best = (float(mp), variant, v.get("lowPrice"))
    return best


def _card(d: dict, release: str) -> Card:
    price, variant, low = _best_price(d.get("pricing"))
    cm = (d.get("pricing") or {}).get("cardmarket") or {}
    s = d.get("set") or {}
    return Card(id=d["id"], name=d["name"], number=d.get("localId", ""), set_id=s.get("id", ""),
                set_name=s.get("name", ""), set_total=(s.get("cardCount") or {}).get("official") or 0,
                rarity=d.get("rarity") or "", illustrator=d.get("illustrator") or "",
                dex=d.get("dexId") or [], category=d.get("category") or "", image=d.get("image") or "",
                release=release, price=price, variant=variant, low=low,
                cm_avg1=cm.get("avg1"), cm_avg7=cm.get("avg7"), cm_avg30=cm.get("avg30"),
                types=d.get("types") or [])


def sets() -> list[dict]:
    """Every main set of the two eras, oldest first: {id, name, release, logo}."""
    out = []
    for serie in SERIES:
        for s in (_get(f"/series/{serie}") or {}).get("sets", []):
            if s["id"] in SKIP_SETS:
                continue
            out.append(s)
    return out


def _fresh(path: Path) -> bool:
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    age = datetime.now(timezone.utc) - datetime.fromisoformat(data["fetched_at"])
    return age.total_seconds() < PRICE_MAX_AGE_H * 3600


def fetch_set(set_id: str, force: bool = False, log=print) -> dict:
    path = CACHE / f"{set_id}.json"
    if not force and _fresh(path):
        return json.loads(path.read_text(encoding="utf-8"))
    info = _get(f"/sets/{set_id}")
    if not info:
        raise RuntimeError(f"No set {set_id} on TCGdex")
    ids = [c["id"] for c in info.get("cards", [])]
    with ThreadPoolExecutor(8) as pool:
        details = [d for d in pool.map(lambda i: _get(f"/cards/{i}"), ids) if d]
    for d in details:                           # keep only what the slides use
        for k in ("attacks", "abilities", "weaknesses", "resistances", "description", "effect",
                  "variants_detailed", "boosters", "evolveFrom", "item", "trainerType", "energyType"):
            d.pop(k, None)
    data = {"id": set_id, "name": info["name"], "release": info.get("releaseDate", ""),
            "logo": info.get("logo"), "official": (info.get("cardCount") or {}).get("official"),
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cards": details}
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    log(f"  {info['name']}: {len(details)} cards, prices of {data['fetched_at'][:10]}")
    return data


def load_set(set_id: str, refresh: bool = True, log=print) -> tuple[dict, list[Card]]:
    data = fetch_set(set_id, log=log) if refresh else json.loads((CACHE / f"{set_id}.json").read_text("utf-8"))
    return data, [_card(d, data["release"]) for d in data["cards"]]


def all_cards(refresh: bool = True, log=print) -> list[Card]:
    out = []
    for s in sets():
        try:
            out += load_set(s["id"], refresh, log)[1]
        except (RuntimeError, FileNotFoundError) as e:
            log(f"  skipping {s['name']}: {e}")
    return out


def today_label() -> str:
    """"December 7, 2026": the date the prices are from."""
    return datetime.now(timezone.utc).strftime("%B %d, %Y").replace(" 0", " ")
