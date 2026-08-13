"""One-time labeling step: Claude scores the corpus, writes labels.jsonl.

This module runs ONCE, at build time, to manufacture the training set. Nothing
in the trained classifier's inference path imports it. After `lie label` has
produced data/labeled/labels.jsonl you can delete your API key and the rest of
the project still works forever.

Three things make this cheap enough to run over the whole corpus:

  * the Batches API, which is half price and built for exactly this shape
  * prompt caching on the rubric, which is identical across every request
  * structured outputs, so the model is constrained to the schema instead of
    being asked nicely for JSON and parsed with a prayer
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from .corpus import Post
from .schema import LABEL_KEYS, rubric_block

MODEL = "claude-opus-5"

SYSTEM_PROMPT = f"""\
You are labeling LinkedIn posts to build a training set for a slop classifier.

Score each post on four INDEPENDENT axes from 0.0 to 1.0. Independent means a
post can score high on several at once — the canonical humblebrag is
simultaneously self-promotional, fabricated, and engagement-bait. Do not make
them sum to 1.0 and do not pick a single winner.

{rubric_block()}

## Calibration

Anchor the scale so it stays usable:

  0.0-0.2   Clean. A genuine technical writeup, a plain job posting, a real
            announcement stated plainly. Most posts should land here.
  0.3-0.5   Traces. Mild self-branding, slightly listicle-shaped, a bit tidy.
            Real but forgivable.
  0.6-0.8   Clear instance of the pattern. A reader would recognize it.
  0.9-1.0   Textbook. The kind of post that gets screenshotted and mocked.

Judge the post as written. Do not reward or punish it for its topic — a post
about AI is not "AI-generated," and a post about someone's promotion is not
automatically self-promotion if it reads as a genuine human update. The
distinction that matters is whether the writing is doing the thing, not
whether the writing is about the thing.

Be decisive. A hedged 0.5 on everything is a wasted training example."""

# Numeric ranges (minimum/maximum) are not supported in the structured-output
# schema, so the 0.0-1.0 bound is enforced client-side in _clamp below.
LABEL_SCHEMA = {
    "type": "object",
    "properties": {
        **{
            key: {
                "type": "number",
                "description": f"Score 0.0-1.0 for {key}.",
            }
            for key in LABEL_KEYS
        },
        "rationale": {
            "type": "string",
            "description": (
                "One sentence naming the specific textual evidence that drove "
                "the highest score. Quote the post where possible."
            ),
        },
    },
    "required": [*LABEL_KEYS, "rationale"],
    "additionalProperties": False,
}


def _user_content(post: Post) -> str:
    """Post text plus the structural features, which are hard to see in prose.

    Line shape and emoji density carry real signal for engagement_bait, and a
    model reading a flattened string can't easily count them.
    """
    return (
        f"<structural_features>\n"
        f"lines: {post.line_count}\n"
        f"mean_line_length: {post.mean_line_len}\n"
        f"short_line_ratio: {post.short_line_ratio}  "
        f"(high = broetry, one sentence per line)\n"
        f"emoji_count: {post.emoji_count}\n"
        f"styled_char_ratio: {post.styled_char_ratio}  "
        f"(>0 = fake bold/italic unicode)\n"
        f"em_dashes: {post.em_dash_count}\n"
        f"hashtags: {post.hashtag_count}\n"
        f"</structural_features>\n\n"
        f"<post>\n{post.text}\n</post>"
    )


def _params(post: Post) -> MessageCreateParamsNonStreaming:
    return MessageCreateParamsNonStreaming(
        model=MODEL,
        max_tokens=4000,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                # Identical across every request in the batch, so it is written
                # once and read at ~0.1x for the remaining few thousand.
                "cache_control": {"type": "ephemeral"},
            }
        ],
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": LABEL_SCHEMA},
        },
        messages=[{"role": "user", "content": _user_content(post)}],
    )


def _clamp(value: object) -> float:
    try:
        return max(0.0, min(1.0, float(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def submit(posts: list[Post], client: anthropic.Anthropic | None = None) -> str:
    """Submit the corpus as one batch. Returns the batch id."""
    client = client or anthropic.Anthropic()
    batch = client.messages.batches.create(
        requests=[
            Request(custom_id=post.id.replace(":", "_"), params=_params(post))
            for post in posts
        ]
    )
    return batch.id


def wait(batch_id: str, client: anthropic.Anthropic | None = None, poll: int = 30):
    """Block until the batch ends, printing progress."""
    client = client or anthropic.Anthropic()
    while True:
        batch = client.messages.batches.retrieve(batch_id)
        counts = batch.request_counts
        if batch.processing_status == "ended":
            return batch
        print(
            f"  {batch.processing_status}: "
            f"{counts.succeeded} done, {counts.processing} in flight, "
            f"{counts.errored} errored",
            flush=True,
        )
        time.sleep(poll)


def collect(
    batch_id: str,
    posts: list[Post],
    out_path: Path,
    client: anthropic.Anthropic | None = None,
) -> int:
    """Join batch results back onto posts and write labels.jsonl.

    Results come back in arbitrary order, so everything is keyed by custom_id
    rather than position.
    """
    client = client or anthropic.Anthropic()
    by_id = {post.id.replace(":", "_"): post for post in posts}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    failures: dict[str, int] = {}

    with out_path.open("w", encoding="utf-8") as fh:
        for result in client.messages.batches.results(batch_id):
            post = by_id.get(result.custom_id)
            if post is None:
                continue

            if result.result.type != "succeeded":
                failures[result.result.type] = failures.get(result.result.type, 0) + 1
                continue

            text = next(
                (b.text for b in result.result.message.content if b.type == "text"),
                None,
            )
            if not text:
                failures["empty"] = failures.get("empty", 0) + 1
                continue

            verdict = json.loads(text)
            row = {
                "id": post.id,
                "text": post.text,
                "source": post.source,
                "labels": {key: _clamp(verdict.get(key)) for key in LABEL_KEYS},
                "rationale": verdict.get("rationale", ""),
                "features": {
                    "styled_char_ratio": post.styled_char_ratio,
                    "emoji_count": post.emoji_count,
                    "line_count": post.line_count,
                    "mean_line_len": post.mean_line_len,
                    "short_line_ratio": post.short_line_ratio,
                    "em_dash_count": post.em_dash_count,
                    "hashtag_count": post.hashtag_count,
                    "char_count": post.char_count,
                },
            }
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            written += 1

    if failures:
        print(f"  skipped: {failures}")
    return written
