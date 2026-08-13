"""What the classifier predicts.

Six categories, split into two that protect a post and four that nuke it.

The protective categories are the whole point. A classifier with only bad
categories has nowhere to file "I passed my AWS exam, the networking section
destroyed me twice" except under commercial_pitch, so it flags it. Giving the
model an explicit, correct home for a proud human post is what prevents that
false positive -- it isn't a rounding error, it's the design.

Deliberately absent: any "was this written by AI" label. That is not reliably
detectable, detectors notoriously misfire on formal writing and non-native
English, and it isn't the actual complaint. The real complaint is that a post
says nothing, which is `empty_content` -- checkable, authorship-agnostic, and
true of plenty of human writing.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Label:
    key: str
    title: str
    verdict: str  # "keep" or "nuke"
    rubric: str
    tells: tuple[str, ...]


LABELS: tuple[Label, ...] = (
    # ---------------------------------------------------------------- keep
    Label(
        key="milestone",
        title="Genuine milestone",
        verdict="keep",
        rubric=(
            "A real personal achievement or life update, shared because it "
            "happened -- a certification, a new job, a graduation, a shipped "
            "project. The achievement IS the post. It does not pivot into "
            "advice, does not generalize into a lesson for the reader, and is "
            "not selling anything. Someone being pleased about their own life "
            "is not self-promotion, and this label exists to say so."
        ),
        tells=(
            "specific, unglamorous detail the author would not invent",
            "names the actual difficulty ('failed it twice')",
            "stops after saying the thing; no lesson appended",
            "thanks specific named people rather than 'the journey'",
            "no product, no link, no ask",
        ),
    ),
    Label(
        key="helpful_info",
        title="Helpful information",
        verdict="keep",
        rubric=(
            "The post transfers something real: a technical writeup, hard "
            "numbers, a postmortem, a genuine explanation. A reader who knows "
            "the field would come away with information they did not have. "
            "Judge whether the content is checkable and specific, not whether "
            "the topic sounds impressive."
        ),
        tells=(
            "concrete figures, versions, dates, or measurements",
            "describes what went wrong, not only what went right",
            "would still be useful if the author's name were removed",
            "specific enough to be argued with",
        ),
    ),
    # ---------------------------------------------------------------- nuke
    Label(
        key="commercial_pitch",
        title="Commercial pitch",
        verdict="nuke",
        rubric=(
            "The post exists to advance the author's commercial interest. Two "
            "flavors, both count. The direct kind: buy the course, book the "
            "call, DM for the deck, link in comments. The ambient kind: "
            "founder-brain broadcasting -- 'we're building an AI-native "
            "agentic platform', batch/accelerator announcements, funding "
            "news framed as insight, the startup as a personality. No "
            "explicit ask is needed; if the post is a billboard for a venture, "
            "it belongs here.\n\n  Note the boundary against helpful_info: a "
            "detailed engineering writeup from a company is still helpful_info. "
            "The distinction is whether the reader learns something, or is "
            "merely told the venture exists."
        ),
        tells=(
            "call to action -- DM, subscribe, link in comments, book a call",
            "'excited/thrilled to announce' + a product or raise",
            "'we're building' with no detail of what was actually built",
            "accelerator or funding milestone as the substance of the post",
            "credentials recited to establish authority to sell",
        ),
    ),
    Label(
        key="empty_content",
        title="Says nothing",
        verdict="nuke",
        rubric=(
            "The post is content-free. Strip the confident tone and no claim, "
            "fact, or experience remains -- generic advice everyone already "
            "knows, motivational filler, observations true of any industry in "
            "any year. This is what people mean by 'slop': not that a machine "
            "wrote it, but that reading it was a waste.\n\n  Judge only the "
            "information content. Plain writing carrying a real fact is not "
            "empty; polished writing carrying nothing is."
        ),
        tells=(
            "no specific, checkable claim anywhere in the post",
            "advice that is true, universal, and useless ('communicate well')",
            "rule-of-three lists of platitudes",
            "'In today's fast-paced world' framing",
            "could be reposted verbatim by any stranger in any field",
        ),
    ),
    Label(
        key="engagement_bait",
        title="Engagement bait",
        verdict="nuke",
        rubric=(
            "Structured to farm comments and reshares rather than to "
            "communicate. Broetry -- one sentence per line, stacked vertically "
            "to game the 'see more' fold -- plus direct solicitation of "
            "low-effort replies and manufactured controversy."
        ),
        tells=(
            "single-sentence paragraphs stacked down the page",
            "'Agree?' / 'Thoughts?' / 'Who else?' closer",
            "'Comment WORD and I'll send you the guide'",
            "cliffhanger first line engineered for the fold",
            "hot take with no actual argument behind it",
        ),
    ),
    Label(
        key="fabricated_story",
        title="Fabricated story",
        verdict="nuke",
        rubric=(
            "A too-neat narrative that almost certainly did not happen. The "
            "implausible interview, the janitor who delivers the moral, the "
            "candidate rejected then triumphantly hired. Marked by suspiciously "
            "quotable dialogue and a lesson that lands too cleanly."
        ),
        tells=(
            "a stranger delivers an aphorism in perfect prose",
            "dialogue quoted verbatim from months ago",
            "moral stated outright in the closing line",
            "unnamed archetypes -- 'a young man', 'a CEO', 'the janitor'",
            "narrative resolves with zero friction",
        ),
    ),
)

LABEL_KEYS: tuple[str, ...] = tuple(label.key for label in LABELS)
KEEP_KEYS: tuple[str, ...] = tuple(l.key for l in LABELS if l.verdict == "keep")
NUKE_KEYS: tuple[str, ...] = tuple(l.key for l in LABELS if l.verdict == "nuke")

# Only nuke labels get a threshold -- the keep labels are diagnostic, and are
# what the model uses to have somewhere correct to put an honest post.
# Deliberately conservative: err toward letting slop through rather than
# eating a genuine milestone.
DEFAULT_THRESHOLDS: dict[str, float] = {
    "commercial_pitch": 0.70,
    "empty_content": 0.72,
    "engagement_bait": 0.68,
    "fabricated_story": 0.62,
}


def rubric_block() -> str:
    """Render the full rubric for injection into the labeling prompt."""
    sections = []
    for verdict, heading in (("keep", "WORTH KEEPING"), ("nuke", "SLOP")):
        parts = [f"## {heading}"]
        for label in LABELS:
            if label.verdict != verdict:
                continue
            tells = "\n".join(f"    - {t}" for t in label.tells)
            parts.append(
                f"### {label.key} ({label.title})\n{label.rubric}\n\n"
                f"  Common tells:\n{tells}"
            )
        sections.append("\n\n".join(parts))
    return "\n\n\n".join(sections)
