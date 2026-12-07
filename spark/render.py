"""Drawing the slides: 1080x1920 (TikTok's full 9:16 photo frame), in Spark's brand.

Brand (Desktop/Spark/brand): Cosmic Violet #6741D9, Electric Lime #D4F94B, Midnight Ink #18152B,
Iridescent Lilac #B9A5FA, Frosted White #FAF9FF, Champagne Gold #F2C66D; type is Outfit.
Safe zones: TikTok's top tabs (y < 150), the right-hand buttons (x > 960, y 900-1550) and the caption
(y > 1640) cover parts of the frame, so prices and names stay inside x 70-950, y 160-1640.
"""
from __future__ import annotations

import hashlib
import time
import io
from functools import lru_cache
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1920
IMG_CACHE = ROOT / "data" / "img"

INK = (24, 21, 43)
DEEP = (12, 9, 26)
VIOLET = (103, 65, 217)
LILAC = (185, 165, 250)
LIME = (212, 249, 75)
WHITE = (250, 249, 255)
GOLD = (242, 198, 109)
RED = (255, 92, 122)


# ---- basics -----------------------------------------------------------------------------------

@lru_cache(maxsize=64)
def font(size: int, weight: int = 700) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(ROOT / "fonts" / "Outfit.ttf"), size)
    f.set_variation_by_axes([weight])
    return f


def fetch_image(url: str) -> Image.Image:
    IMG_CACHE.mkdir(parents=True, exist_ok=True)
    path = IMG_CACHE / (hashlib.md5(url.encode()).hexdigest() + ".png")
    if not path.exists():
        last = None
        for attempt in range(5):          # the image server throttles bursts: wait and retry
            try:
                r = requests.get(url, timeout=60, headers={"User-Agent": "spark-slide-bot/1.0"})
                if r.status_code == 200 and r.content[:4] in (b"\x89PNG", b"RIFF") or \
                        r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                    path.write_bytes(r.content)
                    break
                last = RuntimeError(f"{r.status_code} for {url}")
                if r.status_code == 404:
                    break
            except requests.RequestException as e:
                last = e
            time.sleep(1.5 * (attempt + 1))
        else:
            raise last
        if not path.exists():
            raise last
    return Image.open(path).convert("RGBA")


def card_image(card, quality: str = "high") -> Image.Image:
    """The card's picture. Raises if TCGdex has none: a post never shows a blank card
    (formats check has_image first)."""
    return fetch_image(card.image_url(quality))


def has_image(card) -> bool:
    if not card.image:
        return False
    try:
        fetch_image(card.image_url("high"))
        return True
    except Exception:
        return False


def logo(name: str, height: int) -> Image.Image:
    im = Image.open(ROOT / "brand" / f"{name}.png").convert("RGBA")
    return im.resize((round(im.width * height / im.height), height), Image.LANCZOS)


def rounded(im: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius, fill=255)
    out = im.copy()
    out.putalpha(Image.composite(im.getchannel("A"), mask, mask) if im.mode == "RGBA" else mask)
    return out


def fit_width(im: Image.Image, width: int) -> Image.Image:
    return im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)


def cover_fill(im: Image.Image, size=(W, H)) -> Image.Image:
    """Scale and crop to fill `size` (like CSS background-size: cover)."""
    s = max(size[0] / im.width, size[1] / im.height)
    r = im.resize((round(im.width * s) + 1, round(im.height * s) + 1), Image.LANCZOS)
    x, y = (r.width - size[0]) // 2, (r.height - size[1]) // 2
    return r.crop((x, y, x + size[0], y + size[1]))


def glow(canvas: Image.Image, box, color, radius: int = 60, strength: int = 150, corner: int = 30):
    """A soft coloured glow behind a box."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, corner, fill=(*color, strength))
    canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(radius)))


def shadow(canvas: Image.Image, box, radius: int = 40, opacity: int = 190, offset=(0, 24), corner=30):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    b = (box[0] + offset[0], box[1] + offset[1], box[2] + offset[0], box[3] + offset[1])
    ImageDraw.Draw(layer).rounded_rectangle(b, corner, fill=(0, 0, 0, opacity))
    canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(radius)))


def paste_card(canvas: Image.Image, img: Image.Image, x: int, y: int, width: int, angle: float = 0,
               glow_color=None, glow_strength: int = 120, shadow_on: bool = True) -> tuple:
    """A card at (x, y) top-left, `width` wide, with rounded corners, shadow and optional glow."""
    c = rounded(fit_width(img, width), round(width * 0.045))
    if angle:
        c = c.rotate(angle, resample=Image.BICUBIC, expand=True)
    box = (x, y, x + c.width, y + c.height)
    inset = round(width * 0.04)
    if glow_color:
        glow(canvas, (box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset), glow_color,
             radius=max(30, width // 9), strength=glow_strength)
    if shadow_on:
        shadow(canvas, (box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset),
               radius=max(18, width // 16), corner=round(width * 0.05))
    canvas.alpha_composite(c, (x, y))
    return box


def backdrop(art: Image.Image | None = None, blur: int = 38, darkness: int = 165) -> Image.Image:
    """The slide background: the card art blurred and darkened, or Spark's violet glow."""
    if art is not None:
        bg = cover_fill(art.convert("RGB")).filter(ImageFilter.GaussianBlur(blur)).convert("RGBA")
        bg.alpha_composite(Image.new("RGBA", (W, H), (*DEEP, darkness)))
    else:
        bg = Image.new("RGBA", (W, H), (*DEEP, 255))
    # violet glow from the top, vignette at the edges
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse((-300, -500, W + 300, 900), fill=(*VIOLET, 110 if art is not None else 170))
    bg.alpha_composite(g.filter(ImageFilter.GaussianBlur(220)))
    v = Image.new("L", (W, H), 255)
    ImageDraw.Draw(v).ellipse((-240, -160, W + 240, H + 160), fill=0)
    vig = Image.new("RGBA", (W, H), (*DEEP, 0))
    vig.putalpha(v.filter(ImageFilter.GaussianBlur(160)).point(lambda p: int(p * 0.85)))
    bg.alpha_composite(vig)
    return holo_streaks(bg)


