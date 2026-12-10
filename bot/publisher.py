"""Find a story directly on the outlet's own website, without going through Google.

Google News links have to be "decoded" through Google, which blocks GitHub's servers after
a few requests (HTTP 429). Instead we read each outlet's own RSS feed, find the item with the
same headline, and take its direct link, photo and text from there."""
import html
import re
from urllib.parse import parse_qs, quote_plus
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

# Outlet name (as Google News shows it) -> its website. Google also tells us the website of
# each lead story (<source url=...>); those are added to this at run time.
HOMEPAGES = {
    "প্রথম আলো": "https://www.prothomalo.com", "Prothom Alo": "https://www.prothomalo.com",
    "bdnews24.com": "https://bangla.bdnews24.com", "বিডিনিউজ": "https://bangla.bdnews24.com",
    "কালের কণ্ঠ": "https://www.kalerkantho.com", "যুগান্তর": "https://www.jugantor.com",
    "সমকাল": "https://samakal.com", "ইত্তেফাক": "https://www.ittefaq.com.bd",
    "বাংলা ট্রিবিউন": "https://www.banglatribune.com", "জাগো নিউজ": "https://www.jagonews24.com",
    "ঢাকা পোস্ট": "https://www.dhakapost.com", "বাংলাদেশ প্রতিদিন": "https://www.bd-pratidin.com",
    "দেশ রূপান্তর": "https://www.deshrupantor.com", "আজকের পত্রিকা": "https://www.ajkerpatrika.com",
    "ডেইলি স্টার": "https://bangla.thedailystar.net", "বণিক বার্তা": "https://bonikbarta.com",
    "BBC": "https://www.bbc.com/bengali", "বিবিসি": "https://www.bbc.com/bengali",
    "ডয়চে ভেলে": "https://www.dw.com/bn", "DW": "https://www.dw.com/bn",
}
# Feeds we already know, so no discovery is needed.
KNOWN_FEEDS = {
    "https://www.bbc.com/bengali": ["https://feeds.bbci.co.uk/bengali/rss.xml"],
    "https://www.dw.com/bn": ["https://rss.dw.com/rdf/rss-bn-all"],
    "https://www.prothomalo.com": ["https://www.prothomalo.com/feed/"],
}
COMMON_PATHS = ["/feed", "/feed/", "/rss.xml", "/rss", "/rss/rss.xml", "/feed/rss.xml", "/rss/latest-rss.xml"]

_feed_cache: dict[str, list[dict]] = {}
_feed_url_cache: dict[str, list[str]] = {}
ALT = re.compile(r'<link[^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]*>', re.I)
HREF = re.compile(r'href=["\']([^"\']+)["\']', re.I)
IMG = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.I)
TAG = re.compile(r"<[^>]+>")


def remember_homepage(source: str, url: str):
    if source and url and source not in HOMEPAGES:
        HOMEPAGES[source] = url.rstrip("/")


def homepage(source: str) -> str:
    if source in HOMEPAGES:
        return HOMEPAGES[source]
    s = source.lower().replace(" ", "")
    for name, url in HOMEPAGES.items():
        n = name.lower().replace(" ", "")
        if n in s or s in n:
            return url
    if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", s):      # the source name is a domain
        return "https://" + s
    return ""


def _get(url: str, timeout: int = 20) -> requests.Response | None:
    try:
        r = requests.get(url, headers=UA, timeout=timeout)
        return r if r.ok else None
    except Exception:  # noqa: BLE001
        return None


