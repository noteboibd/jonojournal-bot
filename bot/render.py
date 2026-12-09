"""Step 4: draw the two post images (1080x1350 JPEG, Instagram portrait size).

Image 1 = cover: category badge, big headline, sub-headline, date.
Image 2 = details: key points + sources.
Pure text cards, so there are no copyright problems with news photos.

Bangla needs Pillow built with libraqm for correct conjunct letters (checked at start).
The Bangla fonts have no Latin letters, so text is split into Bangla / other runs and
each run is drawn with the matching font (e.g. "BBC", "@handle", "5G")."""
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont, features

from . import config

W, H = 1080, 1350
PAD = 80
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই",
             "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
# Bengali block + danda + ZWJ/ZWNJ. Spaces and common punctuation stay with the current run.
BN_CHAR = re.compile(r"[ঀ-৿।॥‌‍]")
NEUTRAL = set(" ,.:;!?-()'\"%/")

if not features.check("raqm"):
    raise SystemExit("Pillow lacks libraqm: Bangla text would render broken. Install libraqm0 / libraqm-dev.")


@lru_cache(maxsize=None)
def _ttf(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(config.FONTS / name), size, layout_engine=ImageFont.Layout.RAQM)


@dataclass(frozen=True)
class Font:
    size: int
    bold: bool = False
    serif: bool = False
    italic: bool = False   # Latin letters only; Bangla has no italic

    @property
    def bn(self):
        name = "NotoSerifBengali-Bold.ttf" if self.serif else (
            "NotoSansBengali-Bold.ttf" if self.bold else "NotoSansBengali-Regular.ttf")
        return _ttf(name, self.size)

    @property
    def latin(self):
        if self.italic:
            return _ttf("NotoSans-Italic.ttf", self.size)
        return _ttf("NotoSans-Bold.ttf" if (self.bold or self.serif) else "NotoSans-Regular.ttf", self.size)


def runs(text: str, f: Font):
    """Split text into (substring, pil_font) runs by script."""
    out, cur, cur_bn = [], "", None
    for ch in text:
        is_bn = True if BN_CHAR.match(ch) else (cur_bn if ch in NEUTRAL and cur_bn is not None else False)
        if cur and is_bn != cur_bn:
            out.append((cur, f.bn if cur_bn else f.latin))
            cur = ""
        cur += ch
        cur_bn = is_bn
    if cur:
        out.append((cur, f.bn if cur_bn else f.latin))
    return out


def text_w(d: ImageDraw.ImageDraw, text: str, f: Font) -> float:
    return sum(d.textlength(s, font=pf) for s, pf in runs(text, f))


def draw_text(d: ImageDraw.ImageDraw, xy, text: str, f: Font, fill, anchor: str = "la"):
    """anchor: horizontal l/r/m + vertical a(top)/m(middle)."""
    x, y = xy
    asc, desc = f.bn.getmetrics()
    baseline = y + asc if anchor[1] == "a" else y + (asc - desc) / 2
    width = text_w(d, text, f)
    if anchor[0] == "r":
        x -= width
    elif anchor[0] == "m":
        x -= width / 2
    for s, pf in runs(text, f):
        d.text((x, baseline), s, font=pf, fill=fill, anchor="ls")
        x += d.textlength(s, font=pf)


