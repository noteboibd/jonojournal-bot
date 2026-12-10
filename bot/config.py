"""All settings in one place. Most can be overridden with environment variables
(set them as GitHub Actions secrets/variables)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"
OUT_DIR = ROOT / "posts"          # rendered images (committed so Instagram can fetch them)
STATE_FILE = ROOT / "state" / "history.json"
PENDING_FILE = ROOT / "state" / "pending.json"

# ---- Brand -----------------------------------------------------------------
BRAND_NAME = (os.getenv("BRAND_NAME") or "জনজার্নাল")
BRAND_HANDLE = os.getenv("BRAND_HANDLE") or "@jonojournal"
BRAND_TAGLINE = (os.getenv("BRAND_TAGLINE") or "জানার আনন্দে।")   # slogan under the name
TIMEZONE = "Asia/Dhaka"

# ---- Where the news comes from ---------------------------------------------
# "gnews"  = FREE: headlines from national outlets via Google News, no AI, no API key.
# "claude" = paid: Claude searches, fact-checks and writes its own text (needs ANTHROPIC_API_KEY).
SOURCE_MODE = (os.getenv("SOURCE_MODE") or "gnews")
MIN_SOURCES = int((os.getenv("MIN_SOURCES") or "2"))     # outlets that must report the story
MAX_AGE_HOURS = int((os.getenv("MAX_AGE_HOURS") or "12"))
# Stories first published by these outlets get priority (partial name match).
TRUSTED_SOURCES = [
    "প্রথম আলো", "Prothom Alo", "যুগান্তর", "কালের কণ্ঠ", "সমকাল", "ইত্তেফাক", "বিবিসি", "BBC",
    "বাংলা ট্রিবিউন", "bdnews24", "বিডিনিউজ", "জাগো নিউজ", "ঢাকা পোস্ট", "বাংলাদেশ প্রতিদিন",
    "দেশ রূপান্তর", "আজকের পত্রিকা", "ডেইলি স্টার", "Daily Star", "ডয়চে ভেলে", "DW", "বাসস",
    "বণিক বার্তা", "সময়", "যমুনা", "চ্যানেল ২৪", "একাত্তর", "এনটিভি", "NTV", "আরটিভি",
]

# Only use stories that at least one trusted outlet above has published; its headline,
# article and photo are used first. Set TRUSTED_ONLY=false to allow any outlet.
TRUSTED_ONLY = (os.getenv("TRUSTED_ONLY") or "true").lower() == "true"
# Never use these (machine-translated or low-quality sites).
BLOCKED_SOURCES = ["Vietnam.vn", "vietnam.vn", "MSN", "Dailyhunt", "NewsBreak"]

# ---- Look ------------------------------------------------------------------
TEMPLATE = (os.getenv("TEMPLATE") or "paper")          # "paper" = white newspaper card, "dark" = dark card
# Colour palette. Pick one with PALETTE, or set any single colour below to override it.
#   header  = header/footer bar     page   = card background      primary = category pill, footer text
#   accent  = thin line, Swipe btn  highlight = key words of the headline
PALETTES = {
    "flag_light": dict(header="#DCF1E7", page="#F7FCF9", primary="#006A4E", accent="#F42A41", highlight="#E0384A"),
    "flag_bold":  dict(header="#006A4E", page="#FFFFFF", primary="#006A4E", accent="#F42A41", highlight="#D7263D"),
    "navy":       dict(header="#0E2A47", page="#F7F9FC", primary="#0E2A47", accent="#E63946", highlight="#D62839"),
    "classic":    dict(header="#FFFFFF", page="#FBF8F1", primary="#111111", accent="#C8102E", highlight="#C8102E"),
}
PALETTE = (os.getenv("PALETTE") or "navy")
_p = PALETTES.get(PALETTE, PALETTES["flag_bold"])
BRAND_GREEN = (os.getenv("BRAND_GREEN") or _p["primary"])
BRAND_RED = (os.getenv("BRAND_RED") or _p["accent"])
HEADER_COLOR = (os.getenv("HEADER_COLOR") or _p["header"])
PAGE_COLOR = (os.getenv("PAGE_COLOR") or _p["page"])
HIGHLIGHT_COLOR = (os.getenv("HIGHLIGHT_COLOR") or _p["highlight"])
# Use the source article's photo (credited "Image: <outlet>"). Set to "false" to always use
# a stock photo instead and avoid photo copyright risk.
USE_SOURCE_PHOTOS = (os.getenv("USE_SOURCE_PHOTOS") or "true").lower() == "true"
# Every post uses a real photo from the news outlets; a story with no photo is skipped and
# the next story is used. STOCK_PHOTOS=true would instead allow a stock photo (marked
# "প্রতীকী ছবি") as the last resort. A free Pexels key gives better stock photos: pexels.com/api
STOCK_PHOTOS = (os.getenv("STOCK_PHOTOS") or "false").lower() == "true"
PEXELS_API_KEY = (os.getenv("PEXELS_API_KEY") or "")

# ---- Sponsor ads ------------------------------------------------------------
# Put ad banners in brand/ads/ (wide image, best 1080 x 140 px, PNG or JPG). The file name is
# the sponsor's name shown in the caption, e.g. brand/ads/Walton.png -> "স্পনসর: Walton".
# Several files = they take turns. No files = no ads.
AD_HOURS = [int(h) for h in (os.getenv("AD_HOURS") or "11,16,21").split(",") if h.strip().isdigit()]  # Dhaka time
AD_SLIDES = [int(x) for x in (os.getenv("AD_SLIDES") or "1,2").split(",") if x.strip().isdigit()]  # which slides

# ---- Claude ----------------------------------------------------------------
CLAUDE_MODEL = (os.getenv("CLAUDE_MODEL") or "claude-opus-5-5")
CLAUDE_EFFORT = (os.getenv("CLAUDE_EFFORT") or "high")
# Model that rewrites stories in free/gnews mode (only used if ANTHROPIC_API_KEY is set).
REWRITE_MODEL = os.getenv("REWRITE_MODEL") or CLAUDE_MODEL   # low | medium | high
MAX_SEARCHES = int((os.getenv("MAX_SEARCHES") or "10"))  # web searches per post

# ---- Categories ------------------------------------------------------------
# key -> (Bangla label, accent colour, English hint for the search)
CATEGORIES = {
    "national":      ("জাতীয়",        "#C62828", "Bangladesh national news"),
    "international": ("আন্তর্জাতিক",   "#1565C0", "major world news"),
    "business":      ("অর্থনীতি ও বাণিজ্য", "#2E7D32", "business, economy, markets, Bangladesh and global"),
    "technology":    ("প্রযুক্তি",      "#6A1B9A", "technology, AI, gadgets, internet, telecom"),
    "sports":        ("খেলাধুলা",       "#EF6C00", "sports: cricket, football and other sports, Bangladesh and global"),
    "entertainment": ("বিনোদন",        "#AD1457", "entertainment: film, music, OTT, celebrities (no rumours)"),
    "health":        ("স্বাস্থ্য",       "#00838F", "health and medicine"),
    "science":       ("বিজ্ঞান",        "#283593", "science and space"),
    "environment":   ("পরিবেশ ও আবহাওয়া", "#558B2F", "environment, climate and Bangladesh weather"),
    "education":     ("শিক্ষা",         "#4E342E", "education, exams, admissions, scholarships in Bangladesh"),
}

# 24 slots = one post per hour (Bangladesh time, index = hour 0..23).
# Busy daytime hours get the categories people read most. Edit freely.
SCHEDULE = [
    "international", "technology", "sports", "business",       # 00-03
    "science", "health", "national", "business",                # 04-07
    "national", "technology", "sports", "international",        # 08-11
    "national", "business", "entertainment", "technology",      # 12-15
    "sports", "international", "national", "health",            # 16-19
    "entertainment", "environment", "sports", "education",      # 20-23
]
assert len(SCHEDULE) == 24 and all(c in CATEGORIES for c in SCHEDULE)

# ---- Instagram (Graph API) -------------------------------------------------
IG_USER_ID = (os.getenv("IG_USER_ID") or "")
IG_ACCESS_TOKEN = (os.getenv("IG_ACCESS_TOKEN") or "")
GRAPH_VERSION = (os.getenv("GRAPH_VERSION") or "v23.0")
# Also post to the Facebook Page (same token; it needs the pages_manage_posts permission).
FACEBOOK_POST = (os.getenv("FACEBOOK_POST") or "true").lower() == "true"
FB_PAGE_ID = (os.getenv("FB_PAGE_ID") or "")   # optional: found automatically from the token
MAX_HASHTAGS = 5   # Instagram now allows at most 5 hashtags per post

# Public base URL where posts/ images can be downloaded by Instagram.
# Default: raw GitHub URL of this (public) repo at the current commit.
def public_image_base() -> str:
    explicit = os.getenv("PUBLIC_IMAGE_BASE")
    if explicit:
        return explicit.rstrip("/")
    repo = os.getenv("GITHUB_REPOSITORY")
    sha = os.getenv("IMAGES_COMMIT_SHA") or os.getenv("GITHUB_SHA")
    if repo and sha:
        return f"https://raw.githubusercontent.com/{repo}/{sha}"
    return ""