def feed_urls(home: str) -> list[str]:
    if home in _feed_url_cache:
        return _feed_url_cache[home]
    urls = list(KNOWN_FEEDS.get(home, []))
    r = _get(home)
    if r is not None:
        for tag in ALT.findall(r.text):
            m = HREF.search(tag)
            if m:
                urls.append(urljoin(home + "/", html.unescape(m.group(1))))
    root = f"{urlparse(home).scheme}://{urlparse(home).netloc}"
    urls += [root + p for p in COMMON_PATHS]
    _feed_url_cache[home] = list(dict.fromkeys(urls))
    return _feed_url_cache[home]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_items(xml_text: str) -> list[dict]:
    """RSS or Atom -> [{title, link, image, text}]"""
    root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    items = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        title = link = image = ""
        texts = []
        for ch in el:
            name = _local(ch.tag)
            if name == "title":
                title = TAG.sub("", html.unescape(ch.text or "")).strip()
            elif name == "link":
                link = (ch.text or ch.get("href") or "").strip() or link
            elif name == "image" and (ch.text or "").startswith("http"):
                image = image or ch.text.strip()
            elif name in ("content", "thumbnail") and ch.get("url"):
                image = image or ch.get("url")
            elif name == "enclosure" and (ch.get("type") or "").startswith("image"):
                image = image or ch.get("url", "")
            elif name in ("description", "encoded", "summary", "content"):
                raw = html.unescape(ch.text or "")
                if not image and IMG.search(raw):
                    image = IMG.search(raw).group(1)
                texts.append(re.sub(r"\s+", " ", TAG.sub(" ", raw)).strip())
            if name == "group":                       # <media:group><media:content url=...>
                for g in ch:
                    if g.get("url") and not image:
                        image = g.get("url")
        if title and link:
            items.append({"title": title, "link": link, "image": image,
                          "text": max(texts, key=len) if texts else ""})
    return items


def items_for(source: str) -> list[dict]:
    home = homepage(source)
    if not home:
        return []
    if home in _feed_cache:
        return _feed_cache[home]
    found = []
    for url in feed_urls(home)[:8]:
        r = _get(url)
        if r is None or "<" not in r.text[:200]:
            continue
        try:
            found = parse_items(r.text)
        except ET.ParseError:
            continue
        if found:
            break
    _feed_cache[home] = found
    return found


def find(source: str, title: str) -> dict | None:
    """The outlet's own feed item for this headline, or None."""
    from .gnews import similar
    best, score = None, 0.0
    for it in items_for(source):
        s = similar(title, it["title"])
        if s > score:
            best, score = it, s
    return best if score >= 0.55 else None


BING_LEFT = 20   # Bing searches allowed per run


def real_link(link: str) -> str:
    """Bing wraps links as .../apiclick.aspx?...&url=<real url>; unwrap them."""
    if "bing.com" in link and "url=" in link:
        q = parse_qs(urlparse(link).query)
        if q.get("url"):
            return q["url"][0]
    return link


def bing_find(title: str, source: str = "") -> dict | None:
    """Search Bing News for the exact headline; -> the matching item with a direct link."""
    global BING_LEFT
    if BING_LEFT <= 0:
        return None
    BING_LEFT -= 1
    from .gnews import similar
    r = _get(f"https://www.bing.com/news/search?q={quote_plus(title)}&format=rss&setlang=bn")
    if r is None:
        return None
    try:
        items = parse_items(r.text)
    except ET.ParseError:
        return None
    home = homepage(source)
    domain = urlparse(home).netloc.replace("www.", "") if home else ""
    best, score = None, 0.0
    for it in items:
        it["link"] = real_link(it["link"])
        sc = similar(title, it["title"]) + (0.2 if domain and domain in it["link"] else 0)
        if sc > score:
            best, score = it, sc
    return best if score >= 0.55 else None


def locate(source: str, title: str) -> tuple[dict | None, str]:
    """-> (item, how): the outlet's own feed first, then Bing News."""
    it = find(source, title)
    if it:
        return it, "feed"
    it = bing_find(title, source)
    return (it, "bing") if it else (None, "")


def check(sources: list[str]):
    """Diagnostics for the log: which outlets' feeds can be read from GitHub."""
    for src in sources:
        items = items_for(src)
        print(f"{'OK  ' if items else 'FAIL'} feed {src:14} {len(items):3} items  {homepage(src)}")
    r = _get("https://www.bing.com/news/search?q=%E0%A6%AC%E0%A6%BE%E0%A6%82%E0%A6%B2%E0%A6%BE%E0%A6%A6%E0%A7%87%E0%A6%B6&format=rss")
    n = len(parse_items(r.text)) if r is not None and "<rss" in r.text[:500] else 0
    print(f"{'OK  ' if n else 'FAIL'} bing news  {n} items")
