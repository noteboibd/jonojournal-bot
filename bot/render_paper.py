"""'Newspaper page' template (light card, coloured header bar, highlighted headline, photo).

Slide 1: header bar with your brand -> date -> headline (key words in blue) -> credit line
         -> one-line summary -> photo with "Swipe" pill -> optional sponsor banner.
Slide 2: header bar -> credit + headline -> story in 2-3 justified paragraphs
         -> optional sponsor banner after the first paragraph -> follow line.

Your files (optional):  brand/logo.png  (shown in the header instead of the brand name text)
                        brand/ads/*.png (sponsor banners, wide, best 1080x140; shown at AD_HOURS)"""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageOps

from . import config
from .render import BN_DIGITS, BN_MONTHS, Font, H, W, draw_text, fit_text, hex_rgb, text_w, wrap

PAD = 56
HEADER_H = 128
INK = (24, 32, 28)
GREY = (92, 108, 100)
BRAND_DIR = config.ROOT / "brand"


def soft(rgb, amount: float):
    """Mix a colour with white (amount 0 = original, 1 = white) for the light palette."""
    return tuple(int(c + (255 - c) * amount) for c in rgb)


def is_dark(rgb) -> bool:
    return (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) < 140


def load_logo(box: tuple[int, int], on_dark: bool) -> Image.Image | None:
    """brand/logo.png scaled to fit box; on a dark background its dark letters turn white."""
    path = BRAND_DIR / "logo.png"
    if not path.exists():
        return None
    im = Image.open(path).convert("RGBA")
    im.thumbnail(box)
    if on_dark:
        px = im.load()
        for yy in range(im.height):
            for xx in range(im.width):
                r, g, b, a = px[xx, yy]
                if a and max(r, g, b) < 110:          # black/dark-grey letters -> white
                    px[xx, yy] = (255, 255, 255, a)
    return im


def bn_date_long(dt: datetime) -> str:
    return f"{BN_MONTHS[dt.month - 1]} {str(dt.day).zfill(2).translate(BN_DIGITS)}, {str(dt.year).translate(BN_DIGITS)}"


