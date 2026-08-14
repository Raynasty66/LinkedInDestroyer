"""Corpus acquisition and normalization.

The public LinkedIn datasets on the Hub are scraped, which means they arrive
with UTF-8 bytes that were decoded as latin-1 somewhere upstream: bullets show
up as 'â¢', apostrophes as 'â', and the mathematical-bold alphabet that
LinkedIn influencers use for fake formatting turns into 'ð' soup.

ftfy repairs that. We keep BOTH forms, because the mojibake is not just noise --
a post written in mathematical-bold unicode is showing you something real about
its author, so `styled_char_ratio` is computed before repair and kept as a
feature.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, asdict, field

import ftfy

# Unicode blocks LinkedIn posters abuse for pseudo-bold/italic text. Normal
# prose has a ratio of 0.0 here; a "ð ð¥ð°ð¯'ðµ" style hook approaches 1.0.
_STYLED_RANGES = (
    (0x1D400, 0x1D7FF),  # Mathematical Alphanumeric Symbols
    (0x1F150, 0x1F19A),  # Enclosed alphanumeric supplement
    (0x24B6, 0x24E9),    # Circled latin letters
)

_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF]"
)


def _is_styled(ch: str) -> bool:
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _STYLED_RANGES)


@dataclass
class Post:
    """One normalized post plus the cheap structural features.

    These features are computed once here and reused by both the labeling
    prompt (as hints) and the classifier (concatenated onto the embedding).
    """

    id: str
    text: str              # repaired, styled chars folded to ASCII
    raw_text: str          # exactly as it arrived
    source: str

    styled_char_ratio: float = 0.0
    emoji_count: int = 0
    line_count: int = 0
    mean_line_len: float = 0.0
    short_line_ratio: float = 0.0   # broetry detector
    em_dash_count: int = 0
    hashtag_count: int = 0
    char_count: int = 0

    # Attached media, recorded for labeling context only. The classifier is
    # text-only (a pasted post has no image), so these never become model
    # features -- but a labeler judging "does this post say anything" needs to
    # know when the substance is in an attached chart or screenshot.
    image_urls: list[str] = field(default_factory=list)
    image_alts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _fold_styled(text: str) -> str:
    """Map mathematical-bold/italic letters back to plain ASCII."""
    out = []
    for ch in text:
        if _is_styled(ch):
            decomposed = unicodedata.normalize("NFKC", ch)
            out.append(decomposed if decomposed.isascii() else "")
        else:
            out.append(ch)
    return "".join(out)


def normalize(
    raw: str,
    post_id: str,
    source: str,
    image_urls: list[str] | None = None,
    image_alts: list[str] | None = None,
) -> Post | None:
    """Repair encoding damage and extract structural features.

    Returns None for posts too short to carry signal.
    """
    if not raw or not raw.strip():
        return None

    repaired = ftfy.fix_text(raw)

    # LinkedIn's editor emits non-breaking and zero-width spaces liberally.
    # ftfy leaves them alone (they are legitimate characters), but they split
    # tokens for the embedder -- "from if to" is three unknown words
    # instead of three common ones.
    for ch in (" ", " ", " "):
        repaired = repaired.replace(ch, " ")
    for ch in ("​", "‌", "‍", "﻿"):
        repaired = repaired.replace(ch, "")

    styled = sum(1 for ch in repaired if _is_styled(ch))
    letters = sum(1 for ch in repaired if ch.isalpha() or _is_styled(ch))
    styled_ratio = (styled / letters) if letters else 0.0

    folded = _fold_styled(repaired).strip()
    if len(folded) < 40:
        return None

    lines = [ln.strip() for ln in folded.splitlines() if ln.strip()]
    line_lens = [len(ln) for ln in lines] or [0]
    short_lines = sum(1 for n in line_lens if n < 60)

    return Post(
        id=post_id,
        text=folded,
        raw_text=raw,
        source=source,
        styled_char_ratio=round(styled_ratio, 4),
        emoji_count=len(_EMOJI.findall(folded)),
        line_count=len(lines),
        mean_line_len=round(sum(line_lens) / len(line_lens), 2),
        short_line_ratio=round(short_lines / len(line_lens), 4),
        em_dash_count=folded.count("—"),
        hashtag_count=folded.count("#"),
        char_count=len(folded),
        image_urls=list(image_urls or []),
        image_alts=list(image_alts or []),
    )


# Hub datasets that actually carry post *text* (most "linkedin" datasets on the
# Hub are job listings). Verified row counts as of setup.
SOURCES = {
    "brianclone": {
        "repo": "BrianClone/linkedin_posts",
        "field": "text",
        "note": "~1035 genuine scraped posts, with engagement metrics",
    },
    "sanjayram": {
        "repo": "sanjayram-a/linkedin_posts",
        "field": "output",
        "note": "~2560 LLM-authored posts; weak positive signal for ai_generated",
    },
}


def load_source(name: str, limit: int | None = None) -> list[Post]:
    from datasets import load_dataset

    spec = SOURCES[name]
    ds = load_dataset(spec["repo"], split="train")
    field = spec["field"]

    posts: list[Post] = []
    seen: set[str] = set()
    for i, row in enumerate(ds):
        if limit and len(posts) >= limit:
            break
        post = normalize(row.get(field) or "", f"{name}:{i}", name)
        if post is None:
            continue
        # Scraped corpora repeat posts; dedupe on normalized prefix.
        key = post.text[:200].lower()
        if key in seen:
            continue
        seen.add(key)
        posts.append(post)
    return posts