def holo_streaks(bg: Image.Image, strength: int = 26) -> Image.Image:
    """Faint diagonal foil streaks, like the light on Spark's app icon."""
    layer = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for x, w, col in ((500, 90, LILAC), (760, 40, (143, 214, 255)), (1500, 120, LILAC), (1800, 50, WHITE)):
        d.rectangle((x, 0, x + w, H * 2), fill=(*col, strength))
    layer = layer.filter(ImageFilter.GaussianBlur(40)).rotate(-28, resample=Image.BICUBIC)
    bg.alpha_composite(layer.crop((W // 2, H // 2, W // 2 + W, H // 2 + H)))
    return bg


def text(d: ImageDraw.ImageDraw, xy, s: str, size: int, weight: int = 700, fill=WHITE, anchor="la",
         max_width: int | None = None, spacing: float = 0, stroke=0, stroke_fill=None) -> int:
    """Draw text, shrinking it to fit max_width. Returns the size used."""
    while max_width and size > 14 and d.textlength(s, font=font(size, weight)) > max_width:
        size -= 2
    d.text(xy, s, font=font(size, weight), fill=fill, anchor=anchor,
           stroke_width=stroke, stroke_fill=stroke_fill)
    return size


def pill(d: ImageDraw.ImageDraw, center_x: int, y: int, s: str, size: int = 30, fill=LIME, color=INK,
         weight: int = 800, pad=(26, 12), outline=None) -> tuple:
    f = font(size, weight)
    w = d.textlength(s, font=f)
    box = (center_x - w / 2 - pad[0], y, center_x + w / 2 + pad[0], y + size + 2 * pad[1])
    d.rounded_rectangle(box, (box[3] - box[1]) // 2, fill=fill, outline=outline, width=2 if outline else 0)
    d.text((center_x, y + pad[1] + size / 2 + 1), s, font=f, fill=color, anchor="mm")
    return box


def panel(canvas: Image.Image, box, radius: int = 34, fill=(*INK, 215), border=(*LILAC, 70)):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius, fill=fill, outline=border, width=2)
    canvas.alpha_composite(layer)


def header(canvas: Image.Image, index: int | None = None, total: int | None = None):
    """Spark logo top left, slide counter top right."""
    lg = logo("spark-lockup-dark", 54)
    canvas.alpha_composite(lg, (70, 170))
    if index is not None and total:
        d = ImageDraw.Draw(canvas)
        pill(d, W - 150, 172, f"{index} / {total}", size=28, fill=(*INK, 230), color=WHITE, weight=700,
             outline=(*LILAC, 110))


def footer(canvas: Image.Image, s: str, y: int = 1600):
    d = ImageDraw.Draw(canvas)
    text(d, (W // 2, y), s, 26, 500, fill=(*LILAC, 255), anchor="mm", max_width=900)


def money(v: float | None) -> str:
    if v is None:
        return "n/a"
    if v >= 1000:
        return f"${v:,.0f}"
    return f"${v:,.2f}"


def trend(d: ImageDraw.ImageDraw, x: int, y: int, pct: float | None, size: int = 56, anchor="l") -> int:
    """▲ 12% / ▼ 8% (Outfit has no arrows, so the triangle is drawn). y is the text's middle.
    Returns the width drawn."""
    if pct is None:
        s, col = "n/a", LILAC
    else:
        s, col = (f"{abs(pct):.0f}%" if abs(pct) >= 9.5 else f"{abs(pct):.1f}%"), (LIME if pct >= 0 else RED)
    f = font(size, 800)
    tri = size * 0.62
    w = (tri + size * 0.22 if pct is not None else 0) + d.textlength(s, font=f)
    x0 = x - w if anchor == "r" else x - w / 2 if anchor == "m" else x
    if pct is not None:
        h = tri * 0.86
        if pct >= 0:
            pts = [(x0, y + h / 2), (x0 + tri, y + h / 2), (x0 + tri / 2, y - h / 2)]
        else:
            pts = [(x0, y - h / 2), (x0 + tri, y - h / 2), (x0 + tri / 2, y + h / 2)]
        d.polygon(pts, fill=col)
        x0 += tri + size * 0.22
    d.text((x0, y), s, font=f, fill=col, anchor="lm")
    return round(w)


def save(canvas: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(path, "JPEG", quality=92, optimize=True)
    return path
