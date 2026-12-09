"""Step 5: publish a 2-image carousel through the Instagram Graph API.

Needs an Instagram Professional (Business/Creator) account linked to a Facebook Page,
IG_USER_ID and a long-lived IG_ACCESS_TOKEN with instagram_basic +
instagram_content_publish permissions. Images must be public JPEG URLs."""
import time

import requests

from . import config

API = f"https://graph.facebook.com/{config.GRAPH_VERSION}"


def _post(path: str, **data) -> dict:
    data["access_token"] = config.IG_ACCESS_TOKEN
    r = requests.post(f"{API}/{path}", data=data, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram API error {r.status_code}: {r.text}")
    return r.json()


def _wait_ready(container_id: str, timeout_s: int = 180):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        r = requests.get(f"{API}/{container_id}",
                         params={"fields": "status_code", "access_token": config.IG_ACCESS_TOKEN},
                         timeout=30).json()
        status = r.get("status_code")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"Instagram could not process media {container_id}: {r}")
        time.sleep(5)
    raise TimeoutError(f"media {container_id} not ready after {timeout_s}s")


def publish_carousel(image_urls: list[str], caption: str) -> str:
    children = []
    for url in image_urls:
        item = _post(f"{config.IG_USER_ID}/media", image_url=url, is_carousel_item="true")
        children.append(item["id"])
    for cid in children:
        _wait_ready(cid)
    carousel = _post(f"{config.IG_USER_ID}/media", media_type="CAROUSEL",
                     children=",".join(children), caption=caption[:2200])
    _wait_ready(carousel["id"])
    published = _post(f"{config.IG_USER_ID}/media_publish", creation_id=carousel["id"])
    return published["id"]


def build_caption(post: dict) -> str:
    tags = []
    for t in post.get("hashtags", []):
        t = t.strip().lstrip("#").replace(" ", "")
        if t and t not in tags:
            tags.append(t)
    tags = tags[: config.MAX_HASHTAGS]
    return post["caption_bn"].strip() + "\n\n" + " ".join("#" + t for t in tags)
