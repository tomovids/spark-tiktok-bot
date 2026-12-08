"""The post formats, modelled on the best performing Pokémon TCG slideshows (Dec 2026 research):

- top20:  "Top 20 most expensive <set> cards (<month>)": countdown #20 to #1, a recap grid, the promo.
          (CardSheet's countdowns got 98K-110K views.)
- binder: "9 binder page ideas for every budget": themed 3x3 pages, each with its total price, from
          budget to grail. (CardSheet's biggest hits: 87K-213K.)
- watch:  "Cards to watch": the cards whose sales are climbing fastest right now, with the numbers.
          (Bindra's "5 singles to invest in" got 261K; with raw prices only, the hook is momentum.)

Investor / market formats (second round of research, Dec 8 2026; likes on the best examples):
- snapshot:   the 15 most valuable cards in each of the newest sets, one set per slide (88.9K)
- dip:        the cards falling fastest: "buy the dip?" (11K, 5K, 4.5K)
- cheapsir:   Special Illustration Rares from the newest sets under a price cap (9.9K, 5.4K)
- overlooked: "don't bulk these": valuable regular rarities (39.5K, 24.6K, 23.9K)
- newset:     price check on a set released in the last 100 days, weeks after release
- sets:       the newest sets ranked by what their top cards are worth (10.3K)

Every post ends with the Spark promo. All prices are today's. The mix follows each format's
results on the account (stats.py).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timezone

from PIL import Image

from . import render as R
from . import slides as S
from . import tcg
from .tcg import Card

ART = {"illustration rare", "special illustration rare", "hyper rare", "ultra rare", "shiny rare",
       "shiny ultra rare", "mega hyper rare", "mega attack rare", "black white rare", "pikachu rare"}
BIG = {"special illustration rare", "hyper rare", "mega hyper rare", "black white rare"}


@dataclass
class Post:
    format: str
    title: str                   # the hook on the cover (also the TikTok post title)
    caption: str
    slides: list[Image.Image]
    meta: dict = field(default_factory=dict)


def _month() -> str:
    return datetime.now(timezone.utc).strftime("%B %Y")


def _tags(*extra: str) -> str:
    return " ".join(["#pokemon", "#pokemoncards", "#pokemontcg", *extra, "#spark"])


def _ok(c: Card) -> bool:
    return bool(c.price) and bool(c.image)


def _promo(cfg: dict, cards: list[Card]) -> Image.Image:
    p = cfg["promo"]
    return S.promo(p["lines"], p["features"], p["cta"], cards)


def _avoid(recent: list[str]) -> set[str]:
    """Card ids shown in the last two weeks."""
    return {k[5:] for k in recent if k.startswith("card:")}


def _posts_since(recent: list[str], key: str) -> int:
    """How many posts ago a post with this key was sent (a big number if never)."""
    idx = max((i for i, k in enumerate(recent) if k == key), default=None)
    return 10 ** 6 if idx is None else sum(1 for k in recent[idx:] if k.startswith("title:"))


def _rest(recent: list[str], key: str, posts: int, what: str) -> None:
    """Slow-changing formats rest between posts (at two posts a day, 20 posts = 10 days)."""
    since = _posts_since(recent, key)
    if since < posts:
        raise RuntimeError(f"{what} ran {since} posts ago (it rests {posts})")


def _hook(rng: random.Random, recent: list[str], options: list[str]) -> str:
    """A title for the post, never one of the last 12 titles the account got."""
    used = [k[6:] for k in recent if k.startswith("title:")][-12:]
    fresh = [o for o in options if o not in used]
    return rng.choice(fresh or options)


def _tag(s: str) -> str:
    return "#" + "".join(ch for ch in s.lower() if ch.isalnum())


# ---- top 20 -------------------------------------------------------------------------------------

def top20(cfg: dict, rng: random.Random, recent: list[str], log=print, set_id: str | None = None,
          skip: frozenset = frozenset()) -> Post:
    """The set: the newest sets most often (people search what they're opening now), never one used
    in the last few top-20 posts, nor one in `skip` (a card in its top 20 has no picture yet)."""
    all_sets = tcg.sets()
    set_id_given = set_id is not None
    if set_id is None:
        ranked = [k for k in recent if k.startswith("top20:")]
        newest = [s for s in all_sets[-14:] if s["id"] not in skip]
        pool = [s for s in newest if f"top20:{s['id']}" not in ranked[-10:]]    # not in the last 10 top-20s
        if not pool:            # everything was ranked lately: the one ranked longest ago
            pool = sorted(newest, key=lambda s: max((i for i, k in enumerate(ranked) if k == f"top20:{s['id']}"),
                                                    default=-1))[:1]
        if not pool:
            raise RuntimeError("no set left to rank")
        weights = [1 + i for i in range(len(pool))]                     # newer = more likely
        set_id = rng.choices([s["id"] for s in pool], weights)[0]
    data, cards = tcg.load_set(set_id, log=log)
    top = sorted([c for c in cards if _ok(c)], key=lambda c: -c.price)[:20]
    problem = f"only {len(top)} priced cards" if len(top) < 20 else ""
    if not problem:
        missing = [c.name for c in top if not R.has_image(c)]
        if missing:     # leaving a card out would make the ranking wrong
            problem = f"no picture yet for {', '.join(missing)}"
    if problem:
        if set_id_given:
            raise RuntimeError(f"{data['name']}: {problem}")
        log(f"  {data['name']}: {problem}; trying another set")
        return top20(cfg, rng, recent, log, skip=skip | {set_id})
    date, n = tcg.today_label(), len(top) + 3
    out = [S.cover(top[0], top[:3], "TOP 20", "MOST EXPENSIVE", data["name"],
                   f"CARDS · {_month().upper()}", logo_card=top[0])]
    for i, card in enumerate(reversed(top)):
        rank = 20 - i
        out.append(S.ranked_card(card, rank, i + 2, n, date))
    total = sum(c.price for c in top)
    out.append(S.grid(top, 5, "THE FULL TOP 20", f"{data['name']} · ranked by market price",
                      f"ALL 20: {R.money(total)}", n - 1, n, date, art=top[0], ranks=True))
    out.append(_promo(cfg, top))
    name = data["name"]
    hook = _hook(rng, recent, [f"Top 20 most expensive {name} cards ({_month()})",
                               f"The 20 most valuable {name} cards right now",
                               f"{name}: the 20 cards worth the most ({_month()})",
                               f"Ranking the 20 most expensive {name} cards",
                               f"{name}'s 20 priciest cards, ranked"])
    caption = (f"The 20 most expensive {data['name']} cards right now, with today's market prices. "
               f"#1 is {top[0].name} at {R.money(top[0].price)}. Which one have you pulled? 👀\n\n"
               + _tags(_tag(data["name"]), "#pokemoncollector"))
    return Post("top20", hook, caption, out, {"key": f"top20:{set_id}", "set": set_id,
                                               "cards": [c.id for c in top]})


# ---- binder pages -----------------------------------------------------------------------------

DEX_THEMES = [
    ("KANTO STARTER SQUAD", "Bulbasaur, Charmander & Squirtle lines", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
    ("EEVEE & ITS EVOLUTIONS", "every Eeveelution on one page", [133, 134, 135, 136, 196, 197, 470, 471, 700]),
    ("THE GHOST GANG", "Gastly, Haunter, Gengar & friends", [92, 93, 94, 200, 429, 353, 354, 355, 356, 477, 778, 887]),
    ("PIKACHU PARTY", "nine of the best Pikachu cards", [25]),
    ("CHARIZARD CORNER", "the Charizard line at its best", [4, 5, 6]),
    ("LEGENDARY BIRDS", "Articuno, Zapdos, Moltres & more", [144, 145, 146, 249, 250, 384, 16, 17, 18]),
    ("DRAGON'S DEN", "Dragonite, Garchomp, Rayquaza & co", [147, 148, 149, 443, 444, 445, 384, 373, 635, 706, 887, 998]),
    ("MEW & MEWTWO", "the original psychic legends", [150, 151]),
    ("PALDEA PALS", "Sprigatito, Fuecoco, Quaxly & their lines", [906, 907, 908, 909, 910, 911, 912, 913, 914]),
    ("CUTE OVERLOAD", "the cosiest cards in the hobby", [39, 35, 36, 173, 174, 175, 440, 113, 242, 700, 531, 1, 25, 133]),
    ("JOHTO JOURNEY", "Chikorita, Cyndaquil, Totodile & lines", [152, 153, 154, 155, 156, 157, 158, 159, 160]),
    ("SNORLAX & SLEEPY HEADS", "the laziest Pokémon on cards", [143, 446, 79, 80, 199, 52, 53, 174]),
    ("HOENN STARTERS", "Treecko, Torchic, Mudkip & their lines", [252, 253, 254, 255, 256, 257, 258, 259, 260]),
    ("SINNOH STARTERS", "Turtwig, Chimchar, Piplup & their lines", [387, 388, 389, 390, 391, 392, 393, 394, 395]),
    ("UNOVA & KALOS STARTERS", "Snivy to Greninja", [495, 496, 497, 498, 499, 500, 501, 502, 503,
                                                     650, 651, 652, 653, 654, 655, 656, 657, 658]),
    ("ALOLA & GALAR STARTERS", "Rowlet to Cinderace", [722, 723, 724, 725, 726, 727, 728, 729, 730,
                                                       810, 811, 812, 813, 814, 815, 816, 817, 818]),
    ("PSEUDO-LEGENDARIES", "Tyranitar, Salamence, Metagross & co",
     [147, 148, 149, 246, 247, 248, 371, 372, 373, 374, 375, 376, 443, 444, 445, 633, 634, 635,
      704, 705, 706, 782, 783, 784, 885, 886, 887, 996, 997, 998]),
    ("LEGENDARY BEASTS & TRIOS", "Raikou, Entei, Suicune & more",
     [243, 244, 245, 382, 383, 384, 638, 639, 640, 641, 642, 645]),
    ("LUCARIO & FIGHTERS", "Lucario, Machamp, Hitmonlee & friends",
     [447, 448, 66, 67, 68, 106, 107, 237, 532, 533, 534, 619, 620, 701]),
    ("GARDEVOIR & PSYCHIC GRACE", "Ralts, Gardevoir, Gallade & co", [280, 281, 282, 475, 576, 858, 655]),
    ("FOSSIL MUSEUM", "Aerodactyl, Kabutops, Tyrantrum & more",
     [138, 139, 140, 141, 142, 345, 346, 347, 348, 408, 409, 410, 411, 564, 565, 566, 567, 696, 697, 698, 699]),
    ("SEA GIANTS", "Gyarados, Lapras, Milotic & ocean legends",
     [129, 130, 131, 349, 350, 382, 223, 224, 226, 458, 456, 457, 170, 171, 320, 321]),
]
TYPE_THEMES = [("Water", "OCEAN PAGE", "all-Water art cards"), ("Fire", "FIRE PAGE", "all-Fire art cards"),
               ("Grass", "FOREST PAGE", "all-Grass art cards"), ("Psychic", "PSYCHIC PAGE", "all-Psychic art cards"),
               ("Darkness", "DARK PAGE", "all-Darkness art cards"), ("Lightning", "ELECTRIC PAGE", "all-Lightning art cards")]


def _pick9(cards: list[Card], rng: random.Random, budget: bool, used: set[str] = frozenset(),
           avoid: set[str] = frozenset()) -> list[Card] | None:
    """Nine art cards, one per Pokémon: drawn at random from the cheapest versions for a budget page,
    or from the best (priciest) for a grail page, so a theme looks different every time it returns.
    Never a card from another page of the post; cards shown in the last two weeks only if needed."""
    pool = [c for c in cards if _ok(c) and c.rarity.lower() in ART and c.id not in used]
    pool.sort(key=lambda c: (c.price if budget else -c.price))

    fresh = [c for c in pool if c.id not in avoid]
    pick: list[Card] = []
    for cands in (fresh, pool):                  # fresh cards first, recent ones only to fill the page
        if len(pick) == 9:
            break
        names = {c.name for c in pick}
        best: dict[str, Card] = {}
        for c in cands:                          # the cheapest / priciest version of each Pokémon
            if c.name not in names:
                best.setdefault(c.name, c)
        options = list(best.values())[:30]      # among the 30 cheapest / priciest Pokémon
        rng.shuffle(options)
        pick += [c for c in options if R.has_image(c)][:9 - len(pick)]
    if len(pick) < 9:                            # a one-Pokémon page (Pikachu, Charizard): more versions
        more = [c for c in fresh[:40] + pool[:40] if c not in pick]
        rng.shuffle(more)
        for c in more:
            if len(pick) == 9:
                break
            if c not in pick and R.has_image(c):
                pick.append(c)
    return sorted(pick, key=lambda c: -c.price) if len(pick) == 9 else None


def _pages(cards: list[Card], rng: random.Random) -> list[tuple[str, str, list[Card]]]:
    """Every binder theme, shuffled."""
    pages = []
    for title, sub, dex in DEX_THEMES:
        pages.append((title, sub, [c for c in cards if set(c.dex) & set(dex)]))
    for t, title, sub in TYPE_THEMES:
        pages.append((title, sub, [c for c in cards if t in c.types]))
    art = [c for c in cards if c.rarity.lower() in {"illustration rare", "special illustration rare"}]
    by_artist: dict[str, list[Card]] = {}
    for c in art:
        by_artist.setdefault(c.illustrator, []).append(c)
    for artist, cs in by_artist.items():
        if artist and len(cs) >= 9:
            pages.append((f"ART BY {artist.upper()}", "nine illustrations by one artist", cs))
    pages.append(("GOLD RUSH", "the shiniest gold Hyper Rares", [c for c in cards if "hyper rare" in c.rarity.lower()]))
    trainers = [c for c in cards if c.category == "Trainer" and c.rarity.lower() == "special illustration rare"]
    pages.append(("TRAINER GALLERY", "full-art trainers that steal the show", trainers))
    rng.shuffle(pages)
    return pages


def binder(cfg: dict, rng: random.Random, recent: list[str], log=print) -> Post:
    cards = tcg.all_cards(log=log)
    pages, used, artists = [], set(), 0
    avoid = _avoid(recent)
    lately = [k for k in recent if k.startswith("binder:")][-54:]    # the pages of the last 6 binder posts
    themes = _pages(cards, rng)
    themes.sort(key=lambda t: f"binder:{t[0]}" in lately)               # fresh themes first (stable)
    for title, sub, pool in themes:
        if title.startswith("ART BY") and artists >= 2:       # keep the post varied
            continue
        budget = rng.random() < 0.5
        pick = _pick9(pool, rng, budget, used, avoid)
        if pick:
            used |= {c.id for c in pick}
            artists += title.startswith("ART BY")
            pages.append((title, sub + (" · budget build" if budget else " · grail build"), pick))
        if len(pages) == 9:
            break
    if len(pages) < 9:
        raise RuntimeError("not enough binder themes")
    pages.sort(key=lambda p: sum(c.price for c in p[2]))       # budget to grail, like the hit post
    date, n = tcg.today_label(), len(pages) + 2
    hero = max((c for p in pages for c in p[2]), key=lambda c: c.price)
    fan = [pages[-1][2][0], pages[len(pages) // 2][2][0], pages[0][2][0]]
    out = [S.cover(hero, [hero] + [c for c in fan if c is not hero][:2], "9 BINDER", "PAGE IDEAS",
                   "for every budget", f"FROM {R.money(sum(c.price for c in pages[0][2]))} "
                   f"TO {R.money(sum(c.price for c in pages[-1][2]))}")]
    for i, (title, sub, pick) in enumerate(pages):
        total = sum(c.price for c in pick)
        out.append(S.grid(pick, 3, title, sub, f"PAGE TOTAL: {R.money(total)}", i + 2, n, date,
                          art=max(pick, key=lambda c: c.price)))
    out.append(_promo(cfg, [hero, pages[0][2][0]]))
    lo, hi = R.money(sum(c.price for c in pages[0][2])), R.money(sum(c.price for c in pages[-1][2]))
    hook = _hook(rng, recent, ["9 Pokémon binder page ideas for every budget",
                               f"Pokémon binder pages from {lo} to {hi}",
                               "9 themed Pokémon binder pages (with today's prices)",
                               "Which Pokémon binder page would you build?",
                               "Pokémon binder ideas: budget to grail",
                               "9 binder pages every collector needs"])
    caption = ("9 themed binder pages with today's prices, from a "
               f"{R.money(sum(c.price for c in pages[0][2]))} budget page to a "
               f"{R.money(sum(c.price for c in pages[-1][2]))} grail page. Which one would you build? 📒\n\n"
               + _tags("#pokemonbinder", "#bindertour", "#pokemoncollection"))
    return Post("binder", hook, caption, out, {"key": "binder", "themes": [f"binder:{p[0]}" for p in pages],
                                                "cards": [c.id for p in pages for c in p[2]]})


# ---- cards to watch ----------------------------------------------------------------------------

def watch(cfg: dict, rng: random.Random, recent: list[str], log=print, n: int = 10) -> Post:
    """The art cards with the strongest recent climb (7-day average sale vs 30-day), worth at least
    $8 so it's real money, with enough sales to trust (both averages present)."""
    cards = tcg.all_cards(log=log)
    pool = [c for c in cards if _ok(c) and c.rarity.lower() in ART and c.price >= 8 and c.trend30 is not None
            and c.cm_avg30 and c.cm_avg30 >= 3 and c.cm_avg1]
    rising = sorted([c for c in pool if c.trend30 > 5], key=lambda c: -c.trend30)
    avoid = _avoid(recent)
    fresh = [c for c in rising if c.id not in avoid]
    if len({c.name for c in fresh}) >= 8:    # enough new climbers: leave out ones shown lately
        rising = fresh
    seen, pick = set(), []
    for c in rising:
        if c.name not in seen and R.has_image(c):
            pick.append(c)
            seen.add(c.name)
        if len(pick) == n:
            break
    if len(pick) < 5:
        raise RuntimeError("not enough rising cards today")
    n = len(pick)
    date, total = tcg.today_label(), n + 3
    out = [S.cover(pick[0], pick[:3], f"{n} CARDS", "CLIMBING FAST", "right now",
                   f"PRICES · {date.upper()}")]
    for i, card in enumerate(reversed(pick)):
        rank = n - i
        out.append(S.ranked_card(card, rank, i + 2, total, date, mode="mover"))
    out.append(S.grid(pick, 5 if n > 6 else 3, "THE WATCHLIST", "biggest 7-day climbs vs their 30-day average",
                      f"BIGGEST CLIMB: +{pick[0].trend30:.0f}%", total - 1, total, date, art=pick[0],
                      ranks=True))
    out.append(_promo(cfg, pick[:2]))
    hook = _hook(rng, recent, [f"{n} Pokémon cards climbing fast right now",
                               f"{n} Pokémon cards going up this week",
                               f"These {n} Pokémon cards are rising fast",
                               f"{n} Pokémon cards to watch this week",
                               f"The {n} fastest-climbing Pokémon cards right now"])
    caption = (f"These {n} cards' prices are climbing fastest this week, from real sales data. "
               f"{pick[0].name} is up {pick[0].trend30:.0f}%. Are you buying or holding? 📈 "
               "(Not financial advice.)\n\n" + _tags("#pokemoninvesting", "#pokemoncollector"))
    return Post("watch", hook, caption, out, {"key": "watch", "cards": [c.id for c in pick]})


# ---- investor & collector formats (Dec 2026 research, see README) --------------------------------

def _countdown(cfg: dict, cards: list[Card], cover: Image.Image, recap_title: str, recap_sub: str,
               recap_total: str, date: str, mode: str = "price") -> list[Image.Image]:
    """Cover, one slide per card from #n down to #1, a recap grid, the promo."""
    n = len(cards)
    total = n + 3
    out = [cover]
    for i, card in enumerate(reversed(cards)):
        out.append(S.ranked_card(card, n - i, i + 2, total, date, mode=mode))
    out.append(S.grid(cards, 5 if n > 6 else 3, recap_title, recap_sub, recap_total, total - 1, total, date,
                      art=cards[0], ranks=True))
    out.append(_promo(cfg, cards[:2]))
    return out


def _fresh_pick(cands: list[Card], rng: random.Random, avoid: set[str], n: int, window: int) -> list[Card]:
    """n cards, one per Pokémon, drawn at random from the first `window` Pokémon of `cands` (already
    in order of interest), cards shown lately only to fill up. Keeps the order of `cands`."""
    out: list[Card] = []
    for pool in ([c for c in cands if c.id not in avoid], cands):
        names = {c.name for c in out}
        best: dict[str, Card] = {}
        for c in pool:
            if c.name not in names:
                best.setdefault(c.name, c)
        options = list(best.values())[:window]
        rng.shuffle(options)
        out += [c for c in options if R.has_image(c)][:n - len(out)]
        if len(out) >= n:
            break
    rank = {c.id: i for i, c in enumerate(cands)}
    return sorted(out, key=lambda c: rank[c.id])


def _priced_sets(min_cards: int, newest: int) -> list[tuple[dict, list[Card]]]:
    """The newest sets (newest first) with at least `min_cards` priced cards with pictures."""
    out = []
    for s in reversed(tcg.sets()):
        data, cards = tcg.load_set(s["id"], log=lambda *a: None)
        priced = sorted([c for c in cards if _ok(c)], key=lambda c: -c.price)
        top = [c for c in priced[:min_cards] if R.has_image(c)]
        if len(top) >= min_cards:
            out.append((data, priced))
        if len(out) == newest:
            break
    return out


def snapshot(cfg: dict, rng: random.Random, recent: list[str], log=print) -> Post:
    """Market snapshot: the 15 most valuable cards of each of the newest sets, one set per slide.
    (BinderDex's "Top 15 most valuable cards from the 10 most recent sets": 88.9K likes.)"""
    _rest(recent, "snapshot", 12, "the market snapshot")
    sets = _priced_sets(15, 9)
    if len(sets) < 4:
        raise RuntimeError("not enough priced sets")
    n = rng.choice([5, 6])
    pick = [sets[0]] + rng.sample(sets[1:], min(n - 1, len(sets) - 1))   # always the newest set
    pick.sort(key=lambda t: sets.index(t))                  # newest first
    date = tcg.today_label()
    tops = [[c for c in priced if R.has_image(c)][:15] for _, priced in pick]
    hero = max((t[0] for t in tops), key=lambda c: c.price)
    fan = sorted((t[0] for t in tops), key=lambda c: -c.price)[:3]
    total = len(pick) + 2
    out = [S.cover(hero, fan, "TOP 15", "MOST VALUABLE", f"in the {len(pick)} newest sets",
                   f"MARKET SNAPSHOT · {date.upper()}")]
    for i, ((data, _), top) in enumerate(zip(pick, tops)):
        out.append(S.grid(top, 5, data["name"].upper(), "the 15 most valuable cards right now",
                          f"#1 {top[0].name}: {R.money(top[0].price)}", i + 2, total, date, art=top[0], ranks=True))
    out.append(_promo(cfg, [hero, tops[0][0]]))
    hook = _hook(rng, recent, ["The 15 most valuable cards in every new Pokémon set",
                               f"Pokémon market snapshot: top 15 cards from the last {len(pick)} sets",
                               f"Top 15 most valuable cards from the {len(pick)} newest Pokémon sets",
                               "The most valuable cards in each new Pokémon set right now",
                               f"Every new Pokémon set's top 15 cards ({_month()})"])
    caption = (f"The 15 most valuable cards in each of the {len(pick)} newest sets, with today's market prices. "
               f"The most valuable of all: {hero.name} ({hero.set_name}) at {R.money(hero.price)}. "
               "Which set are you chasing? 📊\n\n" + _tags("#pokemoninvesting", "#pokemonmarket"))
    return Post("snapshot", hook, caption, out, {"key": "snapshot", "sets": [d["id"] for d, _ in pick],
                                                  "cards": [c.id for t in tops for c in t]})


def dip(cfg: dict, rng: random.Random, recent: list[str], log=print, n: int = 10) -> Post:
    """The art cards whose sales prices are falling fastest (7-day average vs 30-day), worth $15+.
    (Price-drop slideshows: 11K, 5K and 4.5K likes.)"""
    cards = tcg.all_cards(log=log)
    pool = [c for c in cards if _ok(c) and c.rarity.lower() in ART and c.price >= 15 and c.trend30 is not None
            and c.cm_avg30 and c.cm_avg30 >= 5 and c.cm_avg1 and c.trend30 <= -8]
    falling = sorted(pool, key=lambda c: c.trend30)
    pick = _fresh_pick(falling, rng, _avoid(recent), n, n + 4)
    if len(pick) < 5:
        raise RuntimeError("not enough falling cards today")
    pick.sort(key=lambda c: c.trend30)                     # #1 = the biggest drop
    n, date = len(pick), tcg.today_label()
    cover = S.cover(pick[0], pick[:3], f"{n} CARDS", "DROPPING FAST", "buy the dip?", f"PRICES · {date.upper()}")
    out = _countdown(cfg, pick, cover, "THE DIP LIST", "biggest 7-day drops vs their 30-day average",
                     f"BIGGEST DROP: {pick[0].trend30:.0f}%", date, mode="mover")
    hook = _hook(rng, recent, [f"{n} Pokémon cards dropping in price right now",
                               f"Buy the dip? {n} Pokémon cards getting cheaper",
                               f"These {n} Pokémon cards just dropped in price",
                               f"{n} Pokémon cards falling fast this week",
                               f"Pokémon cards on sale: {n} biggest price drops"])
    caption = (f"These {n} cards' sale prices fell the most this week, from real sales data. "
               f"{pick[0].name} is down {abs(pick[0].trend30):.0f}%. Buying the dip or waiting? 📉 "
               "(Not financial advice.)\n\n" + _tags("#pokemoninvesting", "#pokemonmarket"))
    return Post("dip", hook, caption, out, {"key": "dip", "cards": [c.id for c in pick]})


def cheapsir(cfg: dict, rng: random.Random, recent: list[str], log=print, n: int = 10) -> Post:
    """Special Illustration Rares from the newest sets under a price cap: the affordable grails.
    (Undervalued-SIR lists: 9.9K and 5.4K likes.)"""
    newest = {s["id"] for s in tcg.sets()[-12:]}
    sirs = [c for c in tcg.all_cards(log=log) if c.set_id in newest and _ok(c)
            and c.rarity.lower() == "special illustration rare"]
    cap = next((cap for cap in rng.sample([15, 20, 25, 30], 4) + [40, 60]
                if len({c.name for c in sirs if c.price <= cap}) >= n + 4), None)
    if cap is None:
        raise RuntimeError("not enough cheap SIRs")
    under = sorted([c for c in sirs if c.price <= cap], key=lambda c: -c.price)
    pick = _fresh_pick(under, rng, _avoid(recent), n, n + 8)
    if len(pick) < 6:
        raise RuntimeError("not enough cheap SIRs")
    pick.sort(key=lambda c: c.price)                        # #1 = the cheapest
    n, date = len(pick), tcg.today_label()
    cover = S.cover(pick[0], pick[:3], f"UNDER ${cap}", "SPECIAL ILLUSTRATION", "rares you can still afford",
                    f"PRICES · {date.upper()}")
    out = _countdown(cfg, pick, cover, f"{n} SIRS UNDER ${cap}", "the cheapest Special Illustration Rares",
                     f"ALL {n}: {R.money(sum(c.price for c in pick))}", date)
    hook = _hook(rng, recent, [f"{n} Special Illustration Rares under ${cap}",
                               f"The cheapest Special Illustration Rares right now (under ${cap})",
                               f"Affordable grails: {n} SIRs under ${cap}",
                               f"{n} Pokémon SIRs you can still buy for under ${cap}",
                               f"Beautiful Pokémon cards under ${cap}: {n} SIRs"])
    caption = (f"{n} Special Illustration Rares from the newest sets, all under ${cap} today. "
               f"The cheapest: {pick[0].name} at {R.money(pick[0].price)}. Which one is going in your binder? 🎨\n\n"
               + _tags("#pokemoncollector", "#specialillustrationrare"))
    return Post("cheapsir", hook, caption, out, {"key": f"cheapsir:{cap}", "cards": [c.id for c in pick]})


OVERLOOKED = {"double rare", "ultra rare", "ace spec rare", "shiny rare", "shiny ultra rare", "rare",
              "uncommon", "common"}


def overlooked(cfg: dict, rng: random.Random, recent: list[str], log=print, n: int = 10) -> Post:
    """The most valuable 'regular' cards: not Illustration / Special Illustration / Hyper Rares, the
    ones people bulk without checking. (Bulk-value slideshows: 39.5K, 24.6K, 23.9K likes.)"""
    pool = [c for c in tcg.all_cards(log=log) if _ok(c) and c.rarity.lower() in OVERLOOKED and c.price >= 5]
    pool.sort(key=lambda c: -c.price)
    pick = _fresh_pick(pool, rng, _avoid(recent), n, n + 10)
    if len(pick) < 6:
        raise RuntimeError("not enough overlooked cards")
    n, date = len(pick), tcg.today_label()
    cover = S.cover(pick[0], pick[:3], "DON'T BULK", f"THESE {n} CARDS", "worth more than you think",
                    f"PRICES · {date.upper()}")
    out = _countdown(cfg, pick, cover, "CHECK YOUR BINDER", "regular rarities worth real money",
                     f"ALL {n}: {R.money(sum(c.price for c in pick))}", date)
    hook = _hook(rng, recent, [f"{n} regular Pokémon cards worth more than you think",
                               f"Don't bulk these: {n} Pokémon cards worth real money",
                               f"Check your binder for these {n} Pokémon cards",
                               f"{n} non-chase Pokémon cards that are worth money",
                               f"You might own these {n} valuable Pokémon cards"])
    caption = (f"Not every valuable card is a Special Illustration Rare. These {n} regular rarities sell for "
               f"real money; {pick[0].name} ({pick[0].set_name}) is {R.money(pick[0].price)}. Check your bulk! 👀\n\n"
               + _tags("#pokemonbulk", "#pokemoncollector"))
    return Post("overlooked", hook, caption, out, {"key": "overlooked", "cards": [c.id for c in pick]})


def _released(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"released {d:%b} {d.day}, {d.year}"


def newset(cfg: dict, rng: random.Random, recent: list[str], log=print, n: int = 10) -> Post:
    """Price check on a set released in the last 100 days: its top cards and how they're moving.
    The same set at most every 5 days. (Release price trackers: PokeCave, Cardlyst, vault_milo.)"""
    today = datetime.now(timezone.utc).date()
    for data, priced in _priced_sets(n, 6):
        rel = data.get("release") or ""
        if not rel:
            continue
        age = (today - datetime.fromisoformat(rel).date()).days
        if age > 100 or _posts_since(recent, f"newset:{data['id']}") < 10:   # a set at most every 5 days
            continue
        break
    else:
        raise RuntimeError("no set released in the last 100 days")
    top = [c for c in priced if R.has_image(c)][:n]
    weeks = max(1, age // 7)
    when = f"{weeks} WEEK{'S' if weeks > 1 else ''} IN" if weeks < 9 else f"{age // 30} MONTHS IN"
    name, date = data["name"], tcg.today_label()
    cover = S.cover(top[0], top[:3], "PRICE CHECK", when, name, f"{name.upper()} · {date.upper()}",
                    logo_card=top[0])
    out = _countdown(cfg, top, cover, f"{name.upper()} TOP {n}", _released(rel) + " · prices today",
                     f"TOP {n}: {R.money(sum(c.price for c in top))}", date)
    w = when.lower()
    hook = _hook(rng, recent, [f"{name} prices {w.replace(' in', '')} after release",
                               f"{name} price check: the top {n} cards {w}",
                               f"Is {name} worth opening? Prices {w}",
                               f"{name}: the {n} most valuable cards right now",
                               f"{name} chase cards {w}: what they're worth"])
    caption = (f"{name} came out {age} days ago. Here are its {n} most valuable cards today and how their "
               f"prices are moving. {top[0].name} leads at {R.money(top[0].price)}. Pulled any? 🔥\n\n"
               + _tags(_tag(name), "#pokemonpullrates", "#pokemonmarket"))
    return Post("newset", hook, caption, out, {"key": f"newset:{data['id']}", "cards": [c.id for c in top]})


def sets_ranked(cfg: dict, rng: random.Random, recent: list[str], log=print) -> Post:
    """The newest sets ranked by what their best cards are worth (the 'best sets to pick up' idea:
    Pokiportfolio 10.3K likes)."""
    _rest(recent, "sets", 20, "the set ranking")
    k = rng.choice([5, 10])
    sets = _priced_sets(max(k, 3), rng.choice([8, 10]))
    if len(sets) < 6:
        raise RuntimeError("not enough priced sets")
    rows = sorted(([c for c in priced if R.has_image(c)][:k] for _, priced in sets),
                  key=lambda top: -sum(c.price for c in top))
    n, date = len(rows), tcg.today_label()
    total = n + 3
    label = f"TOP {k} CARDS WORTH"
    out = [S.cover(rows[0][0], [r[0] for r in rows[:3]], "RANKED", f"THE {n} NEWEST SETS",
                   f"by their top {k} cards", f"PRICES · {date.upper()}")]
    for i, top in enumerate(reversed(rows)):
        out.append(S.set_rank(top, n - i, sum(c.price for c in top), label, i + 2, total, date))
    best = [r[0] for r in rows]
    out.append(S.grid(best, 5, "EACH SET'S CHASE CARD", "ranked by the set's total top-card value",
                      f"#1 {rows[0][0].set_name}", total - 1, total, date, art=best[0], ranks=True))
    out.append(_promo(cfg, best[:2]))
    hook = _hook(rng, recent, [f"The {n} newest Pokémon sets ranked by value",
                               "Which new Pokémon set is worth the most?",
                               f"Ranking the last {n} Pokémon sets by their chase cards",
                               f"Every new Pokémon set ranked by its top {k} cards",
                               f"The most valuable Pokémon sets of {_month()[-4:]}, ranked"])
    caption = (f"The {n} newest sets ranked by what their top {k} cards are worth today. "
               f"#1 is {rows[0][0].set_name}, led by {rows[0][0].name} at {R.money(rows[0][0].price)}. "
               "Does your favourite set make the top 3? 🏆\n\n" + _tags("#pokemoninvesting", "#pokemonsets"))
    return Post("sets", hook, caption, out, {"key": "sets", "cards": [c.id for r in rows for c in r[:3]]})



FORMATS = {"top20": top20, "binder": binder, "watch": watch, "snapshot": snapshot, "dip": dip,
           "cheapsir": cheapsir, "overlooked": overlooked, "newset": newset, "sets": sets_ranked}
