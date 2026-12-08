"""The slides each format is made of. Every function returns one finished 1080x1920 image."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from . import render as R
from .render import DEEP, GOLD, INK, LILAC, LIME, VIOLET, W, WHITE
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


def set_rank(cards: list[Card], rank: int, value: float, value_label: str, index: int, total: int,
             date: str) -> Image.Image:
    """One set in a ranking of sets: #rank, its logo, what its top cards are worth, its three best
    cards fanned out with their prices, and its chase card."""
    top = cards[0]
    c = R.backdrop(R.card_image(top), blur=30, darkness=170)
    R.header(c, index, total)
    d = ImageDraw.Draw(c)
    R.text(d, (W // 2, 320), f"#{rank}", 150, 900, fill=LIME if rank <= 3 else WHITE, anchor="mm")
    lg = set_logo(top, 520)
    y = 410
    if lg is not None and lg.height < 230:
        c.alpha_composite(lg, ((W - lg.width) // 2, y))
        y += lg.height + 20
    else:
        R.text(d, (W // 2, y + 45), top.set_name, 70, 800, fill=WHITE, anchor="mm", max_width=900)
        y += 110
    d = ImageDraw.Draw(c)
    R.text(d, (W // 2, y + 20), value_label, 28, 700, fill=LILAC, anchor="mm", spacing=2)
    R.text(d, (W // 2, y + 92), R.money(value), 104, 900, fill=LIME, anchor="mm")
    fy = y + 190
    imgs = [R.card_image(x) for x in cards[:3]]
    spots = [(390, fy, 300, 0), (95, fy + 70, 270, 9), (715, fy + 70, 270, -9)]
    for (x, yy, w, ang), im in sorted(zip(spots, imgs), key=lambda t: t[0][3] == 0):
        R.paste_card(c, im, x, yy, w, angle=ang, glow_color=LIME if ang == 0 else VIOLET)
    d = ImageDraw.Draw(c)
    for (x, yy, w, ang), card in zip(spots, cards[:3]):
        R.pill(d, x + w // 2, fy + 470 if ang == 0 else fy + 520, R.money(card.price), size=28,
               fill=INK if ang else LIME, color=WHITE if ang else INK, pad=(18, 8),
               outline=(*LILAC, 150) if ang else None)
    R.panel(c, (70, 1420, 1010, 1560))
    d = ImageDraw.Draw(c)
    R.text(d, (110, 1462), "CHASE CARD", 23, 600, fill=LILAC)
    R.text(d, (110, 1515), f"{top.name} · {R.money(top.price)}", 44, 800, fill=WHITE, anchor="lm", max_width=560)
    rel = top.release[:7] if top.release else ""
    if rel:
        from datetime import date as _d
        y_, m_ = rel.split("-")
        R.text(d, (730, 1462), "RELEASED", 23, 600, fill=LILAC)
        R.text(d, (730, 1515), _d(int(y_), int(m_), 1).strftime("%b %Y"), 44, 800, fill=WHITE, anchor="lm")
        d.line((700, 1455, 700, 1540), fill=(*LILAC, 60), width=2)
    R.footer(c, f"TCGplayer market prices · {date}", y=1598)
    return c


# ---- the app promo (always the last slide) -----------------------------------------------------

def promo(lines: list[str], features: list[str], cta: str, cards: list[Card],
          app_name: str = "Spark: TCG Card Scanner", subtitle: str = "Scan cards · See live prices",
          kicker: str = "AVAILABLE ON THE APP STORE") -> Image.Image:
    """The last slide: an iPhone scanning the post's top card, the features around it, and the app's
    App Store listing (real icon, name and a GET button) so it reads as a real app you can download."""
    hero = cards[0] if cards else None
    art = R.card_image(hero) if hero else None
    c = R.backdrop(art, blur=46, darkness=185)
    R.header(c)
    d = ImageDraw.Draw(c)
    R.text(d, (W // 2, 292), kicker, 30, 800, fill=LIME, anchor="mm", spacing=4, max_width=860)
    y = 362
    for i, line in enumerate(lines):
        R.text(d, (W // 2, y), line, 70, 800, fill=WHITE if i < len(lines) - 1 else LILAC, anchor="mm",
               max_width=900)
        y += 80

    # ---- the phone
    px0, py0, pw, ph = 330, 500, 420, 850
    px1, py1 = px0 + pw, py0 + ph
    R.glow(c, (px0, py0, px1, py1), VIOLET, radius=110, strength=150, corner=70)
    R.shadow(c, (px0, py0, px1, py1), radius=50, opacity=200, corner=70)
    phone = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    pd = ImageDraw.Draw(phone)
    pd.rounded_rectangle((0, 0, pw - 1, ph - 1), 66, fill=(16, 14, 24), outline=(92, 86, 120), width=4)
    bez = 14
    sw, sh = pw - 2 * bez, ph - 2 * bez
    screen = Image.new("RGBA", (sw, sh), (*DEEP, 255))
    if art:
        screen.alpha_composite(R.cover_fill(art, (sw, sh)).filter(ImageFilter.GaussianBlur(22)).convert("RGBA"))
        screen.alpha_composite(Image.new("RGBA", (sw, sh), (8, 6, 18, 150)))
    sd = ImageDraw.Draw(screen)
    # status bar + dynamic island
    R.text(sd, (44, 34), "9:41", 22, 700, fill=WHITE, anchor="lm")
    for i, h in enumerate((8, 12, 16, 20)):
        sd.rounded_rectangle((sw - 104 + i * 9, 42 - h, sw - 98 + i * 9, 42), 2, fill=WHITE)
    sd.rounded_rectangle((sw - 58, 26, sw - 22, 42), 5, outline=WHITE, width=2)
    sd.rounded_rectangle((sw - 55, 29, sw - 32, 39), 3, fill=WHITE)
    sd.rounded_rectangle((sw // 2 - 62, 16, sw // 2 + 62, 52), 18, fill=(0, 0, 0))
    # app bar
    mark = R.logo("spark-mark", 34)
    screen.alpha_composite(mark, (30, 78))
    R.text(sd, (30 + mark.width + 12, 95), "Scan", 30, 800, fill=WHITE, anchor="lm")
    R.text(sd, (sw - 30, 95), "AUTO", 18, 800, fill=LIME, anchor="rm", spacing=2)
    # the card in the viewfinder
    if art:
        cw = 250
        card = R.rounded(R.fit_width(art, cw), 12)
        cx, cy = (sw - cw) // 2, 140
        screen.alpha_composite(card, (cx, cy))
        ch = card.height
        g, L = 14, 46                       # scan brackets
        for (x, y, dx, dy) in ((cx - g, cy - g, 1, 1), (cx + cw + g, cy - g, -1, 1),
                               (cx - g, cy + ch + g, 1, -1), (cx + cw + g, cy + ch + g, -1, -1)):
            sd.line((x, y, x + dx * L, y), fill=LIME, width=6)
            sd.line((x, y, x, y + dy * L), fill=LIME, width=6)
        line_y = cy + int(ch * 0.62)
        beam = Image.new("RGBA", (sw, 40), (0, 0, 0, 0))
        ImageDraw.Draw(beam).rectangle((cx - 4, 18, cx + cw + 4, 22), fill=(*LIME, 255))
        beam = beam.filter(ImageFilter.GaussianBlur(5))
        screen.alpha_composite(beam, (0, line_y - 20))
        sd = ImageDraw.Draw(screen)
        sd.line((cx - 4, line_y, cx + cw + 4, line_y), fill=LIME, width=3)
    # result sheet
    top = sh - 300
    sheet = Image.new("RGBA", (sw, sh - top), (0, 0, 0, 0))
    ImageDraw.Draw(sheet).rounded_rectangle((0, 0, sw - 1, sh - top + 60), 34, fill=(*INK, 245),
                                            outline=(*LILAC, 90), width=2)
    screen.alpha_composite(sheet, (0, top))
    sd = ImageDraw.Draw(screen)
    sd.rounded_rectangle((sw // 2 - 34, top + 12, sw // 2 + 34, top + 18), 3, fill=(*LILAC, 140))
    R.pill(sd, 30 + 64, top + 48, "MATCHED", size=16, pad=(14, 6))
    if hero:
        R.text(sd, (30, top + 96), hero.name, 34, 800, fill=WHITE, anchor="lm", max_width=sw - 60)
        R.text(sd, (30, top + 134), f"{hero.set_name} · {hero.code}", 20, 500, fill=LILAC, anchor="lm",
               max_width=sw - 60)
        R.text(sd, (30, top + 182), "MARKET PRICE", 17, 800, fill=(*LILAC, 255), anchor="lm", spacing=2)
        R.text(sd, (30, top + 228), R.money(hero.price), 50, 800, fill=LIME, anchor="lm")
        if hero.trend30 is not None:
            R.trend(sd, sw - 30, top + 228, hero.trend30, size=30, anchor="r")
    sd.rounded_rectangle((sw // 2 - 70, sh - 18, sw // 2 + 70, sh - 12), 3, fill=WHITE)
    phone.alpha_composite(R.rounded(screen, 54), (bez, bez))
    c.alpha_composite(phone, (px0, py0))
    d = ImageDraw.Draw(c)

    # ---- feature callouts around the phone
    spots = [("l", py0 + 140), ("r", py0 + 310), ("l", py0 + 470)]
    for f, (side, fy) in zip(features, spots):
        fnt = R.font(30, 700)
        w = int(d.textlength(f, font=fnt)) + 100
        x0 = max(70, px0 + 70 - w) if side == "l" else min(950 - w, px1 - 70)
        R.shadow(c, (x0, fy, x0 + w, fy + 70), radius=18, opacity=150, offset=(0, 10), corner=35)
        R.panel(c, (x0, fy, x0 + w, fy + 70), radius=35, fill=(*INK, 235), border=(*LIME, 150))
        d = ImageDraw.Draw(c)
        star(d, x0 + 40, fy + 35, 17, LIME)
        R.text(d, (x0 + 70, fy + 35), f, 30, 700, fill=WHITE, anchor="lm")

    # ---- App Store listing
    ay0, ay1 = 1385, 1560
    R.shadow(c, (90, ay0, 990 - 60, ay1), radius=30, opacity=170, offset=(0, 14), corner=40)
    R.panel(c, (90, ay0, 930, ay1), radius=40, fill=(250, 249, 255, 250), border=(255, 255, 255, 255))
    icon = R.rounded(R.logo("spark-app-icon-v2-1024", 132), 30)
    c.alpha_composite(icon, (122, ay0 + 22))
    d = ImageDraw.Draw(c)
    tx = 122 + 132 + 26
    R.text(d, (tx, ay0 + 52), app_name, 34, 800, fill=INK, anchor="lm", max_width=930 - tx - 30)
    R.text(d, (tx, ay0 + 92), subtitle, 24, 500, fill=(110, 106, 130), anchor="lm", max_width=930 - tx - 190)
    R.text(d, (tx, ay0 + 132), "App Store", 20, 700, fill=(0, 122, 255), anchor="lm")
    gx1, gy = 900, ay0 + 112
    f = R.font(30, 800)
    gw = int(d.textlength("GET", font=f)) + 64
    d.rounded_rectangle((gx1 - gw, gy - 27, gx1, gy + 27), 27, fill=(0, 122, 255))
    R.text(d, (gx1 - gw // 2, gy), "GET", 30, 800, fill=(255, 255, 255), anchor="mm")
    R.text(d, (W // 2 - 30, 1600), cta, 30, 700, fill=WHITE, anchor="mm", max_width=860)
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
