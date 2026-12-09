"""Stock photo fallback, so every post has a real photo even when the news article has none.

Order: Pexels (free API key, best quality, no attribution required but we credit anyway)
       -> Openverse (no key needed, Creative Commons photos that allow commercial use).
The photo is marked "প্রতীকী ছবি" (symbolic image) on the post, because it is not a photo
of the actual event."""
import io
import random
import re

import requests
from PIL import Image

from . import config

UA = {"User-Agent": "jonojournal-news-bot/1.0"}

# Bangla word (or part of a word) in the headline -> English search words.
BN_EN = {
    "ড্রোন": "drone", "ক্রিকেট": "cricket", "ফুটবল": "football", "টেস্ট": "cricket test match",
    "বিশ্বকাপ": "world cup stadium", "অলিম্পিক": "olympics", "হকি": "hockey", "টেনিস": "tennis",
    "নির্বাচন": "election ballot", "ভোট": "voting ballot box", "সংসদ": "parliament",
    "আদালত": "court gavel", "হাইকোর্ট": "court justice", "রায়": "court gavel", "পুলিশ": "police",
    "বন্যা": "flood", "ঘূর্ণিঝড়": "cyclone storm", "ভূমিকম্প": "earthquake", "আগুন": "fire",
    "অগ্নিকাণ্ড": "fire", "বৃষ্টি": "rain", "শীত": "winter fog", "গরম": "heatwave sun",
    "তাপপ্রবাহ": "heatwave", "জলবায়ু": "climate change", "নদী": "river", "দূষণ": "air pollution",
    "বায়ু": "air pollution city", "সড়ক": "road traffic", "দুর্ঘটনা": "road accident", "যানজট": "traffic jam",
    "ট্রেন": "train railway", "রেল": "railway", "মেট্রো": "metro rail", "বিমান": "airplane",
    "ফ্লাইট": "airplane airport", "জাহাজ": "cargo ship", "বন্দর": "port containers", "সেতু": "bridge",
    "ডলার": "us dollar money", "টাকা": "money banknotes", "ব্যাংক": "bank", "শেয়ার": "stock market",
    "পুঁজিবাজার": "stock market", "রপ্তানি": "export shipping containers", "আমদানি": "import cargo",
    "পোশাক": "garment factory", "তৈরি পোশাক": "garment factory", "বাজেট": "budget finance",
    "মূল্যস্ফীতি": "inflation prices", "দাম": "market prices", "চাল": "rice", "তেল": "oil",
    "গ্যাস": "gas", "বিদ্যুৎ": "electricity power lines", "জ্বালানি": "energy fuel", "সোনা": "gold",
    "মোবাইল": "smartphone", "স্মার্টফোন": "smartphone", "ইন্টারনেট": "internet", "এআই": "artificial intelligence",
    "কৃত্রিম বুদ্ধিমত্তা": "artificial intelligence", "সাইবার": "cyber security", "অ্যাপ": "mobile app",
    "স্যাটেলাইট": "satellite", "মহাকাশ": "space", "নাসা": "space rocket", "রোবট": "robot",
    "হাসপাতাল": "hospital", "ডেঙ্গু": "mosquito", "চিকিৎসা": "doctor hospital", "ভ্যাকসিন": "vaccine",
    "টিকা": "vaccine", "ক্যান্সার": "medical research", "ওষুধ": "medicine pills",
    "স্কুল": "school classroom", "বিশ্ববিদ্যালয়": "university campus", "পরীক্ষা": "exam students",
    "শিক্ষার্থী": "students", "এইচএসসি": "exam students", "এসএসসি": "exam students",
    "সিনেমা": "cinema", "চলচ্চিত্র": "film cinema", "গান": "music concert", "নাটক": "theatre stage",
    "যুদ্ধ": "war ruins", "হামলা": "conflict smoke", "শরণার্থী": "refugee camp", "রোহিঙ্গা": "refugee camp",
    "জাতিসংঘ": "united nations", "সীমান্ত": "border fence", "কূটনৈতিক": "diplomacy meeting",
    "কৃষি": "farming rice field", "কৃষক": "farmer rice field", "মাছ": "fish market", "শ্রমিক": "workers",
    "প্রবাসী": "airport travellers", "রেমিট্যান্স": "money transfer",
}

CATEGORY_QUERIES = {
    "national":      ["Dhaka city", "Dhaka street", "Bangladesh"],
    "international": ["world globe", "diplomacy meeting", "united nations"],
    "business":      ["business finance", "stock market chart", "money banknotes"],
    "technology":    ["technology", "smartphone", "computer code"],
    "sports":        ["cricket stadium", "football stadium", "sports"],
    "entertainment": ["cinema", "concert stage", "film camera"],
    "health":        ["hospital", "doctor stethoscope", "medicine"],
    "science":       ["science laboratory", "space", "microscope"],
    "environment":   ["river landscape", "forest", "climate"],
    "education":     ["classroom", "university campus", "books"],
}


def queries_for(post: dict) -> list[str]:
    qs = []
    if post.get("image_query_en"):
        qs.append(post["image_query_en"])
    text = post.get("headline_bn", "") + " " + post.get("summary_bn", "")
    hits = [en for bn, en in BN_EN.items() if bn in text]
    if hits:
        qs.append(" ".join(dict.fromkeys(" ".join(hits[:2]).split())))
        qs.extend(hits[:2])
    qs.extend(CATEGORY_QUERIES.get(post.get("category", ""), ["news"]))
    return list(dict.fromkeys(q for q in qs if q))


def _download(url: str) -> Image.Image | None:
    try:
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        return img if img.width >= 800 else None
    except Exception as e:  # noqa: BLE001
        print("  stock download failed:", e)
        return None


def _pexels(query: str):
    r = requests.get("https://api.pexels.com/v1/search", timeout=20,
                     headers={"Authorization": config.PEXELS_API_KEY},
                     params={"query": query, "orientation": "landscape", "per_page": 15})
    r.raise_for_status()
    photos = r.json().get("photos", [])
    random.shuffle(photos)
    for p in photos[:4]:
        img = _download(p["src"].get("large2x") or p["src"]["original"])
        if img:
            return img, f"{p.get('photographer', 'Pexels')}/Pexels"
    return None


def _openverse(query: str):
    r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=20,
                     params={"q": query, "license_type": "commercial,modification",
                             "aspect_ratio": "wide", "size": "large", "page_size": 20})
    r.raise_for_status()
    results = [x for x in r.json().get("results", []) if not x.get("mature")]
    random.shuffle(results)
    for x in results[:4]:
        img = _download(x["url"])
        if img:
            creator = re.sub(r"\s+", " ", x.get("creator") or "Openverse")[:30]
            lic = (x.get("license") or "").upper()
            return img, f"{creator} ({'CC ' + lic if lic and lic != 'CC0' else lic or 'CC'})"
    return None


def find_photo(post: dict) -> tuple[Image.Image, str] | None:
    """-> (image, credit) or None."""
    providers = ([_pexels] if config.PEXELS_API_KEY else []) + [_openverse]
    for q in queries_for(post)[:5]:
        for provider in providers:
            try:
                found = provider(q)
            except Exception as e:  # noqa: BLE001
                print(f"  {provider.__name__[1:]} search failed for '{q}':", e)
                continue
            if found:
                print(f"  stock photo: '{q}' from {provider.__name__[1:]}")
                return found
    return None