def bn_date(dt: datetime) -> str:
    return f"{str(dt.day).translate(BN_DIGITS)} {BN_MONTHS[dt.month - 1]} {str(dt.year).translate(BN_DIGITS)}"


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def wrap(d, text: str, f: Font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if text_w(d, trial, f) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit_text(d, text, max_w, max_h, sizes, line_gap=1.35, **font_kw):
    """Largest font size whose wrapped text fits the box -> (Font, lines, line_height)."""
    for size in sizes:
        f = Font(size, **font_kw)
        lines = wrap(d, text, f, max_w)
        if len(lines) * size * line_gap <= max_h:
            return f, lines, int(size * line_gap)
    f = Font(sizes[-1], **font_kw)
    return f, wrap(d, text, f, max_w), int(sizes[-1] * line_gap)


def background(accent) -> Image.Image:
    """Dark navy vertical gradient with a hint of the category colour."""
    top, bottom = (14, 20, 38), tuple(int(c * 0.35) + 10 for c in accent)
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    return img


def header(d, accent, category_bn: str):
    d.rectangle([0, 0, W, 14], fill=accent)
    logo = config.ROOT / "brand" / "logo.png"
    if logo.exists():   # your logo instead of the text brand name
        im = Image.open(logo).convert("RGBA")
        im.thumbnail((420, 80))
        d._image.paste(im, (PAD, 86 - im.height // 2), im)
    else:
        draw_text(d, (PAD, 86), config.BRAND_NAME, Font(40, bold=True), "white", anchor="lm")
    cf = Font(34, bold=True)
    tw = text_w(d, category_bn, cf)
    x1 = W - PAD
    d.rounded_rectangle([x1 - tw - 48, 56, x1, 116], radius=30, fill=accent)
    draw_text(d, (x1 - 24, 86), category_bn, cf, "white", anchor="rm")


def footer(d, left: str, right: str):
    d.line([(PAD, H - 130), (W - PAD, H - 130)], fill=(90, 98, 125), width=2)
    f = Font(30)
    draw_text(d, (PAD, H - 85), left, f, (200, 205, 220), anchor="lm")
    draw_text(d, (W - PAD, H - 85), right, f, (200, 205, 220), anchor="rm")


def render_cover(post: dict, path: Path):
    label_bn, color, _ = config.CATEGORIES[post["category"]]
    accent = hex_rgb(color)
    img = background(accent)
    d = ImageDraw.Draw(img)
    header(d, accent, label_bn)

    hf, hlines, hlh = fit_text(d, post["headline_bn"], W - 2 * PAD, 560,
                               sizes=[88, 80, 72, 66, 60, 54], serif=True)
    sf, slines, slh = fit_text(d, post.get("subheadline_bn", ""), W - 2 * PAD, 200, sizes=[40, 36, 32])
    tag_h, gap = 70, 80
    block = tag_h + len(hlines) * hlh + gap + len(slines) * slh
    y = max(190, 160 + (H - 320 - block) // 2)   # centre the block between header and footer

    d.ellipse([PAD, y + 12, PAD + 22, y + 34], fill=accent)
    draw_text(d, (PAD + 36, y), "সর্বশেষ সংবাদ", Font(34, bold=True), accent)
    y += tag_h
    for line in hlines:
        draw_text(d, (PAD, y), line, hf, "white")
        y += hlh
    y += 25
    d.rectangle([PAD, y, PAD + 120, y + 8], fill=accent)
    y += gap - 25
    for line in slines:
        draw_text(d, (PAD, y), line, sf, (215, 220, 232))
        y += slh

    footer(d, bn_date(datetime.now(ZoneInfo(config.TIMEZONE))), "বিস্তারিত পরের স্লাইডে  »")
    img.save(path, "JPEG", quality=92)


def render_details(post: dict, path: Path):
    label_bn, color, _ = config.CATEGORIES[post["category"]]
    accent = hex_rgb(color)
    img = background(accent)
    d = ImageDraw.Draw(img)
    header(d, accent, label_bn)

    draw_text(d, (PAD, 200), "মূল তথ্য", Font(56, bold=True), "white")
    d.rectangle([PAD, 290, PAD + 120, 298], fill=accent)

    points = post["key_points_bn"][:4]
    box_h = (H - 340 - 270) // max(len(points), 1)
    y = 340
    for i, point in enumerate(points, 1):
        d.ellipse([PAD, y + 4, PAD + 56, y + 60], fill=accent)
        draw_text(d, (PAD + 28, y + 32), str(i).translate(BN_DIGITS), Font(32, bold=True), "white", anchor="mm")
        f, lines, lh = fit_text(d, point, W - 2 * PAD - 90, box_h - 30, sizes=[40, 36, 32, 28])
        ty = y
        for line in lines:
            draw_text(d, (PAD + 90, ty), line, f, (235, 238, 245))
            ty += lh
        y += box_h

    names = ", ".join(dict.fromkeys(s["name"] for s in post["sources"]))
    sf, slines, slh = fit_text(d, f"সূত্র: {names}", W - 2 * PAD, 90, sizes=[30, 26], line_gap=1.3)
    sy = H - 240
    for line in slines[:2]:
        draw_text(d, (PAD, sy), line, sf, (170, 178, 200))
        sy += slh
    footer(d, config.BRAND_HANDLE, "ফলো করুন, সঠিক খবর পান")
    img.save(path, "JPEG", quality=92)


def render_coverage(post: dict, path: Path):
    """Slide 2 for the free mode: which outlets reported the story (our cross-check)."""
    label_bn, color, _ = config.CATEGORIES[post["category"]]
    accent = hex_rgb(color)
    img = background(accent)
    d = ImageDraw.Draw(img)
    header(d, accent, label_bn)

    items = post["coverage"][:4]
    n = str(len(post["coverage"])).translate(BN_DIGITS)
    draw_text(d, (PAD, 200), "যাচাই করা খবর", Font(56, bold=True), "white")
    d.rectangle([PAD, 290, PAD + 120, 298], fill=accent)
    draw_text(d, (PAD, 320), f"{n}টি সংবাদমাধ্যমে প্রকাশিত", Font(34), (200, 205, 220))

    box_h = (H - 410 - 180) // max(len(items), 1)
    y = 410
    for item in items:
        d.rounded_rectangle([PAD, y, W - PAD, y + box_h - 24], radius=22, fill=(34, 40, 64),
                            outline=accent, width=3)
        d.ellipse([PAD + 30, y + 36, PAD + 52, y + 58], fill=accent)
        draw_text(d, (PAD + 70, y + 24), item["source"], Font(36, bold=True), "white")
        f, lines, lh = fit_text(d, item["title"], W - 2 * PAD - 70, box_h - 110, sizes=[32, 30, 28, 26])
        ty = y + 84
        for line in lines[:3]:
            draw_text(d, (PAD + 70, ty), line, f, (215, 220, 232))
            ty += lh
        y += box_h

    footer(d, config.BRAND_HANDLE, "ফলো করুন, সঠিক খবর পান")
    img.save(path, "JPEG", quality=92)


def render_post(post: dict, slug: str) -> list[Path]:
    out = config.OUT_DIR / slug
    out.mkdir(parents=True, exist_ok=True)
    p1, p2 = out / "1.jpg", out / "2.jpg"
    render_cover(post, p1)
    if post.get("coverage"):
        render_coverage(post, p2)
    else:
        render_details(post, p2)
    return [p1, p2]
