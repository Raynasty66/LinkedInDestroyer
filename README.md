# LinkedInDestroyer

A Chrome extension that hollow-purples LinkedIn slop as you scroll. A trained
classifier runs entirely inside the extension — no server, no API, nothing a
post says ever leaves your machine. Slop gets the charge-up, the shot, and a
hole blown straight through it; honest posts are never touched.

It scores each post on six axes. Two protect it, four condemn it:

| axis | verdict | what it means |
|---|---|---|
| `milestone` | keep | a real achievement, shared because it happened |
| `helpful_info` | keep | the reader learns something checkable |
| `commercial_pitch` | nuke | the post is a funnel — courses, decks, "we're building an AI-native platform" |
| `empty_content` | nuke | strip the confident tone and nothing remains |
| `engagement_bait` | nuke | broetry and "Agree? 👇" comment farming |
| `fabricated_story` | nuke | the janitor did not say that |

The design principle: **someone being proud of their own life is not slop.**
Thresholds are tuned so ~90% of what gets nuked is genuinely slop; the model
errs toward letting slop through rather than eating a real milestone.

## Install the extension

1. Open `chrome://extensions`, enable **Developer mode** (top right).
2. **Load unpacked** → pick the `extension/` folder.
3. Browse LinkedIn. Slop is blown apart the moment it scrolls into view.
   First score takes a few seconds while the model loads. Every scored post
   carries a `data-lie-verdict` attribute if you want to inspect decisions.

`extension/` is fully self-contained: the MiniLM encoder as ONNX
(`model/encoder.onnx`, built by `lie export`), the tokenizer and logistic
heads in `background.js`, and the feed scanner and full effect in
`content.js`. The whole sequence — the page-wide blue/red conjuring, the
orb flying past your shoulder into the post, the hole — is CSS and a small
rAF loop; no video footage. Optional `hollow-sound.mp3` / `hollow-impact.mp3`
in `extension/` add the conjuring and blast audio (silent if absent).

## Rebuild the model (five commands)

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Each step is one file in `src/lie/`:

```bash
uv sync
uv run lie feed --target 300   # collect.py  — scroll your own feed (sign in once)
uv run lie label               # label.py    — one-time Claude labeling (needs API key)
uv run lie train               # train.py    — fit + tune thresholds -> models/slop.joblib
uv run lie export              # export.py   — ONNX + vocab + head -> extension/model/
uv run lie score "some post"   # predict.py  — sanity-check from the terminal
```

Supporting files: `schema.py` (the six labels and their rubrics — everything
imports from it), `corpus.py` (text cleanup + structural features),
`features.py` (embedding + feature matrix), `fx.py` (the hole SVG).

Collected posts and your browser session stay in `data/`, which is gitignored
and never ships.

