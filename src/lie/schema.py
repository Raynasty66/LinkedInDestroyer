"""Label definitions for the slop classifier.

Four independent axes. A post can score high on several at once -- the
canonical humblebrag ("I rejected a candidate. Then I hired him. Here's why.")
is simultaneously self_promo, fake_story, and engagement_bait.

Keeping them independent (rather than one mutually-exclusive class) is what
lets you nuke AI slop hard while tolerating some self-promotion.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Label:
    key: str
    title: str
    rubric: str
    tells: tuple[str, ...]


LABELS: tuple[Label, ...] = (
    Label(
        key="self_promo",
        title="Self-promotion",
        rubric=(
            "The post's actual purpose is to advance the author's brand, product, "
            "funding round, course, newsletter, or job search. Sharing genuine work "
            "or a real technical result is NOT self-promo; the tell is that the "
            "content exists to justify the mention rather than the other way round."
        ),
        tells=(
            "humblebrag framed as a lesson",
            "gratuitous company/product name-drop",
            "'thrilled to announce' / 'humbled to share'",
            "CTA to DM, subscribe, or 'link in comments'",
            "achievement narrated as though it were wisdom",
        ),
    ),
    Label(
        key="ai_generated",
        title="AI-generated text",
        rubric=(
            "The prose reads as LLM output: relentlessly balanced clauses, empty "
            "connective scaffolding, tidy rule-of-three lists, and a bloodless "
            "register with no specific detail a human would actually remember. "
            "Judge the texture of the writing, not whether the topic is AI."
        ),
        tells=(
            "'It's not just X, it's Y' constructions",
            "rule-of-three lists with parallel grammar",
            "em-dash density far above human baseline",
            "'In today's fast-paced world' style openers",
            "emoji used as structural bullets",
            "zero concrete, checkable specifics",
        ),
    ),
    Label(
        key="engagement_bait",
        title="Engagement bait",
        rubric=(
            "The post is structured to farm comments and reshares rather than to "
            "communicate. Includes broetry (one sentence per line to game the "
            "'see more' fold), manufactured controversy, and direct solicitation "
            "of low-effort replies."
        ),
        tells=(
            "broetry: single-sentence paragraphs stacked vertically",
            "'Agree?' / 'Thoughts?' / 'Who else?' closers",
            "'Comment WORD and I'll DM you the guide'",
            "polls or hot takes with no actual argument",
            "cliffhanger first line engineered for the fold",
        ),
    ),
    Label(
        key="fake_story",
        title="Fabricated anecdote",
        rubric=(
            "A too-neat narrative that almost certainly did not happen: the "
            "implausible interview, the janitor who delivers the moral, the "
            "candidate rejected then triumphantly hired. Marked by suspiciously "
            "quotable dialogue and a lesson that lands too cleanly."
        ),
        tells=(
            "stranger delivers an aphorism in perfect prose",
            "dialogue reconstructed verbatim months later",
            "moral stated explicitly in the final line",
            "unnamed 'CEO' / 'candidate' / 'young man'",
            "narrative arc resolves with zero friction",
        ),
    ),
)

LABEL_KEYS: tuple[str, ...] = tuple(label.key for label in LABELS)

# Default nuke thresholds. Tuned per-label by `lie tune` against the eval set;
# these are the cold-start priors, deliberately conservative so the first run
# errs toward false negatives rather than eating good posts.
DEFAULT_THRESHOLDS: dict[str, float] = {
    "self_promo": 0.72,
    "ai_generated": 0.65,
    "engagement_bait": 0.68,
    "fake_story": 0.60,
}


def rubric_block() -> str:
    """Render the full rubric for injection into the labeling prompt."""
    parts = []
    for label in LABELS:
        tells = "\n".join(f"    - {t}" for t in label.tells)
        parts.append(
            f"### {label.key} ({label.title})\n{label.rubric}\n\n  Common tells:\n{tells}"
        )
    return "\n\n".join(parts)
