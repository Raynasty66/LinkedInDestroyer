# LinkedInDestroyer

A Chrome extension that hollow-purples LinkedIn slop as you scroll — no
server, no API, nothing a post says ever leaves your machine. A condemned
post gets the charge-up, the shot, and a hole blown straight through it.

**This version is kill-list only**: it destroys any post that mentions
AI, A.I., YC, Y Combinator, Claude, GPT, OpenAI, Anthropic, LLM, agentic,
Copilot, or Gemini (the `KILL_WORDS` list in `extension/content.js` — edit
to taste). Plain regexes, no model. Each destroyed card carries the
matched rule as a `data-eliminate-verdict` attribute.

The trained-classifier variant — a MiniLM + logistic-heads model that
scores every post on six slop axes and destroys on its own verdicts —
is preserved on the **`model-scoring`** branch.

## Install the extension

1. Open `chrome://extensions`, enable **Developer mode** (top right).
2. **Load unpacked** → pick the `extension/` folder.
3. Browse LinkedIn. A kill-word post is blown apart the moment it scrolls
   into view.

`extension/` is fully self-contained, plain hand-written JavaScript with
no build step: the kill list and feed scanner live in `content.js`, the
full effect in `fx.js`. The whole sequence — the page-wide blue/red conjuring, the
orb flying past your shoulder into the post, the hole — is CSS and a small
rAF loop; no video footage. Optional `hollow-sound.mp3` / `hollow-impact.mp3`
in `extension/` add the conjuring and blast audio (silent if absent).

## Rebuild the model (five commands)

The training pipeline below feeds the extension on the `model-scoring`
branch (`lie export` writes into its `extension/model/`); this branch's
extension does not use it.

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

