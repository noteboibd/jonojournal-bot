"""Free summary (no AI key): the article's opening sentences, cleaned, as 3 short paragraphs.

News articles put the most important facts first, so the lead sentences make a good
summary. With ANTHROPIC_API_KEY set, Claude rewrites the story in our own words instead,
which reads better and avoids copying the outlet's sentences."""
import re

SENT_END = re.compile(r"(?<=[।?!])\s+|(?<=\.)\s+(?=[A-Zঀ-৿])")
JUNK = re.compile(r"আরও পড়ুন|আরো পড়ুন|বিস্তারিত আসছে|বিজ্ঞাপন|ছবি:|ফাইল ছবি|https?://|www\.|@|"
                  r"ফলো করুন|সাবস্ক্রাইব|শেয়ার করুন|\bRead more\b|প্রতিবেদক,|প্রতিনিধি,", re.I)


def sentences(text: str) -> list[str]:
    out = []
    for para in re.split(r"\n+", text):
        para = re.sub(r"\s+", " ", para).strip()
        if len(para) < 25 or JUNK.search(para[:60]):
            continue
        for s in SENT_END.split(para):
            s = s.strip()
            if 25 <= len(s) <= 400 and not JUNK.search(s) and s not in out:
                out.append(s)
    return out


def summarize(text: str, max_words: int = 130) -> tuple[str, list[str]] | None:
    """-> (one-line summary for slide 1, [3 paragraphs for slide 2]) or None if too little text."""
    sents = sentences(text)
    picked, words = [], 0
    for s in sents:
        if words >= max_words and len(picked) >= 3:
            break
        picked.append(s)
        words += len(s.split())
    if len(picked) < 3 or words < 50:
        return None
    # split the sentences into 3 paragraphs of similar length
    paras, target, cur, cur_w = [], words / 3, [], 0
    for s in picked:
        cur.append(s)
        cur_w += len(s.split())
        if cur_w >= target and len(paras) < 2:
            paras.append(" ".join(cur))
            cur, cur_w = [], 0
    if cur:
        paras.append(" ".join(cur))
    lead = picked[0] if len(picked[0]) <= 150 else ""
    return lead, paras
