"""Find the original article behind a Google News link and read it:
real URL, main photo (og:image), and the article text (used only as input for the
AI rewrite; it is never posted word for word)."""
import io
import re

import requests
import trafilatura
from PIL import Image

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


def real_url(google_news_link: str) -> str | None:
    if "news.google.com" not in (google_news_link or ""):
        return google_news_link
    try:
        from googlenewsdecoder import gnewsdecoder
        res = gnewsdecoder(google_news_link, interval=1)
        return res.get("decoded_url") if res.get("status") else None
    except Exception as e:  # noqa: BLE001
        print("decode failed:", e)
        return None


def read(url: str) -> dict:
    """-> {url, text, image_url, sitename}; fields may be empty."""
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    doc = trafilatura.bare_extraction(r.text, url=url, with_metadata=True)
    doc = (doc.as_dict() if hasattr(doc, "as_dict") else doc) or {}
    return {
        "url": url,
        "text": (doc.get("text") or "").strip(),
        "image_url": doc.get("image") or _meta_image(r.text),
        "sitename": doc.get("sitename") or "",
    }


META_IMG = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)(?::src)?["\'][^>]*content=["\']([^"\']+)'
    r'|<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\'](?:og:image|twitter:image)', re.I)


def _meta_image(html: str) -> str:
    m = META_IMG.search(html or "")
    return (m.group(1) or m.group(2)) if m else ""


def download_image(url: str) -> Image.Image | None:
    if not url:
        return None
    try:
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        return img if img.width >= 400 else None   # skip logos / tiny thumbnails
    except Exception as e:  # noqa: BLE001
        print("image download failed:", e)
        return None
