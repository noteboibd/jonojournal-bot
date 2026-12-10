"""FREE news source: Google News RSS (Bangladesh edition, Bangla).

Google News collects headlines from all national outlets (Prothom Alo, Jugantor,
Kaler Kantho, Samakal, BBC Bangla, bdnews24, Jago News, Dhaka Post ...) and groups
the same story from different outlets together. We use that grouping as a simple
fact-check: a story is posted only if at least MIN_SOURCES different outlets report it.

No AI and no API key needed. We only use the headline + outlet name (credited),
never the outlets' photos or article text."""
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import requests

from . import config

BASE = "https://news.google.com/rss"
EDITION = "hl=bn&gl=BD&ceid=BD:bn"

# category -> Google News feed (topic sections, or a search for the ones without a section)
FEEDS = {
    "national":      f"{BASE}/headlines/section/topic/NATION?{EDITION}",
    "international": f"{BASE}/headlines/section/topic/WORLD?{EDITION}",
    "business":      f"{BASE}/headlines/section/topic/BUSINESS?{EDITION}",
    "technology":    f"{BASE}/headlines/section/topic/TECHNOLOGY?{EDITION}",
    "sports":        f"{BASE}/headlines/section/topic/SPORTS?{EDITION}",
    "entertainment": f"{BASE}/headlines/section/topic/ENTERTAINMENT?{EDITION}",
    "health":        f"{BASE}/headlines/section/topic/HEALTH?{EDITION}",
    "science":       f"{BASE}/headlines/section/topic/SCIENCE?{EDITION}",
    "environment":   f"{BASE}/search?q={quote_plus('আবহাওয়া OR পরিবেশ OR জলবায়ু when:1d')}&{EDITION}",
    "education":     f"{BASE}/search?q={quote_plus('শিক্ষা OR পরীক্ষা OR বিশ্ববিদ্যালয় when:1d')}&{EDITION}",
}

HASHTAGS = {
    "national": ["বাংলাদেশ", "জাতীয়", "সংবাদ"],
    "international": ["আন্তর্জাতিক", "বিশ্ব", "সংবাদ"],
    "business": ["অর্থনীতি", "বাণিজ্য", "সংবাদ"],
    "technology": ["প্রযুক্তি", "Tech", "সংবাদ"],
    "sports": ["খেলাধুলা", "ক্রিকেট", "ফুটবল"],
    "entertainment": ["বিনোদন", "সংবাদ"],
    "health": ["স্বাস্থ্য", "সংবাদ"],
    "science": ["বিজ্ঞান", "সংবাদ"],
    "environment": ["পরিবেশ", "আবহাওয়া", "সংবাদ"],
    "education": ["শিক্ষা", "সংবাদ"],
}

ITEM_IN_DESC = re.compile(r'<a\b([^>]*)>(.*?)</a>(?:&nbsp;|\s|\xa0)*<font[^>]*>(.*?)</font>', re.S)
HREF = re.compile(r'href="([^"]*)"')
TOKEN = re.compile(r"[ঀ-৿A-Za-z0-9]+")
UA = {"User-Agent": "Mozilla/5.0 (news-card-bot)"}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text or ""))).strip()


def _strip_source(title: str, source: str) -> str:
    suffix = f" - {source}"
    return title[: -len(suffix)].strip() if source and title.endswith(suffix) else title.strip()


def similar(a: str, b: str) -> float:
    ta = {t for t in TOKEN.findall(a.lower()) if len(t) > 1}
    tb = {t for t in TOKEN.findall(b.lower()) if len(t) > 1}
    return len(ta & tb) / max(1, min(len(ta), len(tb)))


def parse_feed(xml_text: str, category: str) -> list[dict]:
    stories = []
    for item in ET.fromstring(xml_text).iter("item"):
        source_el = item.find("source")
        source = (source_el.text or "").strip() if source_el is not None else ""
        if source_el is not None:
            from .publisher import remember_homepage
            remember_homepage(source, source_el.get("url", ""))
        title = _strip_source(_clean(item.findtext("title")), source)
        try:
            published = parsedate_to_datetime(item.findtext("pubDate"))
        except (TypeError, ValueError):
            published = datetime.now(timezone.utc)
        # Same story from other outlets, listed inside the description
        coverage = [{"source": source, "title": title, "link": item.findtext("link")}]
        for attrs, t, s in ITEM_IN_DESC.findall(item.findtext("description") or ""):
            m = HREF.search(attrs)
            link = m.group(1) if m else ""
            t, s = _clean(t), _clean(s)
            t = _strip_source(t, s)
            if s and s not in {c["source"] for c in coverage}:
                coverage.append({"source": s, "title": t, "link": html.unescape(link or "")})
        stories.append({"category": category, "headline_bn": title, "source": source,
                        "link": item.findtext("link"), "published": published, "coverage": coverage})
    return stories


