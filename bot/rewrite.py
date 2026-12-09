"""Rewrite a news story in our own words with Claude (no web search, so it is cheap).

Input: the original article text + headlines from the other outlets that reported it.
Output: our headline (with a phrase to highlight in blue), a one-line summary,
2-3 short paragraphs for slide 2, and a caption teaser. Only facts from the input are used."""
import json

import anthropic

from . import config

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["usable", "headline_bn", "highlight", "summary_bn", "body_bn", "teaser_bn", "hashtags", "image_query_en"],
    "properties": {
        "usable": {"type": "boolean"},
        "headline_bn": {"type": "string"},
        "highlight": {"type": "string"},
        "summary_bn": {"type": "string"},
        "body_bn": {"type": "array", "items": {"type": "string"}},
        "teaser_bn": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "image_query_en": {"type": "string"},
    },
}

SYSTEM = """You are a sub-editor at a Bangla Instagram news page in Bangladesh. You rewrite news
from other outlets in your own words for two image slides. Rules:
- Use ONLY facts stated in the article text or the other outlets' headlines. Never add facts,
  numbers, names or quotes that are not there. Keep numbers, names and dates exactly as given.
- Claims by a person or party must stay attributed ("...বলে জানিয়েছেন / দাবি করেছেন").
- Write fresh sentences; do not copy whole sentences from the article.
- Standard Bangladeshi Bangla, neutral news tone, Bangla digits (০-৯), no emoji, no clickbait.
- headline_bn: max 70 characters.
- highlight: the 2-4 most important consecutive words of headline_bn, copied exactly from it
  (shown in blue on the image).
- summary_bn: one sentence, max 140 characters, adding the most important context.
- body_bn: 2 or 3 short paragraphs, 120-170 words in total, telling the story clearly.
- teaser_bn: one catchy but honest sentence for the caption, max 100 characters.
- hashtags: 3 short tags without '#'.
- image_query_en: 2-4 English words to search a stock photo that fits the story's subject
  (things or places, e.g. "drone night sky", "cricket stadium", "garment factory workers").
  No names of people.
- Set usable=false if the text is not a real news story (an advert, a list page, an error page,
  or too little information to write the post)."""


def rewrite(story: dict, article_text: str) -> dict | None:
    others = "\n".join(f"- {c['source']}: {c['title']}" for c in story["coverage"])
    prompt = (
        f"Original headline ({story['source']}): {story['headline_bn']}\n\n"
        f"Same story in other outlets:\n{others}\n\n"
        f"Article text:\n<article>\n{article_text[:12000]}\n</article>"
    )
    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=config.REWRITE_MODEL,
        max_tokens=8000,
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason in ("refusal", "max_tokens"):
        print("rewrite stopped:", response.stop_reason)
        return None
    data = json.loads("".join(b.text for b in response.content if b.type == "text"))
    print(f"[rewrite usage] in={response.usage.input_tokens} out={response.usage.output_tokens}")
    if not data["usable"] or not data["body_bn"]:
        return None
    if data["highlight"] not in data["headline_bn"]:
        data["highlight"] = ""
    return data
