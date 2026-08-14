"""Watch your live LinkedIn feed and hollow-purple slop as you scroll.

No OCR and no extension: the post text is already in the page DOM, and the
same saved browser session the collector uses can inject the effect straight
into linkedin.com. You scroll normally in the window this opens; a loop reads
each post as it renders and scores it with the local model.

A slop post is nuked the moment it is actually on screen -- each post fires
independently as it scrolls into view, not in batches. The blast does not
collapse or remove the post: the orbs converge, the beam fires, and a hole is
blown straight through the middle of it, cracks and all. The post stays in
the feed, pierced, with a one-line note and an undo link.

LinkedIn virtualizes the feed (posts re-render as you scroll), so verdicts
are cached per text key inside the page: a recycled post gets its hole back
instantly instead of re-animating, and undo is remembered for the session.
"""

from __future__ import annotations

import time
from pathlib import Path

import base64

from .collect import PROFILE_DIR, POST_SELECTORS, TEXT_SELECTORS
from .fx import HOLE_URI
from .schema import KEEP_KEYS

# The keyed Gojo clip (black background, trimmed to the channel beat). When
# present it drives the channeling in the feed; linkedin.com can't fetch
# localhost, so the bytes are handed into the page and served from a blob:
# URL -- which LinkedIn's CSP allows because its own video player uses them.
CLIP_PATHS = (
    Path("demo/assets/gojo-channel-key.mp4"),
    Path("demo/assets/gojo-channel.mp4"),
)

CLIP_LOAD_JS = r"""
(b64) => {
  const L = window.__lie;
  if (!L || L.clipUrl !== undefined) return !!(L && L.clipUrl);
  try {
    const bin = atob(b64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    L.clipUrl = URL.createObjectURL(new Blob([arr], {type: 'video/mp4'}));
    // Decode it once now so the first nuke doesn't stutter, and fall back
    // to the orbs permanently if this page refuses to play it.
    const v = document.createElement('video');
    v.muted = true; v.preload = 'auto'; v.src = L.clipUrl;
    v.addEventListener('error', () => { L.clipUrl = null; }, {once: true});
    v.load();
    return true;
  } catch (e) { L.clipUrl = null; return false; }
}
"""

PRETTY = {
    "milestone": "genuine milestone",
    "helpful_info": "helpful information",
    "commercial_pitch": "commercial pitch",
    "empty_content": "says nothing",
    "engagement_bait": "engagement bait",
    "fabricated_story": "fabricated story",
}

