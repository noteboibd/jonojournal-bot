"""Post the same 2 images + caption to the Facebook Page as one multi-photo post.

Uses the same token as Instagram (IG_ACCESS_TOKEN), which must also have the
pages_manage_posts permission. The Page is found automatically: the Page linked to
IG_USER_ID, or FB_PAGE_ID if you set it."""
import json

import requests

from . import config

API = f"https://graph.facebook.com/{config.GRAPH_VERSION}"


def _check(r: requests.Response) -> dict:
    if not r.ok:
        raise RuntimeError(f"Facebook API error {r.status_code}: {r.text}")
    return r.json()


def find_page() -> tuple[str, str]:
    """-> (page_id, page_access_token)"""
    data = _check(requests.get(f"{API}/me/accounts", timeout=30, params={
        "fields": "id,name,access_token,instagram_business_account",
        "access_token": config.IG_ACCESS_TOKEN})).get("data", [])
    if not data:
        raise RuntimeError("The token can see no Facebook Page (needs pages_show_list and the Page assigned).")
    for p in data:
        if config.FB_PAGE_ID and p["id"] == config.FB_PAGE_ID:
            return p["id"], p["access_token"]
    for p in data:
        if (p.get("instagram_business_account") or {}).get("id") == config.IG_USER_ID:
            return p["id"], p["access_token"]
    return data[0]["id"], data[0]["access_token"]


def publish_photos(image_urls: list[str], caption: str) -> str:
    page_id, token = find_page()
    media = []
    for url in image_urls:   # upload each photo unpublished, then attach them all to one post
        photo = _check(requests.post(f"{API}/{page_id}/photos", timeout=120,
                                     data={"url": url, "published": "false", "access_token": token}))
        media.append({"media_fbid": photo["id"]})
    post = _check(requests.post(f"{API}/{page_id}/feed", timeout=60, data={
        "message": caption, "attached_media": json.dumps(media), "access_token": token}))
    return post["id"]
