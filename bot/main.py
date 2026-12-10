"""Hourly pipeline.

  python -m bot.main generate   # pick category -> research + fact-check -> 2 images -> state/pending.json
  python -m bot.main publish    # post pending.json to Instagram, record it in state/history.json
  python -m bot.main demo       # render sample images only (no API calls), for checking the design
  python -m bot.main check      # test the Google News feeds (free mode)

Between generate and publish the GitHub workflow commits the images so they get a public URL."""
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config
from .render import render_post

MAX_ATTEMPTS = 2   # try a second story if the first fails fact-check


DECODES_LEFT = 3   # Google link decodes allowed per run (Google blocks more)
RECENT_PHOTOS: set[str] = set()   # photos used lately: a repeated one is a site's default image


def load_history() -> list[dict]:
    if config.STATE_FILE.exists():
        return json.loads(config.STATE_FILE.read_text(encoding="utf-8"))
    return []


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def claude_post(category: str, recent: list[str]) -> dict | None:
    
    rejected = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        post = research_story(category, recent, avoid=rejected)
        ok, why = passes_quality_gate(post)
        print(f"attempt {attempt}: {post.get('headline_bn')!r} -> {why}")
        if ok:
            return post
        rejected.append(post.get("headline_bn") or "(empty)")
    return None


def gnews_post(category: str, recent: list[str]) -> dict | None:
    from . import gnews

    # This hour's category first; if it has nothing new and verified, try the others.
    import time
    deadline = time.time() + 9 * 60          # give up after 9 minutes rather than run forever
    order = [category] + [c for c in dict.fromkeys(config.SCHEDULE) if c != category]
    for cat in order:
        if time.time() > deadline:
            print("Time limit reached.")
            break
        try:
            ranked = gnews.rank_stories(cat, recent)
        except Exception as e:  # noqa: BLE001  (one broken feed must not stop the run)
            print(f"{cat}: feed error {e}")
            continue
        if not ranked:
            print(f"{cat}: nothing new with {config.MIN_SOURCES}+ outlets")
        for story in ranked[:6]:
            print(f"{cat}: {story['headline_bn']!r} ({story['source']}, {len(story['coverage'])} outlets)")
            if config.TEMPLATE != "paper":
                return gnews.to_post(story)
            post = paper_post(story)
            if post:
                return post
    return None


def paper_post(story: dict) -> dict | None:
    """Newspaper template: open the original article, get its photo, rewrite the text."""
    import os

    from . import article, gnews

    # Find the story on the outlets' own websites (via their RSS feeds; Google's links are only
    # a last resort because Google blocks GitHub after a few requests). Stop as soon as we have
    # the article text and a REAL news photo.
    from . import publisher
    global DECODES_LEFT
    url, text, photo_url, photo_source = None, "", "", ""
    for i, c in enumerate(story["coverage"][:5]):
        item, how = publisher.locate(c["source"], c["title"])
        u = item["link"] if item else None
        if not u and DECODES_LEFT > 0 and (c.get("link") or i == 0):
            DECODES_LEFT -= 1
            u = article.real_url(c.get("link") or story["link"])
        if not u:
            print(f"  {c['source']}: article not found")
            continue
        try:
            a = article.read(u)
        except Exception as e:  # noqa: BLE001
            print(f"  {c['source']}: could not read the page ({e})")
            a = {"text": "", "image_url": ""}
        if item and len(item["text"]) > len(a["text"]):
            a["text"] = item["text"]               # some feeds carry the whole article
        img = a["image_url"] or (item["image"] if item else "")
        print(f"  {c['source']}: found via {how or 'google'}, text {len(a['text'])} chars, "
              f"photo {'yes' if img else 'no'}")
        url = url or u
        if len(text) < 300 and len(a["text"]) > len(text):
            text = a["text"]
        if (not photo_url and config.USE_SOURCE_PHOTOS and img and img not in RECENT_PHOTOS
                and article.download_image(img)):
            photo_url, photo_source = img, c["source"]
        if len(text) >= 300 and (photo_url or not config.USE_SOURCE_PHOTOS):
            break
    post = gnews.to_post(story)
    if len(text) < 300:
        print("  skipped: could not read the article")
        return None
    if not photo_url and not config.STOCK_PHOTOS:
        print("  skipped: no real photo at any outlet")
        return None
    post.update(source=story["source"], url=url or "", highlight="", image_credit="")

    r = None
    if os.getenv("ANTHROPIC_API_KEY"):
        from .rewrite import rewrite
        try:
            r = rewrite(story, text)
            if r is None:
                print("  skipped: Claude says the article is not a usable news story")
                return None
        except Exception as e:  # noqa: BLE001
            print("  rewrite failed, using the free summary:", e)
    if r:
        post.update(headline_bn=r["headline_bn"], highlight=r["highlight"], summary_bn=r["summary_bn"],
                    body_bn=r["body_bn"], teaser_bn=r["teaser_bn"], image_query_en=r.get("image_query_en", ""),
                    hashtags=r["hashtags"] + post["hashtags"])
    else:
        from .summary import summarize
        sm = summarize(text)
        if not sm:
            print("  skipped: article too short for a summary")
            return None
        _, paras = sm
        post.update(summary_bn=post["subheadline_bn"], body_bn=paras)   # e.g. "প্রথম আলোসহ ৪টি সংবাদমাধ্যমে প্রকাশিত"

    post["photo_url"] = photo_url
    post["image_credit"] = photo_source if photo_url else ""
    post["caption_bn"] = paper_caption(post)
    return post


