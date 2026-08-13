# LinkedInExploder

A multi-label classifier that scores LinkedIn posts for slop. Once trained it
runs entirely offline — no API calls, no network, ~5ms per post.

Four independent scores per post, because these genuinely co-occur:

| Label | What it catches |
|---|---|
| `self_promo` | Humblebrags, product plugs dressed as lessons, "link in comments" |
| `ai_generated` | LLM prose texture — balanced clauses, rule-of-three lists, no specifics |
| `engagement_bait` | Broetry, "Agree?", manufactured controversy, comment farming |
| `fake_story` | The janitor with the aphorism. The candidate rejected then hired. |

Independent scoring means you can nuke AI slop hard while tolerating some
self-promotion — each label has its own threshold.

## Architecture

```
BUILD (once, needs an API key)          RUNTIME (forever, offline)
──────────────────────────────          ──────────────────────────
lie corpus   HuggingFace ─┐
                          │
lie label    Claude ──────┤             lie score
                          ▼                 │
                   labels.jsonl             ▼
                          │             slop.joblib
lie train     ────────────┴──────────►      │
                                            ▼
                                    {self_promo: 0.91,
                                     ai_generated: 0.84, ...}
```

Claude appears exactly once, to manufacture the training labels. After
`lie train` writes `models/slop.joblib`, nothing in the inference path imports
`label.py` or reads an API key. You can delete the key and the classifier keeps
working.

The model is MiniLM sentence embeddings (384d) plus eight structural features,
fed to one calibrated logistic regression per label. It trains in seconds on
CPU and the structural coefficients are inspectable via `lie inspect`.

## Setup

```sh
uv sync
```

## Build the model

```sh
lie corpus                      # fetch + normalize ~3,500 public posts
export ANTHROPIC_API_KEY=sk-... # only needed for the next step
lie label                       # Claude scores them (batch API, ~30-60 min)
lie train                       # fit the classifier, print per-label metrics
```

`lie label` submits everything as one batch at half price, with the rubric
prompt-cached across all requests. It prints a batch id — if you lose the
terminal, resume with `lie label --batch-id msgbatch_...` rather than paying
twice.

Try it on a subset first to see labels before committing to the whole corpus:

```sh
lie label --limit 100
```

## Use it

```sh
lie score "Agree? 👇 I rejected a candidate, then hired him. Here's why..."
# NUKE (engagement_bait 0.99)   self_promo=0.15  ai_generated=0.01 *engagement_bait=0.99

echo "$POST" | lie score --json
lie predict feed.jsonl --only-slop
lie inspect                     # what the model learned, and how well
```

In Python:

```python
from lie.predict import Classifier

clf = Classifier()              # loads once
verdict = clf.score(post_text)
if verdict.is_slop:
    label, score = verdict.worst
    print(f"nuked: {label} {score:.2f}")
```

## Tuning

Thresholds live in `src/lie/schema.py` and are stored on the trained model, so
you can adjust aggressiveness without retraining. They start conservative —
erring toward false negatives rather than eating good posts.

The rubric in the same file is what Claude labels against. Editing it and
re-running `lie label` is the main way to change what the classifier considers
slop; everything downstream reads `LABELS` rather than hardcoding the four axes.

## Data notes

Two public corpora feed the training set: ~950 genuine scraped posts, and
~2,540 LLM-authored ones. The second is useful weak signal for `ai_generated`
but it is a *source* artifact — a classifier can learn "this came from the
synthetic dataset" instead of "this reads like a machine wrote it." Watch for
a suspiciously high `ai_generated` score in `lie train` output; if it is near
1.0, the model found the shortcut rather than the signal.

Scraped corpora arrive with UTF-8 decoded as latin-1, so `corpus.py` repairs
the encoding — but it measures `styled_char_ratio` *before* repairing, because
a post written in mathematical-bold unicode is telling you something real
about its author.
