"""Watch your live LinkedIn feed and hollow-purple slop as you scroll.

No OCR and no extension: the post text is already in the page DOM, and the
same saved browser session the collector uses can inject the effect straight
into linkedin.com. You scroll normally in the window this opens; a loop reads
each post as it renders, scores it with the local model, and slop gets the
orbs-collide-beam-shred treatment in place, collapsing into a tombstone with
a "show anyway" escape hatch.

LinkedIn virtualizes the feed (posts are re-rendered as you scroll), so
verdicts are cached per text key inside the page: a recycled post snaps back
to its tombstone instantly instead of re-animating, and "show anyway" is
remembered for the session.
"""

from __future__ import annotations

import time
from pathlib import Path

from .collect import PROFILE_DIR, POST_SELECTORS, TEXT_SELECTORS
from .schema import KEEP_KEYS

PRETTY = {
    "milestone": "genuine milestone",
    "helpful_info": "helpful information",
    "commercial_pitch": "commercial pitch",
    "empty_content": "says nothing",
    "engagement_bait": "engagement bait",
    "fabricated_story": "fabricated story",
}

# One idempotent bootstrap: styles, the SVG shred filter, and the in-page
# registry. Everything lives under window.__lie / .lie-* classnames to stay
# out of LinkedIn's way.
BOOTSTRAP_JS = r"""
(sels) => {
  if (window.__lie) return true;
  const [textSels, cardSels] = sels;

  const style = document.createElement('style');
  style.textContent = `
    .lie-fx { position:absolute; inset:0; pointer-events:none; z-index:60; }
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
    .lie-dissolving { filter:url(#lieShred);
      animation:lieFall .72s ease-in forwards; }
    @keyframes lieFall { 0%{opacity:1;transform:translateX(0)}
      55%{opacity:.5;transform:translateX(9px)}
      100%{opacity:0;transform:translateX(42px) scaleY(.93)} }
    .lie-hidden > *:not(.lie-stone) { display:none !important; }
    .lie-stone { display:flex; align-items:center; gap:10px;
      padding:11px 15px; margin:6px 0; border:1px solid #3b2d55;
      border-radius:10px; background:#170f24; color:#9a92b0;
      font:13.5px/1.5 ui-sans-serif,system-ui,sans-serif; }
    .lie-stone b { color:#c9a6ff; font-weight:600; }
    .lie-stone .lie-dot { width:7px; height:7px; border-radius:50%;
      background:#a855f7; box-shadow:0 0 9px 2px rgba(168,85,247,.85);
      flex:none; }
    .lie-stone .lie-score { margin-left:auto; color:#7d7395;
      font-size:12.5px; font-variant-numeric:tabular-nums; }
    .lie-stone a { color:#9a92b0; text-decoration:underline; cursor:pointer;
      font-size:12.5px; margin-left:10px; }
    .lie-stone a:hover { color:#e8e4f0; }
  `;
  document.head.appendChild(style);

  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('width', '0'); svg.setAttribute('height', '0');
  svg.style.position = 'absolute';
  svg.innerHTML = `<filter id="lieShred" x="-25%" y="-25%" width="150%" height="150%">
    <feTurbulence type="fractalNoise" baseFrequency="0.014 0.045"
                  numOctaves="3" seed="7" result="noise"/>
    <feDisplacementMap in="SourceGraphic" in2="noise" scale="80"
                       xChannelSelector="R" yChannelSelector="G"/>
  </filter>`;
  document.body.appendChild(svg);

  const L = {
    textSels, cardSels,
    verdicts: new Map(),   // key -> {slop, label, score}
    asked: new Set(),      // keys already sent for scoring
    animated: new Set(),   // keys that already played the full animation
    shown: new Set(),      // keys the user resurrected via "show anyway"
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

    stone(card, key, v) {
      if (card.querySelector(':scope > .lie-stone')) return;
      const s = document.createElement('div');
      s.className = 'lie-stone';
      s.innerHTML = '<span class="lie-dot"></span><span>Nuked &mdash; ' +
        '<b></b></span><span class="lie-score"></span><a>show anyway</a>';
      s.querySelector('b').textContent = v.label;
      s.querySelector('.lie-score').textContent = v.score.toFixed(2);
      s.querySelector('a').onclick = () => {
        L.shown.add(key);
        card.classList.remove('lie-hidden');
        s.remove();
      };
      card.prepend(s);
      card.classList.add('lie-hidden');
    },

    nuke(card, key, v) {
      if (this.shown.has(key) || card.classList.contains('lie-hidden')) return;
      if (this.animated.has(key)) {        // recycled node: no re-animation
        this.stone(card, key, v);
        return;
      }
      this.animated.add(key);
      this.nuked += 1;
      card.style.position = 'relative';
      const fx = document.createElement('div');
      fx.className = 'lie-fx';
      fx.innerHTML = '<div class="lie-orb b"></div><div class="lie-orb r"></div>' +
                     '<div class="lie-flash"></div><div class="lie-beam"></div>';
      card.appendChild(fx);
      setTimeout(() => card.classList.add('lie-dissolving'), 640);
      setTimeout(() => {
        card.classList.remove('lie-dissolving');
        fx.remove();
        this.stone(card, key, v);
      }, 1420);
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
    print("Ready. Opening LinkedIn -- scroll normally, slop gets nuked.\n")

    sels = [list(TEXT_SELECTORS), list(POST_SELECTORS)]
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
                    page.evaluate(BOOTSTRAP_JS, sels)   # idempotent; survives navigation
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
                    print(f"  scored {scored} posts, nuked {slop} this round"
                          if slop else f"  scored {scored} posts")
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            ctx.close()
