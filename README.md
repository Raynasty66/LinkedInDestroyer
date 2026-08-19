# LinkedInDestroyer

A Chrome extension that blows a hole through LinkedIn posts that mention AI —
no server, no API, nothing a post says ever leaves your machine. A condemned
post gets the charge-up, the shot, and a hole straight through it.

## What dies

Any post whose text matches one of `AI`, `A.I.`, `YC`, `Y Combinator`, `Claude`,
`GPT`, `OpenAI`, `Anthropic`, `LLM`, `agentic`, `Copilot`, or `Gemini` — the
`KILL_WORDS` list at the top of `extension/content.js`. Edit it to taste; each
entry is a regex and the label that goes with it.

Every destroyed card keeps the rule that condemned it as a
`data-eliminate-verdict` attribute, so DevTools always tells you why a post died.

## Install

1. Open `chrome://extensions`, enable **Developer mode** (top right).
2. **Load unpacked** → pick the `extension/` folder.
3. Browse LinkedIn. A kill-word post is blown apart the moment it scrolls
   into view.

## How it works

`extension/` is fully self-contained, plain hand-written JavaScript with no
build step and no declared permissions beyond running on `linkedin.com`.

- `content.js` — the scanner. Every 1.2s it reads the visible post text,
  tests it against `KILL_WORDS`, and calls `Effects.nuke()` on a match. Posts
  are keyed by their first 200 characters so a verdict survives LinkedIn
  rebuilding the HTML underneath it.
- `fx.js` — the show. The page-wide blue/red conjuring, the orb flying past
  your shoulder into the post, the detonation, the hole. All CSS animations
  and precomputed keyframes handed to `element.animate()`, so the whole
  sequence plays on the compositor thread and stays smooth even when
  LinkedIn's main thread is stalled.

Optional `hollow-orb.png`, `hollow-sound.mp3`, and `hollow-impact.mp3` in
`extension/` upgrade the orb art and add the conjuring and blast audio. All
three are absent from the repo; without them the effect falls back to a
CSS-gradient orb and plays silent.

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