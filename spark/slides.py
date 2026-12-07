"""The slides each format is made of. Every function returns one finished 1080x1920 image."""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import render as R
from .render import GOLD, INK, LILAC, LIME, VIOLET, W, WHITE
from .tcg import Card


def rarity(card: Card) -> str:
    r = card.rarity.title() if card.rarity else ""
    for a, b in (("Rgb", "RGB"), ("Ace Spec", "ACE SPEC"), ("Ex", "ex")):
        r = r.replace(a, b)
    return r


def set_logo(card: Card, width: int) -> Image.Image | None:
    """The set's own logo from TCGdex, or None."""
    base = card.image.rsplit("/", 1)[0]          # .../en/me/me05
    try:
        return R.fit_width(R.fetch_image(base + "/logo.png"), width)
    except Exception:
        return None


# ---- covers ------------------------------------------------------------------------------------

def cover(hero: Card, fan: list[Card], kicker: str, title: str, subtitle: str, tag: str,
          logo_card: Card | None = None) -> Image.Image:
    """Big title over the best card's art, the top cards fanned out underneath.
    kicker (lime, huge) / title (white) / the set logo or subtitle / a tag pill."""
    art = R.card_image(hero)
    c = R.backdrop(art, blur=16, darkness=150)
    R.header(c)
    d = ImageDraw.Draw(c)
    R.text(d, (W // 2, 400), kicker, 210, 900, fill=LIME, anchor="mm", max_width=940,
           stroke=4, stroke_fill=INK)
    R.text(d, (W // 2, 545), title, 92, 800, fill=WHITE, anchor="mm", max_width=940)
    y = 610
    lg = set_logo(logo_card, 560) if logo_card else None
    if lg is not None and lg.height < 300:
        c.alpha_composite(lg, ((W - lg.width) // 2, y))
        y += lg.height + 10
    else:
        R.text(d, (W // 2, y + 50), subtitle, 76, 800, fill=WHITE, anchor="mm", max_width=940)
        y += 110
    # the fan: side cards first, the hero on top
    imgs = [R.card_image(x) for x in fan[:3]]
    top = max(y + 30, 860)
    if len(imgs) >= 3:
        R.paste_card(c, imgs[1], 95, top + 70, 360, angle=11, glow_color=VIOLET)
        R.paste_card(c, imgs[2], 600, top + 70, 360, angle=-11, glow_color=VIOLET)
    R.paste_card(c, imgs[0], (W - 430) // 2, top, 430, glow_color=LIME, glow_strength=110)
    d = ImageDraw.Draw(c)
    R.pill(d, W // 2, 1530, tag, size=34)
    return c


# ---- one card per slide (top 20, movers) ------------------------------------------------------

def ranked_card(card: Card, rank: int, index: int, total: int, date: str, highlight: bool = False,
                mode: str = "price") -> Image.Image:
    """#rank, the card big, then the numbers. mode "price": market price + 30-day trend;
    mode "mover": the trend is the headline."""
    art = R.card_image(card)
    c = R.backdrop(art)
    R.header(c, index, total)
    d = ImageDraw.Draw(c)
    R.text(d, (W // 2, 320), f"#{rank}", 150, 900, fill=LIME if highlight or rank <= 3 else WHITE,
           anchor="mm")
    R.text(d, (W // 2, 440), card.name, 64, 800, fill=WHITE, anchor="mm", max_width=900)
    R.text(d, (W // 2, 500), f"{card.set_name} · {card.code} · {rarity(card)}", 30, 500, fill=LILAC,
           anchor="mm", max_width=900)
    if card.illustrator:
        R.text(d, (W // 2, 1328), f"Illustrated by {card.illustrator}", 26, 500, fill=(*WHITE, 200),
               anchor="mm", max_width=900)
    cw = 545
    R.paste_card(c, art, (W - cw) // 2, 545, cw, glow_color=LIME if rank <= 3 else VIOLET,
                 glow_strength=120 if rank <= 3 else 150)
    R.panel(c, (70, 1365, 1010, 1560))
    d = ImageDraw.Draw(c)
    cols = [("MARKET PRICE", R.money(card.price), WHITE), ("LOWEST LISTING", R.money(card.low), WHITE),
            ("30-DAY TREND", None, None)]
    if mode == "mover":
        cols = [("7-DAY VS 30-DAY", None, None), ("MARKET PRICE", R.money(card.price), WHITE),
                ("LOWEST LISTING", R.money(card.low), WHITE)]
    xs = [110, 425, 730]
    for i, (label, value, color) in enumerate(cols):
        x = xs[i]
        R.text(d, (x, 1405), label, 23, 600, fill=LILAC)
        if value is None:
            R.trend(d, x, 1488, card.trend30, size=58)
        else:
            R.text(d, (x, 1488), value, 58 if i == 0 else 46, 800, fill=color, anchor="lm", max_width=270)
        if i:
            d.line((x - 30, 1400, x - 30, 1530), fill=(*LILAC, 60), width=2)
    R.footer(c, f"TCGplayer market price · trend from Cardmarket sales · {date}", y=1598)
    return c


# ---- grids -------------------------------------------------------------------------------------

def grid(cards: list[Card], cols: int, title: str, subtitle: str, total_label: str, index: int | None,
         total_slides: int | None, date: str, art: Card | None = None, ranks: bool = False,
         top: int = 300) -> Image.Image:
    """A page of cards (binder pages, the top-20 recap), each with its price under it."""
    c = R.backdrop(R.card_image(art or cards[0]), blur=50, darkness=185)
    R.header(c, index, total_slides)
    d = ImageDraw.Draw(c)
    R.text(d, (W // 2, top), title, 64, 800, fill=WHITE, anchor="mm", max_width=920)
    R.text(d, (W // 2, top + 62), subtitle, 30, 500, fill=LILAC, anchor="mm", max_width=920)
    rows = (len(cards) + cols - 1) // cols
    gap = 22 if cols <= 3 else 16
    avail_h = 1440 - (top + 110)
    cw = min((920 - gap * (cols - 1)) // cols, int((avail_h / rows - 44) / 1.375))
    ch = round(cw * 1.375)
    gx = (W - (cw * cols + gap * (cols - 1))) // 2
    used_h = rows * (ch + 44) + (rows - 1) * (gap // 2)
    y0 = top + 110 + max(0, (avail_h - used_h) // 2)
    for i, card in enumerate(cards):
        r, col = divmod(i, cols)
        x, y = gx + col * (cw + gap), y0 + r * (ch + 44 + gap // 2)
        R.paste_card(c, R.card_image(card, "low" if cw < 200 else "high"), x, y, cw, shadow_on=True)
        d = ImageDraw.Draw(c)
        R.text(d, (x + cw // 2, y + ch + 22), R.money(card.price), 26 if cw < 200 else 30, 800,
               fill=LIME, anchor="mm")
        if ranks:
            R.pill(d, x + 34, y - 10, f"#{i + 1}", size=20, fill=INK, color=WHITE, pad=(12, 6),
                   outline=(*LILAC, 150))
    R.panel(c, (140, 1460, 940, 1560), radius=50, fill=(*LIME, 255), border=(*LIME, 255))
    d = ImageDraw.Draw(c)
    R.text(d, (W // 2, 1510), total_label, 46, 800, fill=INK, anchor="mm", max_width=760)
    R.footer(c, f"TCGplayer market prices · {date}", y=1598)
    return c


# ---- the app promo (always the last slide) -----------------------------------------------------

def promo(lines: list[str], features: list[str], cta: str, cards: list[Card]) -> Image.Image:
    c = R.backdrop(None)
    R.header(c)
    d = ImageDraw.Draw(c)
    # a few cards floating behind the icon
    imgs = [R.card_image(x) for x in cards[:2]]
    if len(imgs) == 2:
        R.paste_card(c, imgs[0], 70, 330, 300, angle=14, glow_color=VIOLET)
        R.paste_card(c, imgs[1], 700, 330, 300, angle=-14, glow_color=VIOLET)
    icon = R.logo("spark-app-icon-v2-1024", 460)
    icon = R.rounded(icon, 100)
    R.glow(c, (330, 330, 750, 750), LIME, radius=90, strength=90, corner=100)
    R.shadow(c, (330, 330, 750, 790), radius=40, corner=100)
    c.alpha_composite(icon, ((W - icon.width) // 2, 300))
    d = ImageDraw.Draw(c)
    y = 860
    for i, line in enumerate(lines):
        R.text(d, (W // 2, y), line, 78, 800, fill=LIME if i == len(lines) - 1 else WHITE, anchor="mm",
               max_width=940)
        y += 92
    y += 40
    for f in features:
        R.panel(c, (130, y, 950, y + 92), radius=46, fill=(*INK, 200), border=(*LILAC, 80))
        d = ImageDraw.Draw(c)
        star(d, 190, y + 46, 22, LIME)
        R.text(d, (240, y + 46), f, 36, 600, fill=WHITE, anchor="lm", max_width=680)
        y += 112
    R.pill(d, W // 2, max(y + 30, 1460), cta, size=36, pad=(36, 18))
    return c


def star(d: ImageDraw.ImageDraw, x: int, y: int, r: int, fill):
    """Spark's four-point sparkle."""
    pts = []
    import math
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((x + rad * math.cos(ang), y + rad * math.sin(ang)))
    d.polygon(pts, fill=fill)