# One idempotent bootstrap: the animation styles and the in-page registry.
# Everything lives under window.__lie / .lie-* classnames to stay out of
# LinkedIn's way. Styling is deliberately minimal -- the only fancy thing on
# the page should be the Hollow Purple itself.
BOOTSTRAP_JS = r"""
(args) => {
  if (window.__lie) return true;
  const [textSels, cardSels, holeUri] = args;

  const style = document.createElement('style');
  style.textContent = `
    /* The animation: dim the post, converge, collide, lance through. */
    .lie-fx { position:absolute; inset:0; pointer-events:none; z-index:60; overflow:hidden;
      background:rgba(8,4,16,.82); animation:lieDim 1.35s ease forwards; }
    @keyframes lieDim { 0%{opacity:0} 12%{opacity:1} 82%{opacity:1}
                        100%{opacity:0} }
    .lie-orb { position:absolute; top:50%; left:50%; width:30px; height:30px;
      margin:-15px 0 0 -15px; border-radius:50%; opacity:0; }
    .lie-orb.b { background:radial-gradient(circle at 35% 35%,#fff,#38bdf8 42%,#0b4a7a 100%);
      box-shadow:0 0 22px 9px rgba(56,189,248,.75);
      animation:lieInL .5s cubic-bezier(.45,0,.85,.45) forwards; }
    .lie-orb.r { background:radial-gradient(circle at 35% 35%,#fff,#ff2d3d 42%,#6d0713 100%);
      box-shadow:0 0 22px 9px rgba(255,45,61,.7);
      animation:lieInR .5s cubic-bezier(.45,0,.85,.45) forwards; }
    @keyframes lieInL { 0%{opacity:0;transform:translateX(-260px) scale(.35)}
      20%{opacity:1} 100%{opacity:1;transform:translateX(-14px) scale(1.15)} }
    @keyframes lieInR { 0%{opacity:0;transform:translateX(260px) scale(.35)}
      20%{opacity:1} 100%{opacity:1;transform:translateX(14px) scale(1.15)} }
    .lie-flash { position:absolute; left:50%; top:50%; width:10px; height:10px;
      margin:-5px 0 0 -5px; border-radius:50%; background:#fff; opacity:0;
      animation:lieFlash .3s .48s ease-out forwards; }
    @keyframes lieFlash { 0%{opacity:0;transform:scale(.4)}
      35%{opacity:1;transform:scale(6)} 100%{opacity:0;transform:scale(13)} }
    /* The shot: the purple fires INTO the post -- a violet sphere that
       swells from the charge point and blows through, not a sideways bar. */
    .lie-ball { position:absolute; left:50%; top:50%; width:90px; height:90px;
      border-radius:50%; opacity:0; pointer-events:none;
      background:radial-gradient(circle at 40% 40%, #fff, #d8b4fe 30%,
        #a855f7 60%, #6d28d9 100%);
      box-shadow:0 0 60px 30px rgba(168,85,247,.9),
                 0 0 150px 75px rgba(124,58,237,.5);
      animation:lieShot .5s .55s ease-in forwards; }
    @keyframes lieShot {
      0%{opacity:0;transform:translate(-50%,-50%) scale(.2)}
      25%{opacity:1;transform:translate(-50%,-50%) scale(.9)}
      70%{opacity:1;transform:translate(-50%,-50%) scale(2.6)}
      100%{opacity:0;transform:translate(-50%,-50%) scale(3.4)} }

    /* The Gojo clip drives the channel beat when available: screen blend
       keys its black background out against the dim backdrop, the orbs
       stand down, and every beat stretches to land on the clip's starburst
       at ~2.2s. */
    .lie-chan { position:absolute; left:50%; top:50%; width:340px; height:340px;
      margin:-170px 0 0 -170px; object-fit:contain; opacity:0;
      pointer-events:none; mix-blend-mode:screen;
      animation:lieChan 2.38s linear forwards; }
    @keyframes lieChan { 0%{opacity:0;transform:scale(.82)}
      7%{opacity:1;transform:scale(1)} 88%{opacity:1;transform:scale(1.05)}
      100%{opacity:0;transform:scale(1.14)} }
    .lie-fx.hasvideo { animation-duration:3s; }
    .lie-fx.hasvideo .lie-orb { display:none; }
    .lie-fx.hasvideo .lie-flash { animation-delay:2.06s; }
    .lie-fx.hasvideo .lie-ball  { animation-delay:2.16s; }

    /* The aftermath: a hole punched straight through the post. */
    .lie-hole { position:absolute; left:50%; top:50%; pointer-events:none;
      z-index:55; background:url("${holeUri}") center/contain no-repeat;
      animation:lieHole .28s cubic-bezier(.2,.8,.3,1.25) forwards; }
    @keyframes lieHole {
      0%{opacity:0;transform:translate(-50%,-50%) scale(.25) rotate(-18deg)}
      100%{opacity:1;transform:translate(-50%,-50%) scale(1) rotate(0)} }

    /* Plain note, nothing fancy. */
    .lie-note { font-size:12px; color:#888; padding:4px 16px 8px; }
    .lie-note a { color:#888; text-decoration:underline; cursor:pointer; }
  `;
  document.head.appendChild(style);

  const L = {
    textSels, cardSels,
    verdicts: new Map(),   // key -> {slop, label, score}
    asked: new Set(),      // keys already sent for scoring
    animated: new Set(),   // keys that already played the full animation
    undone: new Set(),     // keys the user restored via undo
    nuked: 0,

    cardOf(n) {
      const li = n.closest("[role='listitem']");
      if (li) return li;
      for (const sel of this.cardSels) {
        const c = n.closest(sel);
        if (c) return c;
      }
      return null;
    },

    inView(el) {
      const r = el.getBoundingClientRect();
      return r.bottom > 0 && r.top < innerHeight && r.height > 0;
    },

    hole(card, key, v) {
      if (card.querySelector(':scope > .lie-hole')) return;
      card.style.position = 'relative';
      const h = document.createElement('div');
      h.className = 'lie-hole';
      // Big on purpose: the hole should blot out the post, not decorate it.
      const size = Math.min(card.offsetWidth * 0.95,
                            Math.max(340, card.offsetHeight * 1.2));
      h.style.width = h.style.height = size + 'px';
      const n = document.createElement('div');
      n.className = 'lie-note';
      n.innerHTML = 'hollow purple &mdash; <span></span> &middot; <a>undo</a>';
      n.querySelector('span').textContent = v.label + ' ' + v.score.toFixed(2);
      n.querySelector('a').onclick = () => {
        L.undone.add(key); h.remove(); n.remove();
      };
      card.appendChild(h);
      card.appendChild(n);
    },

    nuke(card, key, v) {
      if (this.undone.has(key)) return;
      if (card.querySelector(':scope > .lie-hole')) return;
      if (this.animated.has(key)) {     // recycled node: hole back, no replay
        this.hole(card, key, v);
        return;
      }
      // Fire only once the post is actually on screen; until then the
      // verdict just waits, and the next scan tries again.
      if (!this.inView(card)) return;
      this.animated.add(key);
      this.nuked += 1;
      card.style.position = 'relative';
      const fx = document.createElement('div');
      fx.className = 'lie-fx';
      fx.innerHTML = '<div class="lie-orb b"></div><div class="lie-orb r"></div>' +
                     '<div class="lie-flash"></div><div class="lie-ball"></div>';
      const clip = this.clipUrl;
      if (clip) {
        fx.classList.add('hasvideo');
        const vid = document.createElement('video');
        vid.className = 'lie-chan';
        vid.muted = true; vid.playsInline = true; vid.src = clip;
        fx.prepend(vid);
        vid.play().catch(() => {});
      }
      card.appendChild(fx);
      const holeAt = clip ? 2510 : 950;   // as the shot rips through
      setTimeout(() => this.hole(card, key, v), holeAt);
      setTimeout(() => fx.remove(), clip ? 3150 : 1550);
    },

    scan() {
      let nodes = [];
      for (const sel of this.textSels) {
        nodes = [...document.querySelectorAll(sel)];
        if (nodes.length) break;
      }
      const out = [];
      for (const n of nodes) {
        const text = (n.innerText || '').trim();
        if (text.length < 40) continue;
        const key = text.slice(0, 200).toLowerCase();
        const card = this.cardOf(n);
        if (!card) continue;
        const v = this.verdicts.get(key);
        if (v) {
          if (v.slop) this.nuke(card, key, v);
        } else if (!this.asked.has(key)) {
          this.asked.add(key);
          out.push({key, text});
        }
      }
      return out;
    },

    learn(results) {
      for (const [k, v] of Object.entries(results)) this.verdicts.set(k, v);
    },
  };
  window.__lie = L;
  return true;
}
"""


