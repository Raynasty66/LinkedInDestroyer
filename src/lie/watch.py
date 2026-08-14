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

from .collect import PROFILE_DIR, POST_SELECTORS, TEXT_SELECTORS
from .fx import HOLE_URI
from .schema import KEEP_KEYS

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
    .lie-fx { position:absolute; inset:0; pointer-events:none; z-index:60;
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
    .lie-beam { position:absolute; left:50%; top:50%; height:22px; width:0;
      margin-top:-11px; border-radius:11px; opacity:0;
      background:linear-gradient(90deg, rgba(168,85,247,0) 0%,
        rgba(168,85,247,.85) 12%, #fff 46%, #f5e9ff 54%,
        rgba(168,85,247,.85) 88%, rgba(168,85,247,0) 100%);
      box-shadow:0 0 30px 12px rgba(168,85,247,.72),
                 0 0 80px 30px rgba(124,58,237,.42);
      animation:lieLance .55s .58s cubic-bezier(.2,.7,.3,1) forwards; }
    @keyframes lieLance {
      0%{opacity:0;width:0;left:50%;transform:translateX(-50%) scaleY(.25)}
      18%{opacity:1;transform:translateX(-50%) scaleY(1)}
      55%{opacity:1;width:130%;left:50%;transform:translateX(-50%) scaleY(1)}
      100%{opacity:0;width:170%;left:105%;transform:translateX(-50%) scaleY(.6)} }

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
      // Scale the hole to the post so it pierces it, not its neighbors.
      const size = Math.min(260, Math.max(100, card.offsetHeight * 0.8));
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
                     '<div class="lie-flash"></div><div class="lie-beam"></div>';
      card.appendChild(fx);
      setTimeout(() => this.hole(card, key, v), 660);   // as the beam passes
      setTimeout(() => fx.remove(), 1400);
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