def header(img: Image.Image, category_bn: str):
    d = ImageDraw.Draw(img)
    bar, green, red = hex_rgb(config.HEADER_COLOR), hex_rgb(config.BRAND_GREEN), hex_rgb(config.BRAND_RED)
    dark = is_dark(bar)
    text_col = (255, 255, 255) if dark else soft(green, 0.1)
    d.rectangle([0, 0, W, HEADER_H], fill=bar)
    d.rectangle([0, HEADER_H - 6, W, HEADER_H], fill=red if dark or bar == (255, 255, 255) else soft(red, 0.55))
    im = load_logo((360, 92), dark)
    if im:
        # your logo, then a thin divider and the slogan
        img.paste(im, (PAD, (HEADER_H - 6) // 2 - im.height // 2), im)
        if config.BRAND_TAGLINE:
            x = PAD + im.width + 26
            d.line([(x, 40), (x, 84)], fill=soft(text_col, 0.4) if dark else soft(green, 0.5), width=2)
            draw_text(d, (x + 22, (HEADER_H - 6) // 2), config.BRAND_TAGLINE, Font(28, bold=True),
                      text_col, anchor="lm")
    else:
        name_y = 50 if config.BRAND_TAGLINE else HEADER_H // 2 + 2
        draw_text(d, (PAD, name_y), config.BRAND_NAME, Font(52, bold=True), text_col, anchor="lm")
        bw = text_w(d, config.BRAND_NAME, Font(52, bold=True))
        d.ellipse([PAD + 6 + bw, name_y + 4, PAD + 20 + bw, name_y + 18], fill=red)   # red dot
        if config.BRAND_TAGLINE:
            draw_text(d, (PAD + 2, 98), config.BRAND_TAGLINE, Font(26), text_col, anchor="lm")
    # category pill on the right (red on a dark bar, brand colour on a light bar)
    f = Font(30, bold=True)
    tw = text_w(d, category_bn, f)
    d.rounded_rectangle([W - PAD - tw - 44, 34, W - PAD, 88], radius=27, fill=red if dark else green)
    draw_text(d, (W - PAD - 22, 61), category_bn, f, "white", anchor="rm")


def sponsor_banner(post: dict, slide: int) -> Image.Image | None:
    """The ad chosen for this post (post["ad_file"]), if this slide shows ads."""
    if not post.get("ad_file") or slide not in config.AD_SLIDES:
        return None
    path = config.ROOT / post["ad_file"]
    if not path.exists():
        return None
    im = Image.open(path).convert("RGB")
    return im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)


def highlighted_lines(d, headline: str, highlight: str, max_w: int, max_h: int):
    """Wrap headline into lines of (word, is_blue) using the largest font that fits."""
    words, pos, start = [], 0, headline.find(highlight) if highlight else -1
    end = start + len(highlight)
    for w in headline.split():
        i = headline.find(w, pos)
        words.append((w, start >= 0 and i < end and i + len(w) > start))
        pos = i + len(w)
    for size in (78, 72, 66, 60, 56, 52, 48):
        f = Font(size, serif=True)
        space = text_w(d, " ", f)
        lines, cur, cur_w = [], [], 0.0
        for w, blue in words:
            ww = text_w(d, w, f)
            if cur and cur_w + space + ww > max_w:
                lines.append(cur)
                cur, cur_w = [], 0.0
            cur_w += (space if cur else 0) + ww
            cur.append((w, blue))
        if cur:
            lines.append(cur)
        lh = int(size * 1.32)
        if len(lines) * lh <= max_h:
            return f, lines, lh
    return f, lines, lh


def cover_crop(photo: Image.Image, w: int, h: int) -> Image.Image:
    return ImageOps.fit(photo, (w, h), method=Image.LANCZOS, centering=(0.5, 0.35))


def placeholder(w: int, h: int, category: str) -> Image.Image:
    """Last resort only (no article photo AND no stock photo found): dark branded panel."""
    label_bn = config.CATEGORIES[category][0]
    base = hex_rgb(config.BRAND_GREEN)
    top, bottom = tuple(int(c * 0.55) for c in base), tuple(int(c * 0.25) for c in base)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for yy in range(h):
        t = yy / max(1, h - 1)
        d.line([(0, yy), (w, yy)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    for xx in range(-h, w, 28):                       # fine diagonal texture
        d.line([(xx, h), (xx + h, 0)], fill=tuple(min(255, c + 10) for c in bottom), width=1)
    d.rectangle([w // 2 - 60, h // 2 - 4, w // 2 + 60, h // 2 + 2], fill=hex_rgb(config.BRAND_RED))
    draw_text(d, (w // 2, h // 2 - 70), label_bn, Font(84, bold=True), "white", anchor="mm")
    im = load_logo((300, 90), True)
    if im:
        img.paste(im, (w // 2 - im.width // 2, h // 2 + 70 - im.height // 2), im)
    return img


def symbolic_tag(img: Image.Image, x2: int, y1: int):
    d = ImageDraw.Draw(img, "RGBA")
    f = Font(24, bold=True)
    label = "প্রতীকী ছবি"
    w = text_w(d, label, f) + 30
    d.rounded_rectangle([x2 - w, y1, x2, y1 + 44], radius=10, fill=(0, 0, 0, 170))
    draw_text(d, (x2 - w // 2, y1 + 22), label, f, "white", anchor="mm")


def bottom_shade(panel: Image.Image, height: int = 220) -> Image.Image:
    """Soft dark fade at the bottom of the photo so the Swipe button always stands out."""
    shade = Image.new("L", (1, height))
    for i in range(height):
        shade.putpixel((0, i), int(150 * (i / height) ** 1.6))
    shade = shade.resize((panel.width, height))
    black = Image.new("RGB", (panel.width, height), (0, 0, 0))
    region = panel.crop((0, panel.height - height, panel.width, panel.height))
    panel.paste(Image.composite(black, region, shade), (0, panel.height - height))
    return panel


def render_cover(post: dict, photo: Image.Image | None, path: Path):
    label_bn = config.CATEGORIES[post["category"]][0]
    img = Image.new("RGB", (W, H), hex_rgb(config.PAGE_COLOR))
    header(img, label_bn)
    d = ImageDraw.Draw(img)
    blue = hex_rgb(config.HIGHLIGHT_COLOR)

    y = HEADER_H + 34
    draw_text(d, (PAD, y), bn_date_long(datetime.now(ZoneInfo(config.TIMEZONE))), Font(28, bold=True), INK)
    y += 52
    f, lines, lh = highlighted_lines(d, post["headline_bn"], post.get("highlight", ""), W - 2 * PAD, 330)
    space = text_w(d, " ", f)
    for line in lines:
        x = PAD
        for w, is_blue in line:
            draw_text(d, (x, y), w, f, blue if is_blue else INK)
            x += text_w(d, w, f) + space
        y += lh
    y += 6
    img_credit = f" | Image: {post['image_credit']}" if post.get("image_credit") else ""
    credit = f"{config.BRAND_HANDLE} | Source: {post['source']}{img_credit}"
    cf = Font(24, italic=True)
    while text_w(d, credit, cf) > W - 2 * PAD and len(credit) > 20:
        credit = credit[:-2].rstrip() + "…" if not credit.endswith("…") else credit[:-3].rstrip() + "…"
    draw_text(d, (PAD, y), credit, cf, GREY)
    y += 44
    sf, slines, slh = fit_text(d, post.get("summary_bn", ""), W - 2 * PAD, 84, sizes=[28, 26, 24], line_gap=1.4)
    for line in slines[:2]:
        draw_text(d, (PAD, y), line, sf, INK)
        y += slh
    y += 18

    ad = sponsor_banner(post, 1)
    photo_bottom = H - (ad.height if ad else 0)
    ph = photo_bottom - y
    panel = bottom_shade(cover_crop(photo, W, ph)) if photo else placeholder(W, ph, post["category"])
    img.paste(panel, (0, y))
    if photo and post.get("photo_symbolic"):
        symbolic_tag(img, W - 24, y + 24)
    if ad:
        img.paste(ad, (0, photo_bottom))

    # "Swipe »" pill
    d = ImageDraw.Draw(img, "RGBA")
    px1, py1 = W - 36, photo_bottom - 30
    d.rounded_rectangle([px1 - 200, py1 - 64, px1, py1], radius=32, fill=(0, 0, 0, 150), outline="white", width=2)
    draw_text(d, (px1 - 128, py1 - 32), "Swipe", Font(28), "white", anchor="mm")
    d.ellipse([px1 - 58, py1 - 56, px1 - 10, py1 - 8], fill=hex_rgb(config.BRAND_RED))
    draw_text(d, (px1 - 34, py1 - 34), "»", Font(34, bold=True), "white", anchor="mm")
    img.save(path, "JPEG", quality=92)


def justified(d, x, y, line: str, f: Font, width: int, fill, last: bool):
    words = line.split()
    if last or len(words) < 2:
        draw_text(d, (x, y), line, f, fill)
        return
    gap = (width - sum(text_w(d, w, f) for w in words)) / (len(words) - 1)
    for w in words:
        draw_text(d, (x, y), w, f, fill)
        x += text_w(d, w, f) + gap


def render_story(post: dict, path: Path):
    label_bn = config.CATEGORIES[post["category"]][0]
    img = Image.new("RGB", (W, H), hex_rgb(config.PAGE_COLOR))
    header(img, label_bn)
    d = ImageDraw.Draw(img)
    bar = hex_rgb(config.HEADER_COLOR)
    tw = W - 2 * PAD

    y = HEADER_H + 34
    meta = f"{config.BRAND_HANDLE}; {bn_date_long(datetime.now(ZoneInfo(config.TIMEZONE)))}; Source: {post['source']}"
    draw_text(d, (PAD, y), meta, Font(24, italic=True), GREY)
    y += 42
    hf, hlines, hlh = fit_text(d, post["headline_bn"], tw, 90, sizes=[30, 28, 26], bold=True, line_gap=1.4)
    for line in hlines[:2]:
        draw_text(d, (PAD, y), line, hf, INK)
        y += hlh
    y += 24

    ad = sponsor_banner(post, 2)
    ad_h = (ad.height + 50) if ad else 0
    footer_h = 90
    paras = post["body_bn"][:3]
    avail = H - y - footer_h - ad_h
    for size in (38, 36, 34, 32, 30, 28, 26):
        f = Font(size)
        lh = int(size * 1.55)
        wrapped = [wrap(d, p, f, tw) for p in paras]
        need = sum(len(w) for w in wrapped) * lh + (len(paras) - 1) * int(size * 0.9)
        if need <= avail:
            break
    for pi, lines in enumerate(wrapped):
        for li, line in enumerate(lines):
            justified(d, PAD, y, line, f, tw, INK, last=(li == len(lines) - 1))
            y += lh
        if pi == 0 and ad:
            y += 25
            img.paste(ad.resize((tw, int(ad.height * tw / W))), (PAD, y))
            y += int(ad.height * tw / W) + 25
        else:
            y += int(size * 0.9)

    d.rectangle([0, H - footer_h, W, H], fill=bar)
    red = hex_rgb(config.BRAND_RED)
    d.rectangle([0, H - footer_h, W, H - footer_h + 6], fill=red if is_dark(bar) or bar == (255, 255, 255) else soft(red, 0.55))
    draw_text(d, (W // 2, H - footer_h // 2), f"{config.BRAND_NAME}: {config.BRAND_TAGLINE}  ফলো করুন {config.BRAND_HANDLE}",
              Font(30, bold=True), "white" if is_dark(bar) else hex_rgb(config.BRAND_GREEN), anchor="mm")
    img.save(path, "JPEG", quality=92)


def render_post(post: dict, slug: str, photo: Image.Image | None) -> list[Path]:
    out = config.OUT_DIR / slug
    out.mkdir(parents=True, exist_ok=True)
    p1, p2 = out / "1.jpg", out / "2.jpg"
    render_cover(post, photo, p1)
    render_story(post, p2)
    return [p1, p2]