def add_sponsor(post: dict, now: datetime, history: list[dict]):
    """Give the day its AD_HOURS-many sponsor posts. An ad slot that was missed (GitHub ran
    late, or no story that hour) is made up with the next post, so the day still gets all of them."""
    ads = sorted(p for p in (config.ROOT / "brand" / "ads").glob("*")
                 if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    if not ads:
        return
    today = now.date().isoformat()
    done = sum(1 for h in history if h.get("sponsor") and h.get("time", "").startswith(today))
    due = sum(1 for h in config.AD_HOURS if h <= now.hour)
    if done >= due:
        return
    if history and history[-1].get("sponsor"):
        return   # never two ads in a row: the missed one goes on the post after next
    ad = ads[(now.toordinal() * len(config.AD_HOURS) + done) % len(ads)]   # sponsors take turns
    sponsor = ad.stem.replace("_", " ").replace("-", " ").strip()
    post["ad_file"] = str(ad.relative_to(config.ROOT))
    post["sponsor"] = sponsor
    post["caption_bn"] = post.get("caption_bn", "").rstrip() + f"\n\n📢 স্পনসর: {sponsor}"
    print(f"  sponsor ad {done + 1} of {len(config.AD_HOURS)} today:", ad.name)


def paper_caption(post: dict) -> str:
    teaser = post.get("teaser_bn") or post["headline_bn"]
    others = [c["source"] for c in post.get("coverage", [])[1:]]
    lines = [teaser, "", "বিস্তারিত পড়ুন পরের স্লাইডে 👉", "",
             f"{config.BRAND_NAME} | {config.BRAND_TAGLINE}", f"Follow {config.BRAND_HANDLE} for more!", ""]
    lines.append(f"সূত্র: {post['source']}" + (f" (আরও প্রকাশ করেছে: {', '.join(others)})" if others else ""))
    if post.get("url"):
        lines.append(f"Source: {post['url']}")
    return "\n".join(lines)


def generate():
    now = datetime.now(ZoneInfo(config.TIMEZONE))
    category = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else config.SCHEDULE[now.hour]
    history = load_history()
    # The schedule runs twice an hour because GitHub often skips or delays runs; post only
    # if the last post is 40+ minutes old (manual runs always post).
    if history and os.getenv("GITHUB_EVENT_NAME") == "schedule":
        last = datetime.fromisoformat(history[-1]["time"])
        if (now - last).total_seconds() < 40 * 60:
            print(f"Last post was at {last:%H:%M}; waiting for the next slot.")
            config.PENDING_FILE.unlink(missing_ok=True)
            return
    recent = [h["headline"] for h in history[-100:]]
    RECENT_PHOTOS.update(h["photo_url"] for h in history[-200:] if h.get("photo_url"))
    print(f"[{now:%Y-%m-%d %H:%M}] mode = {config.SOURCE_MODE}, category = {category}")

    post = (claude_post if config.SOURCE_MODE == "claude" else gnews_post)(category, recent)
    if not post:
        print("No verified story this hour; skipping (better than posting something wrong).")
        config.PENDING_FILE.unlink(missing_ok=True)
        return
    category = post["category"]

    slug = f"{now:%Y/%m/%d/%H}-{category}"
    add_sponsor(post, now, history)
    if config.TEMPLATE == "paper":
        from .article import download_image
        from .render_paper import render_post as render_paper

        if "body_bn" not in post:   # posts from the AI (claude) mode
            post.update(summary_bn=post.get("subheadline_bn", ""), body_bn=post["key_points_bn"],
                        source=post["sources"][0]["name"], highlight=post.get("highlight", ""))
        photo = download_image(post.get("photo_url", ""))
        if photo is None and config.STOCK_PHOTOS:   # last resort: stock photo, marked "প্রতীকী ছবি"
            from .stock import find_photo
            found = find_photo(post)
            if found:
                photo, credit = found
                post.update(image_credit=credit, photo_symbolic=True)
            else:
                post["image_credit"] = ""
        images = render_paper(post, slug, photo)
    else:
        images = render_post(post, slug)
    post["slug"] = slug
    post["images"] = [str(p.relative_to(config.ROOT)) for p in images]
    save_json(config.PENDING_FILE, post)
    print("Saved", post["images"])


def publish():
    from .instagram import build_caption, publish_carousel

    if not config.PENDING_FILE.exists():
        print("Nothing pending.")
        return
    post = json.loads(config.PENDING_FILE.read_text(encoding="utf-8"))
    caption = build_caption(post)
    media_id = fb_id = None
    errors: list[str] = []
    if config.IG_USER_ID and config.IG_ACCESS_TOKEN:
        base = config.public_image_base()
        if not base:
            raise SystemExit("No public image URL: set PUBLIC_IMAGE_BASE or run inside GitHub Actions.")
        urls = [f"{base}/{p}" for p in post["images"]]
        try:
            media_id = publish_carousel(urls, caption)
            print("Published to Instagram, media id", media_id)
        except Exception as e:  # noqa: BLE001
            errors.append(f"Instagram: {e}")
        if config.FACEBOOK_POST:
            from .facebook import publish_photos
            try:
                fb_id = publish_photos(urls, caption)
                print("Published to Facebook, post id", fb_id)
            except Exception as e:  # noqa: BLE001
                errors.append(f"Facebook: {e}")
        for err in errors:
            print("FAILED", err)
        if not media_id and not fb_id:
            raise SystemExit("Nothing was published.")
    else:
        print("DRY RUN (no IG_USER_ID / IG_ACCESS_TOKEN). Caption would be:\n" + caption)

    history = load_history()
    history.append({
        "time": datetime.now(ZoneInfo(config.TIMEZONE)).isoformat(timespec="minutes"),
        "category": post["category"],
        "headline": post["headline_bn"],
        "sources": [s["url"] for s in post["sources"]],
        "images": post["images"],
        "instagram_id": media_id,
        "facebook_id": fb_id,
        "sponsor": post.get("sponsor", ""),
        "photo_url": post.get("photo_url", ""),
    })
    save_json(config.STATE_FILE, history[-500:])
    config.PENDING_FILE.unlink()
    if errors:   # one of the two failed: mark the run red so you notice (the other one was posted)
        raise SystemExit("Posted only partly: " + " | ".join(errors))


def demo():
    sample = {
        "category": "technology",
        "headline_bn": "দেশে 5G সেবার পরীক্ষামূলক কার্যক্রম শুরু, প্রথম ধাপে আট বিভাগীয় শহর",
        "subheadline_bn": "নিয়ন্ত্রক সংস্থা জানিয়েছে, আগামী বছরের মধ্যে জেলা শহরগুলোতেও এই সেবা পৌঁছাবে।",
        "key_points_bn": [
            "প্রথম ধাপে ঢাকা, চট্টগ্রামসহ আটটি বিভাগীয় শহরে সেবা মিলবে",
            "গ্রাহকদের নতুন সিম কিনতে হবে না, তবে ফাইভজি সমর্থিত ফোন লাগবে",
            "প্যাকেজের দাম এখনো চূড়ান্ত হয়নি বলে জানিয়েছে অপারেটররা",
            "এটি নমুনা তথ্য: ডিজাইন দেখার জন্য তৈরি, সত্যিকারের খবর নয়",
        ],
        "sources": [{"name": "BBC বাংলা", "url": "https://example.com"},
                    {"name": "The Daily Star", "url": "https://example.org"}],
    }
    for p in render_post(sample, "demo"):
        print("wrote", p)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "generate"
    if cmd == "check":
        from .gnews import check_feeds
        check_feeds()
    else:
        {"generate": generate, "publish": publish, "demo": demo}[cmd]()
