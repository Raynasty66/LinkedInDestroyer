# LinkedInDestroyer

A trained classifier that tells LinkedIn slop from posts worth reading — and a
Hollow Purple animation to disintegrate the slop with.

It scores a post on six axes. Two protect it, four condemn it:

| axis | verdict | what it means |
|---|---|---|
| `milestone` | keep | a real achievement, shared because it happened |
| `helpful_info` | keep | the reader learns something checkable |
| `commercial_pitch` | nuke | the post is a funnel — courses, decks, "we're building an AI-native platform" |
| `empty_content` | nuke | strip the confident tone and nothing remains |
| `engagement_bait` | nuke | broetry and "Agree? 👇" comment farming |
| `fabricated_story` | nuke | the janitor did not say that |

The design principle: **someone being proud of their own life is not slop.**
The keep axes exist so an honest "I passed my cert" post has a correct home
and never gets misfiled as a pitch. Thresholds are tuned so that ~90% of what
gets nuked is genuinely slop; the model deliberately errs toward letting slop
through rather than eating a real milestone.

## Try it (no setup beyond Python)

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone <this repo>
cd LinkedInDestroyer
uv sync
uv run lie paste        # opens a local page: paste a post, see the scores
```

Or from the terminal:

```bash
uv run lie score "Thrilled to announce our AI-powered synergy platform! DM me for the deck."
```

Or on the live feed itself — no extension, no OCR; the post text is already
in the page DOM:

```bash
uv run lie watch      # opens LinkedIn (sign in once); scroll normally,
                      # slop gets hollow-purpled in place as it renders
```

Each slop post is pierced the moment it scrolls into view — the charge-up
plays (the Gojo clip if present, CSS orbs otherwise), the purple fires into
the post, and a hole big enough to blot it out is blown straight through.
The post stays in the feed, holed, with a one-line note naming the axis that
fired and an undo link. Verdicts are cached per post for the session, so
LinkedIn's feed virtualization gives recycled posts their holes back without
replaying the animation.

## Chrome extension (runs in your normal browser)

The `extension/` folder is the same experience packaged for your everyday
Chrome — no Playwright window. Scoring stays in the local model server:

1. Start the scorer: `uv run lie paste --no-browser` (leave it running).
2. Open `chrome://extensions`, enable **Developer mode**, click **Load
   unpacked**, and pick the `extension/` folder.
3. Browse LinkedIn normally. Slop gets hollow-purpled as it enters view.

The Gojo clip is bundled if `extension/gojo-channel-key.mp4` exists (copy it
from `demo/assets/`); without it the CSS orbs play. If the scorer isn't
running the extension just idles and says so once in the console.

The first run downloads the sentence encoder (~90 MB, one time). After that
everything runs offline — the trained model is in the repo (`models/slop.joblib`,
11 KB) and nothing you paste ever leaves your machine.

## The Hollow Purple

Open `demo/hollow-purple.html` in a browser and press the button: blue and red
converge, collide, and a purple lance pierces the post, which disintegrates
along the beam (SVG turbulence displacement, not a fade) and collapses into a
tombstone. If a Gojo channeling clip is present at
`demo/assets/gojo-channel-key.mp4` it drives the channeling beat; without it,
CSS orbs play. See `demo/assets/README.txt` for the clip pipeline.

## How the model was built (and how to rebuild it on your own feed)

The classifier is a sentence-transformer embedding (all-MiniLM-L6-v2) plus
eight structural features (line shape, emoji density, fake-bold unicode…)
feeding one logistic regression per axis. Small on purpose: it runs anywhere,
instantly, forever, with no API in the inference path.

Training data is real posts collected from a logged-in feed with Playwright —
there is no usable public corpus of multi-author LinkedIn posts. The pipeline:

```bash
uv run lie feed --target 300   # scroll your own feed (sign in once; paced, human-like)
uv run lie annotate            # hand-label a gold set in a local UI
uv run lie label               # one-time bulk labeling (build step, needs an API key)
uv run lie train               # fit + tune thresholds, writes models/slop.joblib
uv run lie inspect             # see what it learned
```

Labeling quality is checked two ways: a hand-labeled gold set, and
double-blind labeling of a shared chunk (last measured: 33–36/36 per-axis
agreement). Thresholds are tuned on out-of-fold predictions against a 90%
precision target; an axis that can't fire without eating honest posts gets
its autonomous flagging disabled until there's more data.

Collected feed data and the browser session stay in `data/`, which is
gitignored and never ships.
