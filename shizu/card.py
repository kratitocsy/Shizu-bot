"""Renders the 'Now Streaming' card: blurred cover background + white rounded card."""
import io

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import BOT_NAME, FONT_PATH

W, H = 1280, 720
_FONT_CANDIDATES = [FONT_PATH, "assets/font.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def _font(size: int, bold=False):
    cands = list(_FONT_CANDIDATES)
    if bold:
        cands.insert(0, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    for p in cands:
        if p:
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


async def _fetch(url: str | None) -> Image.Image:
    if url:
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as c:
                r = await c.get(url)
                return Image.open(io.BytesIO(r.content)).convert("RGB")
        except Exception:
            pass
    return Image.new("RGB", (600, 600), (60, 60, 80))


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    r = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * r) + 1, int(img.height * r) + 1))
    l, t = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((l, t, l + w, t + h))


def _clip(draw, text, font, max_w):
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


async def make_card(title, artist, album, year, thumb_url, sponsored: str | None = None) -> io.BytesIO:
    art = await _fetch(thumb_url)
    bg = _cover(art, W, H).filter(ImageFilter.GaussianBlur(28))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (255, 255, 255)), 0.15)

    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    cx0, cy0, cx1, cy1 = 110, 120, 1170, 600
    d.rounded_rectangle((cx0, cy0, cx1, cy1), 48, fill=(255, 255, 255, 245))

    sq = _cover(art, 390, 390).convert("RGBA")
    mask = Image.new("L", sq.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *sq.size), 28, fill=255)
    card.paste(sq, (cx0 + 45, cy0 + 45), mask)

    tx, mw = cx0 + 480, cx1 - (cx0 + 480) - 40
    dark, grey = (25, 30, 45), (120, 125, 140)
    d.text((tx, cy0 + 50), sponsored or BOT_NAME, font=_font(26, True), fill=dark)
    d.text((tx, cy0 + 100), _clip(d, title, _font(46, True), mw), font=_font(46, True), fill=dark)
    d.text((tx, cy0 + 170), _clip(d, artist, _font(26), mw), font=_font(26), fill=grey)
    d.text((tx, cy0 + 255), "Album", font=_font(20), fill=grey)
    d.text((tx, cy0 + 283), _clip(d, album, _font(26, True), mw), font=_font(26, True), fill=dark)
    d.text((tx, cy0 + 350), "Release", font=_font(20), fill=grey)
    d.text((tx, cy0 + 378), year or "—", font=_font(26, True), fill=dark)

    out = Image.alpha_composite(bg.convert("RGBA"), card).convert("RGB")
    buf = io.BytesIO()
    buf.name = "card.jpg"
    out.save(buf, "JPEG", quality=90)
    buf.seek(0)
    return buf
