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

## The demo video

`demo/scene.html` lays the whole thing out as stickers on crumpled paper.
Everything on it is a real image: the cards are screenshots of an actual
LinkedIn feed with the parody posts on it, and the orb is the extension's
own `hollow-orb.png`. The scanner finds a post that says AI, charges, and
throws — the post is flung off the sheet, not holed.

```bash
uv run playwright install chromium   # once
uv run python demo/record.py         # -> demo/assets/demo.mp4
```

Needs, all in `demo/assets/` and none of them in the repo:
`narration.m4a` (the voice track), `paper.png` (the background),
`gojo.png` (the icon — falls back to `extension/icon128.png`, which is only
128px and goes soft blown up), `sfx/` (a swish per slide, a pop per kill
word), and `posts/` — the feed screenshots plus a `manifest.json` saying
where the condemned post and each "AI" sit, both measured in the page
rather than eyeballed off the picture.

It is rendered, not screen-recorded. Playwright's recorder tops out at
25fps, and resampling that to 30 invents five frames a second by
repetition — an uneven cadence that reads as judder on long even slides.
So the scene hands over its clock instead: `?render=1` parks every
animation, `seekTo(ms)` puts the page at an exact moment, and `record.py`
steps one frame at a time, photographs each, and pipes them to ffmpeg at a
true 60fps. Nothing is dropped, repeated or jittered.

Because the clock is driven rather than measured, every sound cue is a
fixed number — the scene publishes them in `window.sceneCues` and the
narration, the extension's own sounds and a swish per slide hang off
those. `--headed` shows the browser while it renders.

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

