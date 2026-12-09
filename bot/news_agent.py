"""Step 1-3: search the web, fact-check across sources, write the Bangla post.

One Claude call with the server-side web_search tool does the research.
The answer comes back as JSON matching POST_SCHEMA (structured outputs)."""
import json
import re
from datetime import datetime
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import anthropic

from . import config

POST_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "verified", "verification_note", "confidence", "headline_bn",
        "subheadline_bn", "key_points_bn", "caption_bn", "hashtags",
        "sources", "event_time",
    ],
    "properties": {
        "verified": {"type": "boolean"},
        "verification_note": {"type": "string"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "headline_bn": {"type": "string"},
        "subheadline_bn": {"type": "string"},
        "key_points_bn": {"type": "array", "items": {"type": "string"}},
        "caption_bn": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "sources": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "url"],
                "properties": {"name": {"type": "string"}, "url": {"type": "string"}},
            },
        },
        "event_time": {"type": "string"},
    },
}

SYSTEM_PROMPT = """You are the news editor of a Bangla-language Instagram news page for readers in Bangladesh.
Every hour you publish ONE accurate, verified news post. Accuracy matters more than speed: a skipped
hour is fine, a false post is not.

Research rules (fact-checking):
- Use web search. Find a significant story from the last 12 hours in the requested category.
- The core facts (who, what, where, when, numbers) must be confirmed by AT LEAST TWO independent,
  credible news organisations (e.g. Prothom Alo, The Daily Star, bdnews24, BSS, BBC, Reuters, AP, AFP,
  Al Jazeera, ESPNcricinfo, official government or organisation sites). Two outlets copying the same
  single source do not count as independent.
- Never use social-media posts, rumours, unnamed "viral" claims, satire, or opinion pieces as facts.
- Claims made by a person or party must be written as their claim ("...বলে দাবি করেছেন"), not as fact.
- Numbers, names and dates must match the sources exactly. If sources disagree, use the figure the
  most authoritative source gives and say "অন্তত" / "প্রায়" where appropriate.
- Avoid graphic violence details, unverified casualty figures, communal or hateful framing, and
  naming victims of sexual crimes or minors.
- Do not repeat a story that is in the "already posted" list, even with a new angle, unless there is
  a major new development.
- If you cannot verify a suitable story, set verified=false and explain in verification_note.

Writing rules (Bangla, standard Bangladeshi spelling, neutral news tone, Bangla digits ০-৯):
- headline_bn: max 70 characters, clear and factual, no clickbait, no emoji.
- subheadline_bn: one sentence, max 120 characters, adds the most important context.
- key_points_bn: 3 or 4 short bullet facts (max 110 characters each) for the second image.
- caption_bn: 80-180 words. Start with a one-line summary, then 2-3 short paragraphs with details,
  then a final line "সূত্র: <outlet names>". You may use 1-3 relevant emoji at most. No hashtags here.
- hashtags: 3 to 5 tags without '#', e.g. "বাংলাদেশ", "খেলাধুলা", "Cricket".
- sources: 2-4 of the actual articles you used (outlet name + URL).
- event_time: when it happened, ISO date or short description.
- confidence: "high" only if the facts are confirmed by 2+ independent credible outlets.

Your final answer must be only the JSON object."""


def _domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _build_user_prompt(category_key: str, recent_headlines: list[str], avoid: list[str]) -> str:
    label_bn, _, hint = config.CATEGORIES[category_key]
    now = datetime.now(ZoneInfo(config.TIMEZONE)).strftime("%Y-%m-%d %H:%M")
    recent = "\n".join(f"- {h}" for h in recent_headlines[-40:]) or "- (none)"
    extra = ""
    if avoid:
        extra = "\nThese stories were rejected in this run, choose something else:\n" + "\n".join(
            f"- {a}" for a in avoid
        )
    return (
        f"Current time in Dhaka: {now}\n"
        f"Category: {label_bn} ({hint})\n\n"
        f"Already posted recently (do not repeat):\n{recent}\n{extra}\n\n"
        "Find, verify and write this hour's post."
    )


def _extract_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise
        return json.loads(match.group(0))


def research_story(category_key: str, recent_headlines: list[str], avoid: list[str] | None = None) -> dict:
    client = anthropic.Anthropic()
    tools = [{
        "type": "web_search_20260318",
        "name": "web_search",
        "max_uses": config.MAX_SEARCHES,
        "user_location": {"type": "approximate", "country": "BD", "timezone": config.TIMEZONE},
    }]
    messages = [{"role": "user", "content": _build_user_prompt(category_key, recent_headlines, avoid or [])}]
    params = dict(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        tools=tools,
        output_config={
            "effort": config.CLAUDE_EFFORT,
            "format": {"type": "json_schema", "schema": POST_SCHEMA},
        },
        # If a safety classifier declines, the API retries on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )

    response = client.beta.messages.create(messages=messages, **params)
    # Web search runs a server-side loop; resume if it pauses.
    for _ in range(5):
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})
        extra = {"container": response.container.id} if getattr(response, "container", None) else {}
        response = client.beta.messages.create(messages=messages, **params, **extra)

    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Response was cut off (max_tokens)")

    text = "".join(b.text for b in response.content if b.type == "text").strip()
    post = _extract_json(text)
    post["category"] = category_key
    print(f"[usage] in={response.usage.input_tokens} out={response.usage.output_tokens}")
    return post


def passes_quality_gate(post: dict) -> tuple[bool, str]:
    """Our own checks on top of the model's fact-check."""
    if not post.get("verified"):
        return False, "model could not verify: " + post.get("verification_note", "")
    if post.get("confidence") != "high":
        return False, f"confidence is {post.get('confidence')}"
    domains = {_domain(s["url"]) for s in post.get("sources", []) if s.get("url", "").startswith("http")}
    if len(domains) < 2:
        return False, f"needs 2+ independent source sites, got {sorted(domains)}"
    if not post.get("headline_bn") or len(post.get("key_points_bn", [])) < 2:
        return False, "missing headline or key points"
    return True, "ok"