def fetch(category: str) -> list[dict]:
    import time
    for attempt in range(3):          # Google answers 429 when asked too often: wait and retry
        r = requests.get(FEEDS[category], headers=UA, timeout=30)
        if r.status_code != 429:
            break
        time.sleep(20 * (attempt + 1))
    r.raise_for_status()
    time.sleep(2)                     # be gentle with Google between feeds
    return parse_feed(r.text, category)


def is_trusted(source: str) -> bool:
    s = source.lower().replace(" ", "")
    return any(t.lower().replace(" ", "") in s for t in config.TRUSTED_SOURCES)


def is_blocked(source: str) -> bool:
    s = source.lower().replace(" ", "")
    return any(b.lower().replace(" ", "") in s for b in config.BLOCKED_SOURCES)


def lead_with_trusted(s: dict) -> dict | None:
    """Drop blocked outlets and put trusted ones first; the first trusted outlet's headline,
    link and name become the story's. None if no trusted outlet (with TRUSTED_ONLY)."""
    coverage = [c for c in s["coverage"] if c["source"] and not is_blocked(c["source"])]
    trusted = [c for c in coverage if is_trusted(c["source"])]
    if config.TRUSTED_ONLY and not trusted:
        return None
    coverage = trusted + [c for c in coverage if c not in trusted]
    if not coverage:
        return None
    lead = coverage[0]
    if not lead.get("link") and lead["source"] == s["source"]:
        lead["link"] = s["link"]
    return {**s, "coverage": coverage, "source": lead["source"], "headline_bn": lead["title"] or s["headline_bn"],
            "link": lead.get("link") or s["link"]}


def rank_stories(category: str, recent_headlines: list[str], stories: list[dict] | None = None) -> list[dict]:
    """Usable stories, best first: reported by MIN_SOURCES+ outlets, fresh, not posted before."""
    stories = fetch(category) if stories is None else stories
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=config.MAX_AGE_HOURS)
    scored = []
    for s in stories:
        s = lead_with_trusted(s)
        if s is None:
            continue
        n_sources = len({c["source"] for c in s["coverage"]})
        if s["published"] < cutoff or n_sources < config.MIN_SOURCES:
            continue
        if len(s["headline_bn"]) < 15 or not re.search(r"[\u0980-\u09FF]", s["headline_bn"]):
            continue   # skip very short / non-Bangla headlines
        if any(similar(s["headline_bn"], h) >= 0.6 for h in recent_headlines):
            continue   # already posted
        age_h = (now - s["published"]).total_seconds() / 3600
        scored.append((n_sources * 2 + (3 if is_trusted(s["source"]) else 0) - age_h * 0.5, s))
    return [s for _, s in sorted(scored, key=lambda x: -x[0])]


def pick_story(category: str, recent_headlines: list[str], stories: list[dict] | None = None) -> dict | None:
    ranked = rank_stories(category, recent_headlines, stories)
    return ranked[0] if ranked else None


def to_post(story: dict) -> dict:
    coverage = story["coverage"][:4]
    others = [c["source"] for c in coverage[1:]]
    n = len(story["coverage"])
    sub = (f"{story['source']}সহ {str(n).translate(BN)}টি সংবাদমাধ্যমে প্রকাশিত"
           if n > 1 else f"প্রকাশ করেছে {story['source']}")
    caption = (
        f"{story['headline_bn']}\n\n"
        f"📰 সূত্র: {story['source']}"
        + (f"\n✅ আরও প্রকাশ করেছে: {', '.join(others)}" if others else "")
        + "\n\nবিস্তারিত পড়ুন মূল সংবাদমাধ্যমে। প্রতি ঘণ্টার খবর পেতে ফলো করুন "
        + config.BRAND_HANDLE
    )
    return {
        "category": story["category"],
        "headline_bn": story["headline_bn"],
        "subheadline_bn": sub,
        "coverage": coverage,
        "caption_bn": caption,
        "hashtags": HASHTAGS.get(story["category"], ["সংবাদ"]) + ["বাংলাদেশ", "বাংলাখবর"],
        "sources": [{"name": c["source"], "url": story["link"] if i == 0 else ""} for i, c in enumerate(coverage)],
    }


BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def check_feeds():
    """Test one Google feed (more would use up Google's limit) and the outlets' own feeds."""
    from . import publisher
    publisher.check(["প্রথম আলো", "bdnews24.com", "কালের কণ্ঠ", "যুগান্তর", "সমকাল", "ইত্তেফাক",
                     "বাংলা ট্রিবিউন", "জাগো নিউজ", "ঢাকা পোস্ট", "বাংলাদেশ প্রতিদিন", "BBC", "ডয়চে ভেলে"])
    for cat in ["national"]:
        try:
            stories = fetch(cat)
            multi = sum(1 for s in stories if len(s["coverage"]) >= config.MIN_SOURCES)
            print(f"OK   {cat:14} {len(stories):3} stories, {multi:3} with {config.MIN_SOURCES}+ outlets")
        except Exception as e:   # noqa: BLE001
            print(f"FAIL {cat:14} {e}")
