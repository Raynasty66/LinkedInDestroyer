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
3. Browse LinkedIn. Slop is pierced the moment it scrolls into view, with a
   one-line note and an undo link. First score takes a few seconds while the
   model loads.

`extension/` is fully self-contained: the MiniLM encoder as ONNX
(`model/encoder.onnx`, built by `lie export`), the tokenizer and logistic
heads in `background.js`, the feed scanner and animation in `content.js`,
and the Gojo clip (`gojo-channel-key.mp4` — orbs play if it's missing).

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

## Better footage

`BLENDER_BRIEF.md` is a complete render brief for producing the real shot in
Blender — the sphere charging and firing straight out of the screen. Hand it
to any Blender-capable agent; the deliverable drops in as
`extension/hollow-shot.webm` and the extension picks it up automatically,
preferring it over the clip below.

## The clip

`extension/gojo-channel-key.mp4` is the channel-beat clip: the source video
trimmed to converge→merge→starburst with its background crushed to black so
it composites over the page. Rebuild it from a new source clip with:

```bash
ffmpeg -ss 0.9 -t 4.4 -i gojo-channel-source.mp4 \
  -vf "crop=380:360:130:0,curves=all='0/0 0.5/0.05 0.72/0.38 1/1',setpts=(PTS-STARTPTS)/1.9,fps=30" \
  -an -c:v libx264 -pix_fmt yuv420p -crf 20 extension/gojo-channel-key.mp4
```