def watch(model_path: Path, poll: float = 1.2) -> None:
    from playwright.sync_api import sync_playwright

    from .predict import Classifier

    print("Loading model...")
    clf = Classifier(model_path)
    print("Ready. Opening LinkedIn -- scroll normally, slop gets pierced.\n")

    args = [list(TEXT_SELECTORS), list(POST_SELECTORS), HOLE_URI]
    scored = 0

    clip_path = next((p for p in CLIP_PATHS if p.exists()), None)
    clip_b64 = (
        base64.b64encode(clip_path.read_bytes()).decode("ascii")
        if clip_path else None
    )
    if clip_path:
        print(f"Gojo clip loaded ({clip_path}); it will drive the channel beat.")

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")

        try:
            while True:
                time.sleep(poll)
                try:
                    page.evaluate(BOOTSTRAP_JS, args)   # idempotent; survives navigation
                    if clip_b64 and page.evaluate(
                        "window.__lie.clipUrl === undefined"
                    ):
                        page.evaluate(CLIP_LOAD_JS, clip_b64)
                    fresh = page.evaluate("window.__lie.scan()") or []
                except Exception:
                    continue    # mid-navigation; try again next tick

                if not fresh:
                    continue
                verdicts = {}
                for item, verdict in zip(
                    fresh, clf.score_many([f["text"] for f in fresh])
                ):
                    if verdict is None:
                        continue
                    fired = [
                        (k, s) for k, s in verdict.scores.items()
                        if verdict.flagged.get(k) and k not in KEEP_KEYS
                    ]
                    fired.sort(key=lambda kv: -kv[1])
                    verdicts[item["key"]] = {
                        "slop": verdict.is_slop,
                        "label": PRETTY.get(fired[0][0], fired[0][0]) if fired else "",
                        "score": fired[0][1] if fired else 0.0,
                    }
                scored += len(verdicts)
                slop = sum(1 for v in verdicts.values() if v["slop"])
                if verdicts:
                    page.evaluate("r => window.__lie.learn(r)", verdicts)
                    # scan again immediately so an on-screen verdict fires now,
                    # not one poll interval later
                    page.evaluate("window.__lie.scan()")
                    print(f"  scored {scored} posts, pierced {slop} this round"
                          if slop else f"  scored {scored} posts")
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            ctx.close()
