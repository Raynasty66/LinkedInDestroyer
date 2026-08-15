// LinkedInDestroyer content script: hollow-purples slop as you scroll.
//
// HOW THIS FILE WORKS, start to finish:
//
//   1. Every 1.2 seconds, the SCANNER (bottom of this file) reads the text
//      of each post on screen.
//   2. Each post's text is judged. Who condemns a post depends on MODE
//      (one constant, further down): "killwords" destroys only posts
//      mentioning AI, YC, Claude, GPT and friends; "model" also lets the
//      trained model's slop verdicts destroy. The model scores every
//      post either way. Nothing ever leaves your machine.
//   3. A condemned post that is on screen gets THE SHOW (middle of this
//      file), a 4.2-second sequence timed to the Gojo audio:
//
//        0.0s  conjure()  blue floods the left half of the tab, red the
//                         right, merging into one purple wash
//        2.2s  the loom   the orb is still behind you; only its light
//                         rises from the bottom edge while the whoosh plays
//        3.6s  flyby()    the orb rips past your shoulder and slams into
//                         the post, shrinking with real perspective
//        4.2s  IMPACT     crash sound peaks, hole() punches through the
//                         card, shatter() explodes the post into random
//                         pieces that fly out of the tab, debris() rains
//                         small chunks and embers after
//
//   4. The hole stays. The post underneath is never modified.
//
// Everything visual is defined once in the <style> block below; the
// functions only create elements and move them.

(() => {
  if (window.top !== window) return; // main frame only

  const HOLE_URI = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMDAgMjAwIj4KPHBhdGggZD0iTTE3OCAxMDAgTDE1MCAxMTIgTDE3MyAxNDIgTDEzNiAxMzIgTDE0MCAxNTcgTDExMSAxNDMKTDEwMyAxODIgTDkzIDE2MCBMNzQgMTcxIEw3MyAxMzIgTDQ3IDE0MyBMMjYgMTMwIEw1NSAxMDggTDI4IDk2Ckw1MiA4NiBMMjggNjIgTDYwIDYyIEw1OCAzOCBMODUgNTggTDg4IDE2IEwxMDQgNDIgTDEyMyAyOCBMMTI4IDYxCkwxNTkgNDYgTDE0OSA3NCBMMTcxIDgxIFoiIGZpbGw9IiMwMDAiLz4KPC9zdmc+";

  // ------------------------------------------------------------------
  // WHERE TO FIND POSTS. LinkedIn renames its CSS classes constantly, so
  // each list is ordered newest-markup-first; the scanner uses the first
  // selector that matches anything. TEXT_SELS finds a post's text,
  // CARD_SELS finds the card element that contains it.
  // ------------------------------------------------------------------
  const TEXT_SELS = [
    "[data-testid='expandable-text-box']",
    "[data-view-name='feed-commentary']",
    "div.update-components-text",
    "span.break-words",
  ];
  const CARD_SELS = [
    "[data-testid='mainFeed'] [role='listitem']",
    "[data-view-name='feed-full-update']",
    "div.feed-shared-update-v2",
    "div[data-urn*='activity']",
    "article",
  ];

  // ------------------------------------------------------------------
  // THE LOOK. All colors, sizes, and keyframe animations live in this one
  // stylesheet, injected into the page. Class names all start with "lie-".
  // ------------------------------------------------------------------
  const style = document.createElement("style");
  style.textContent = `
    /* One timeline for every mode, matched to the scene audio:
       0-2.2s incantation (charge), 2.2-4.1s the orb travels, 4.2s impact. */
    .lie-fx { position:absolute; inset:0; pointer-events:none; z-index:60; overflow:hidden;
      background:rgba(8,4,16,.82); animation:lieDim 4.4s ease forwards; }
    /* The dim holds until the very moment of impact, then cuts out with
       the purple wash -- the hole appears as everything purple vanishes. */
    @keyframes lieDim { 0%{opacity:0} 12%{opacity:1} 95%{opacity:1}
                        100%{opacity:0} }
    /* While the whoosh sound soars, the orb is still BEHIND the viewer:
       nothing on screen but its light rising up from the bottom edge,
       brighter and brighter, until the strike. */
    .lie-loom { position:fixed; inset:0; pointer-events:none;
      will-change:opacity; z-index:2147482000; opacity:0; background:
      radial-gradient(120% 95% at 50% 120%, rgba(233,213,255,.9),
        rgba(168,85,247,.55) 42%, rgba(124,58,237,.25) 62%,
        rgba(124,58,237,0) 75%);
      animation:lieLoom 1.2s ease-in forwards; }
    @keyframes lieLoom { 0%{opacity:0} 55%{opacity:.5} 100%{opacity:1} }
    /* While the whoosh sound soars, the purple is alive: two more shades
       of it -- pale lilac low-left, deep violet low-right -- breathe in
       and out over the base glow. Colors only; the orb is still unseen. */
    .lie-loom::after { content:""; position:absolute; inset:0; opacity:0;
      will-change:opacity; background:
      radial-gradient(130% 85% at 16% 114%, rgba(216,180,254,.75),
        rgba(216,180,254,0) 58%),
      radial-gradient(130% 85% at 84% 114%, rgba(107,33,168,.8),
        rgba(107,33,168,0) 58%);
      animation:lieLoomPulse 1.05s ease-in-out infinite alternate; }
    @keyframes lieLoomPulse { from{opacity:.12} to{opacity:.85} }
    /* The travel: the orb lives on the PAGE, not in the post. It blows in
       past the viewer's shoulder -- screen-filling, motion-blurred -- then
       shrinks with true 1/z perspective as it homes onto the slop post.
       Position and scale come from a rAF loop (see flyby()) so it lands on
       the post even if the feed is scrolling under it. */
    .lie-comet { position:fixed; left:0; top:0; pointer-events:none;
      z-index:2147482001; will-change:transform; }
    .lie-comet .t { position:absolute; right:26px; top:-60px; width:900px;
      height:120px; transform-origin:right center; border-radius:60px;
      background:linear-gradient(90deg, rgba(168,85,247,0),
        rgba(168,85,247,.55) 60%, rgba(216,180,254,.85)); }
    .lie-comet .o { position:absolute; left:-60px; top:-60px; width:120px;
      height:120px; border-radius:50%;
      background:radial-gradient(circle at 42% 42%, #fff, #e9d5ff 26%,
        #a855f7 62%, #6d28d9 100%);
      box-shadow:0 0 70px 35px rgba(168,85,247,.9),
                 0 0 190px 95px rgba(124,58,237,.5); }
    /* When the sprite (hollow-orb.png) is present it replaces the gradient:
       the churning energy ball itself, slowly rolling as it flies. */
    .lie-comet .o.art { background:none; box-shadow:none; border-radius:0;
      animation:lieSpin 1.4s linear infinite; }
    .lie-comet .o.art img { width:100%; height:100%; display:block; }
    @keyframes lieSpin { to { transform:rotate(360deg); } }
    /* The detonation at impact: a white-violet core burst, two expanding
       shockwave rings, a fan of light rays at random angles -- and the
       whole page shakes for a third of a second. */
    .lie-det { position:fixed; pointer-events:none; z-index:2147482001; }
    .lie-det > div { position:absolute; left:0; top:0; opacity:0; }
    .lie-det .core { width:160px; height:160px; margin:-80px 0 0 -80px;
      border-radius:50%;
      background:radial-gradient(circle, #fff 22%, #e9d5ff 45%,
        rgba(168,85,247,.75) 70%, rgba(124,58,237,0) 100%);
      animation:lieDetCore .5s cubic-bezier(.1,.7,.3,1) forwards; }
    @keyframes lieDetCore { 0%{opacity:1;transform:scale(.25)}
      55%{opacity:1;transform:scale(4.2)} 100%{opacity:0;transform:scale(5.2)} }
    .lie-det .ring { width:120px; height:120px; margin:-60px 0 0 -60px;
      border-radius:50%; border:14px solid rgba(216,180,254,.95);
      box-shadow:0 0 40px 10px rgba(168,85,247,.7);
      animation:lieDetRing .6s cubic-bezier(.1,.7,.3,1) forwards; }
    .lie-det .ring.late { border-width:8px; animation-delay:.12s; }
    @keyframes lieDetRing { 0%{opacity:1;transform:scale(.3)}
      100%{opacity:0;transform:scale(7)} }
    .lie-det .ray { width:230px; height:7px; margin:-4px 0 0 0;
      transform-origin:left center; border-radius:4px;
      background:linear-gradient(90deg, #fff,
        rgba(216,180,254,.9) 40%, rgba(168,85,247,0));
      animation:lieDetRay .45s ease-out forwards; }
    @keyframes lieDetRay { 0%{opacity:1;transform:rotate(var(--a)) scaleX(.25)}
      70%{opacity:1} 100%{opacity:0;transform:rotate(var(--a)) scaleX(1.6)} }
    .lie-shake { animation:lieShake .4s linear; }
    @keyframes lieShake { 0%{transform:translate(0,0)}
      15%{transform:translate(-9px,6px)} 30%{transform:translate(8px,-5px)}
      45%{transform:translate(-6px,-6px)} 60%{transform:translate(6px,4px)}
      75%{transform:translate(-3px,2px)} 100%{transform:translate(0,0)} }
    /* The crash blows the POST ITSELF apart: the card is cloned into
       randomized fracture pieces (clip-path) that pixel-perfectly
       reassemble it for one frame, then EXPLODE. Motion is a real physics
       loop in shatter() -- blast impulse out and up, gravity bending every
       arc -- so pieces rain out of the tab. The real post is untouched
       underneath. */
    /* The wreckage rides the TAB, not the post: a fixed overlay pinned at
       the card's screen position, above all of LinkedIn's UI, so pieces
       fly across the entire viewport instead of the post's own column. */
    .lie-burst { position:fixed; z-index:2147482001; pointer-events:none; }
    .lie-piece { position:absolute; inset:0; background:#fff; overflow:hidden;
      will-change:transform;
      /* drop-shadow hugs the clip-path outline, so each chunk reads as a
         physical piece with depth even over LinkedIn's white page. Kept
         SMALL: big soft shadows cost hundreds of ms to rasterize. */
      filter:drop-shadow(0 3px 4px rgba(0,0,0,.45)); }

    /* The destruction rumbles on after impact: chunks of the post tumble
       out of the hole and violet embers spit outward, riding the tail of
       the blast audio. Children of the post, so they scroll with it. */
    .lie-shard { position:absolute; z-index:56; pointer-events:none;
      background:#0c0b10; opacity:0;
      clip-path:polygon(50% 0, 100% 38%, 78% 100%, 12% 82%, 0 30%);
      animation:lieFall cubic-bezier(.5,.05,.9,.4) forwards; }
    @keyframes lieFall { 0%{opacity:1; transform:translate(0,0) rotate(0)}
      75%{opacity:1}
      100%{opacity:0; transform:translate(var(--dx), 640px) rotate(var(--rot))} }
    .lie-spark { position:absolute; z-index:56; pointer-events:none;
      width:6px; height:6px; border-radius:50%; background:#e9d5ff;
      box-shadow:0 0 12px 4px rgba(168,85,247,.85); opacity:0;
      animation:lieSpark ease-out forwards; }
    @keyframes lieSpark { 0%{opacity:1; transform:translate(0,0) scale(1.1)}
      100%{opacity:0; transform:translate(var(--dx), var(--dy)) scale(.25)} }
    .lie-hole { position:absolute; left:50%; top:50%; pointer-events:none;
      z-index:55; background:url("${HOLE_URI}") center/100% 100% no-repeat;
      animation:lieHole .28s cubic-bezier(.2,.8,.3,1.25) forwards; }
    @keyframes lieHole {
      0%{opacity:0;transform:translate(-50%,-50%) scale(.25) rotate(-18deg)}
      100%{opacity:1;transform:translate(-50%,-50%) scale(1) rotate(0)} }

    /* The conjuring, on the page itself: blue gathers from the left edge,
       red from the right, and they merge into one purple hue over all of
       LinkedIn -- then everything clears as the orb flies. */
    .lie-charge { position:fixed; inset:0; pointer-events:none;
      z-index:2147482000; }
    .lie-charge > div { position:absolute; inset:0; opacity:0;
      will-change:transform,opacity;   /* rasterize up front, not mid-show */
      animation-duration:var(--lieDur, 2.2s);
      animation-fill-mode:forwards; animation-timing-function:ease; }
    /* Blue owns the whole left half of the tab, red the whole right, both
       reaching past center so they visibly meet... */
    .lie-charge .b { background:
      radial-gradient(150% 140% at -20% 50%, rgba(56,189,248,.75),
                      rgba(56,189,248,.35) 55%, rgba(56,189,248,0) 78%);
      transform-origin:left center; animation-name:lieChargeSide; }
    .lie-charge .r { background:
      radial-gradient(150% 140% at 120% 50%, rgba(255,45,61,.7),
                      rgba(255,45,61,.32) 55%, rgba(255,45,61,0) 78%);
      transform-origin:right center; animation-name:lieChargeSide; }
    @keyframes lieChargeSide {
      0%   { opacity:0; transform:scaleX(.6); }
      15%  { opacity:1; }
      42%  { opacity:1; transform:scaleX(1.25); }
      60%  { opacity:0; transform:scaleX(1.45); }
      100% { opacity:0; } }
    /* ...then the purple closes IN from every edge -- peripheral vision
       first, center last -- like it is wrapping around from behind you.
       An oversized vignette scaling down does the enveloping. */
    .lie-charge .p { left:-25%; top:-25%; right:-25%; bottom:-25%;
      inset:auto; width:150%; height:150%; background:
      radial-gradient(50% 50% at 50% 50%, rgba(168,85,247,0) 26%,
                      rgba(168,85,247,.45) 55%, rgba(124,58,237,.8) 82%,
                      rgba(88,28,135,.95) 100%);
      animation-name:lieChargeWrap; }
    @keyframes lieChargeWrap {
      0%   { opacity:0;  transform:scale(2.1); }
      30%  { opacity:0;  transform:scale(2.1); }
      55%  { opacity:1;  transform:scale(1.35); }
      96%  { opacity:.95; transform:scale(1); }
      100% { opacity:0;  transform:scale(.98); } }
  `;
  document.head.appendChild(style);

  // ------------------------------------------------------------------
  // SOUNDS AND THE ORB SPRITE. These files are optional extras dropped
  // into the extension folder (they are not in the repo). Everything
  // works without them: no files means a silent run and a CSS-drawn orb.
  // ------------------------------------------------------------------

  // Two sounds, two moments: hollow-sound.* is Gojo conjuring (plays with
  // the page charge), hollow-impact.* is the blast (plays as the hole
  // punches). Chrome may decline autoplay until the user has interacted
  // with the page; a muted rejection is fine.
  const sounds = { conjure: null, impact: null };
  function loadSound(slot, files, i) {
    if (i >= files.length) return;
    fetch(chrome.runtime.getURL(files[i]))
      .then((r) => (r.ok ? r.blob() : Promise.reject()))
      .then((b) => { sounds[slot] = URL.createObjectURL(b); })
      .catch(() => loadSound(slot, files, i + 1));
  }
  loadSound("conjure", ["hollow-sound.mp3", "hollow-sound.ogg"], 0);
  loadSound("impact", ["hollow-impact.mp3", "hollow-impact.ogg"], 0);

  // The orb's face: a churning Hollow Purple energy-ball sprite. Ships
  // outside the repo like the sounds; the CSS gradient stands in if absent.
  let orbArt = null;
  fetch(chrome.runtime.getURL("hollow-orb.png"))
    .then((r) => (r.ok ? r.blob() : Promise.reject()))
    .then((b) => {
      orbArt = URL.createObjectURL(b);
      // Decode the image NOW so the first strike does not stall on it.
      const warm = new Image();
      warm.src = orbArt;
      if (warm.decode) warm.decode().catch(() => {});
    })
    .catch(() => {});

  // Same for the hole artwork: decode once at startup, not at impact.
  const holeWarm = new Image();
  holeWarm.src = HOLE_URI;

  function playSound(slot, volume) {
    if (!sounds[slot]) return;
    const a = new Audio(sounds[slot]);
    a.volume = volume;
    a.play().catch(() => {});
  }

  // ------------------------------------------------------------------
  // THE SHOW. Each function below is one visual beat of the sequence;
  // nuke() further down schedules them on the timeline.
  // ------------------------------------------------------------------

  // The orb zooms past the viewer and away to the post: it enters from a
  // bottom corner of the SCREEN at screen-filling size (that is the "past
  // your shoulder" moment) and both its position and scale follow a 1/z
  // pinhole projection toward the post's center, re-read every frame so it
  // still lands if the feed scrolls mid-flight. Close = blurred, far = sharp.
  // Builds the comet ahead of time, parked at its start position at full
  // size but invisible -- so its big textures are already rasterized when
  // the strike begins instead of causing a freeze in that frame.
  // (No CSS blur anywhere here on purpose: blurring a screen-filling
  // layer every frame is what used to cause visible freezes. The sprite's
  // own soft glow plus sheer speed sell the motion instead.)
  function makeComet(card) {
    const el = document.createElement("div");
    el.className = "lie-comet";
    el.innerHTML = '<div class="t"></div><div class="o"></div>';
    if (orbArt) {
      const o = el.lastChild;
      o.className = "o art";
      const img = document.createElement("img");
      img.src = orbArt;
      o.appendChild(img);
    }
    const r0 = card.getBoundingClientRect();
    const side = r0.left + r0.width / 2 < innerWidth / 2 ? 1.25 : -0.25;
    el._sx = innerWidth * side;            // enter from the emptier side...
    el._sy = innerHeight * 1.3;            // ...and from below the viewer
    el._smax = (2.3 * Math.max(innerWidth, innerHeight)) / 120;
    el.style.opacity = "0.01";
    el.style.transform =
      `translate(${el._sx}px,${el._sy}px) scale(${el._smax})`;
    document.body.appendChild(el);
    return el;
  }

  // BUTTER RULE: no JavaScript moves anything per-frame. The whole flight
  // path is computed up front into keyframes and handed to the browser's
  // compositor thread (element.animate), which keeps playing at full frame
  // rate even when LinkedIn's main thread stalls completely.
  function flyby(card, dur, onImpact, prepped) {
    const el = prepped || makeComet(card);
    const trail = el.firstChild;
    const sx = el._sx;
    const sy = el._sy;
    const smax = el._smax;
    const K = 9;                           // depth: z runs 1 -> 1+K
    const zEnd = 1 / (1 + K);
    const r = card.getBoundingClientRect();
    const tx = r.left + r.width / 2;
    const ty = r.top + r.height / 2;
    const kf = [];
    const trailKf = [];
    const STEPS = 40;
    for (let i = 0; i <= STEPS; i++) {
      const t = i / STEPS;
      // The 1/z curve parks the orb at the post well before the flight
      // time is up; compressing t so p reaches ~0.05 exactly at t=1 keeps
      // it moving every single frame until the detonation.
      const u = Math.pow(t * 0.755, 1.5);
      const z = 1 / (1 + K * u);                 // 1 (at your ear) -> 1/10
      const p = (z - zEnd) / (1 - zEnd);         // same curve, mapped 1 -> 0
      const x = tx + (sx - tx) * p;
      const y = ty + (sy - ty) * p;
      const s = Math.max(0.5, smax * p);
      const a = Math.atan2(ty - y, tx - x) || 0;
      kf.push({
        transform: `translate(${x}px,${y}px) rotate(${a}rad) scale(${s})`,
        opacity: t < 0.04 ? t / 0.04 : 1,
      });
      trailKf.push({ opacity: 0.25 + 0.75 * p });  // long smear near, dot far
    }
    const anim = el.animate(kf,
      { duration: dur, easing: "linear", fill: "forwards" });
    trail.animate(trailKf,
      { duration: dur, easing: "linear", fill: "forwards" });
    anim.onfinish = () => {
      // Impact: orb gone, explosion on, hole punched, pieces flying --
      // one continuous motion with no timer gap.
      el.remove();
      detonate(tx, ty);
      if (onImpact) onImpact();
    };
  }

  // The explosion at the moment the orb lands: core flash + shockwave
  // rings + a fan of rays, and the whole page shudders from the hit.
  function detonate(x, y) {
    const d = document.createElement("div");
    d.className = "lie-det";
    d.style.left = x + "px";
    d.style.top = y + "px";
    let html = '<div class="core"></div><div class="ring"></div>' +
      '<div class="ring late"></div>';
    for (let i = 0; i < 12; i++) {
      html += `<div class="ray" style="--a:${Math.round(Math.random() * 360)}deg;` +
        `animation-delay:${Math.round(Math.random() * 90)}ms"></div>`;
    }
    d.innerHTML = html;
    document.body.appendChild(d);
    document.body.classList.add("lie-shake");
    setTimeout(() => {
      d.remove();
      document.body.classList.remove("lie-shake");
    }, 800);
  }

  function conjure(ms) {
    if (document.querySelector(".lie-charge")) return;   // one at a time
    const c = document.createElement("div");
    c.className = "lie-charge";
    c.style.setProperty("--lieDur", ms + "ms");
    c.innerHTML = '<div class="b"></div><div class="r"></div><div class="p"></div>';
    document.body.appendChild(c);
    setTimeout(() => c.remove(), ms + 200);
    playSound("conjure", 0.7);
  }

  // ------------------------------------------------------------------
  // DECIDING WHAT DIES. A post is identified by its first 200 characters
  // (its "key"), so the same post seen twice -- LinkedIn re-renders cards
  // as you scroll -- keeps one verdict and is never animated twice.
  // ------------------------------------------------------------------

  // WHO PULLS THE TRIGGER -- flip this one word to switch versions:
  //   "killwords"  only the KILL list below destroys (AI, YC, Claude...)
  //   "model"      the trained model's slop verdicts destroy too
  // Either way the model scores every post and stamps its opinion on the
  // card as data-lie-verdict (handy in DevTools).
  const MODE = "killwords";

  // THE KILL LIST: any post mentioning one of these is destroyed on
  // sight, in both modes.
  const KILL = [
    { re: /\bA\.?I\.?\b/, label: "says AI" },
    { re: /y\s*combinator|\bYC\b/, label: "Y Combinator" },
    { re: /claude/i, label: "Claude" },
    { re: /GPT/i, label: "GPT" },
    { re: /OpenAI/i, label: "OpenAI" },
    { re: /anthropic/i, label: "Anthropic" },
    { re: /\bLLMs?\b/, label: "LLM" },
    { re: /agentic/i, label: "agentic" },
    { re: /copilot/i, label: "Copilot" },
    { re: /gemini/i, label: "Gemini" },
  ];

  const verdicts = new Map();   // key -> the decision for that post
  const asked = new Set();      // keys already sent to the model
  const animated = new Set();   // keys that already had their show
  let firing = false;  // one spectacle at a time; the next slop post waits
  let serverDown = false;

  const cardOf = (n) => {
    const li = n.closest("[role='listitem']");
    if (li) return li;
    for (const sel of CARD_SELS) {
      const c = n.closest(sel);
      if (c) return c;
    }
    return null;
  };

  const inView = (el) => {
    const r = el.getBoundingClientRect();
    return r.bottom > 0 && r.top < innerHeight && r.height > 0;
  };

  function hole(card) {
    if (card.querySelector(":scope > .lie-hole")) return;
    card.style.position = "relative";
    const h = document.createElement("div");
    h.className = "lie-hole";
    // The hole stretches to the post's own shape, oversized so its black
    // core (~55% of the artwork) blots out the WHOLE post -- tall image
    // posts included -- with the cracks spilling past the edges.
    h.style.width = card.offsetWidth * 1.75 + "px";
    h.style.height = card.offsetHeight * 1.75 + "px";
    card.appendChild(h);
  }

  // Builds the pieces HIDDEN and hands back an ignite() function. Cloning
  // a card into a dozen pieces is the most expensive moment of the whole
  // show, so it happens during the strike (600ms early), and the crash
  // frame only has to flip them visible and start the physics.
  function shatter(card) {
    const w = card.offsetWidth;
    const h = card.offsetHeight;
    const wrap = document.createElement("div");
    wrap.className = "lie-burst";
    // Invisible but PAINTED (unlike visibility:hidden): the browser
    // rasterizes every piece ahead of time, so revealing them at impact
    // costs one opacity flip instead of a dozen rasters in one frame.
    // Position now, re-pin at impact in case the feed scrolled meanwhile.
    wrap.style.opacity = "0.001";
    const v0 = card.getBoundingClientRect();
    wrap.style.left = v0.left + "px";
    wrap.style.top = v0.top + "px";
    wrap.style.width = v0.width + "px";
    wrap.style.height = v0.height + "px";
    const src = card.cloneNode(true);
    src.querySelectorAll(
      ".lie-fx,.lie-hole,.lie-burst,.lie-shard,.lie-spark,video,iframe"
    ).forEach((e) => e.remove());
    src.removeAttribute("data-lie-verdict");

    // The pieces are the PUNCHED-OUT MATERIAL: the fracture polygons only
    // cover the hole's footprint at the card's center, so what flies is
    // exactly the chunk of post the orb blew out -- the rest of the card
    // stays where it is, around the new hole. 6-8 spokes fan out from a
    // jittered impact point, every vertex at its own random radius, and
    // most sectors crack again partway -- no two shatters are alike.
    const cx = 50 + Math.random() * 24 - 12;
    const cy = 50 + Math.random() * 24 - 12;
    const N = 6 + Math.floor(Math.random() * 3);
    const spokes = [];
    for (let i = 0; i < N; i++) {
      spokes.push({
        a: ((i + Math.random() * 0.6 - 0.3) / N) * 2 * Math.PI,
        rIn: 14 + Math.random() * 18,     // vertex radii are per-spoke
        rOut: 40 + Math.random() * 26,    // ...and stop at the hole's rim
      });
    }
    spokes.push(spokes[0]);  // close the fan
    const pt = (a, rad) =>
      cx + Math.cos(a) * rad + "% " + (cy + Math.sin(a) * rad) + "%";
    const parts = [];
    const piece = (poly, am, slow) => {
      const p = document.createElement("div");
      p.className = "lie-piece";
      p.style.clipPath = poly;
      const c = src.cloneNode(true);
      c.style.cssText =
        `width:${w}px;height:${h}px;margin:0;pointer-events:none;`;
      p.appendChild(c);
      wrap.appendChild(p);
      // Three clean fates, no diagonal arcs: a chunk either DROPS straight
      // down under full gravity, or is blasted straight OUT to the left or
      // right -- so fast that gravity barely bends it before it exits.
      // Which side it takes comes from where it sits around the blast.
      let vx;
      let vy;
      let g;
      if (slow || Math.random() < 0.3) {           // straight down
        vx = Math.random() * 80 - 40;
        vy = 120 + Math.random() * 280;
        g = 1;
      } else if (Math.cos(am) < 0) {               // out to the left
        vx = -(900 + Math.random() * 800);
        vy = Math.random() * 120 - 60;
        g = 0.22;
      } else {                                     // out to the right
        vx = 900 + Math.random() * 800;
        vy = Math.random() * 120 - 60;
        g = 0.22;
      }
      parts.push({
        el: p, vx, vy, g,
        w: (Math.random() < 0.5 ? -1 : 1) * (100 + Math.random() * 380),
      });
    };
    const queue = [];
    for (let i = 0; i < N; i++) {
      const s0 = spokes[i];
      const s1 = spokes[i + 1];
      const am = (s0.a + (i + 1 === N ? s0.a + (2 * Math.PI) / N : s1.a)) / 2;
      const rm = (s0.rIn + s1.rIn) / 2 * (0.85 + Math.random() * 0.6);
      const ro = (s0.rOut + s1.rOut) / 2 * (0.95 + Math.random() * 0.35);
      if (Math.random() < 0.75) {
        queue.push([`polygon(${cx}% ${cy}%, ${pt(s0.a, s0.rIn)}, ` +
          `${pt(am, rm)}, ${pt(s1.a, s1.rIn)})`, am, true]);
        queue.push([`polygon(${pt(s0.a, s0.rIn)}, ${pt(am, rm)}, ` +
          `${pt(s1.a, s1.rIn)}, ${pt(s1.a, s1.rOut)}, ` +
          `${pt(am, ro)}, ${pt(s0.a, s0.rOut)})`, am, false]);
      } else {
        queue.push([`polygon(${cx}% ${cy}%, ${pt(s0.a, s0.rOut)}, ` +
          `${pt(am, ro)}, ${pt(s1.a, s1.rOut)})`, am, false]);
      }
    }
    document.body.appendChild(wrap);
    // Cloning a card a dozen times in one go visibly stalls the conjure,
    // so build ONE piece per frame -- the whole set is ready long before
    // impact, and no single frame pays for more than one clone.
    (function buildNext(i) {
      if (i >= queue.length) return;
      piece(queue[i][0], queue[i][1], queue[i][2]);
      requestAnimationFrame(() => buildNext(i + 1));
    })(0);

    return function ignite() {
      // Pin the (fixed-position) wreckage overlay exactly over the card
      // as it sits on screen RIGHT NOW, then let physics take it.
      const view = card.getBoundingClientRect();
      wrap.style.left = view.left + "px";
      wrap.style.top = view.top + "px";
      wrap.style.width = view.width + "px";
      wrap.style.height = view.height + "px";
      wrap.style.opacity = "1";

      // Same butter rule as the flyby: integrate each chunk's whole arc
      // (blast impulse + gravity) into keyframes NOW and let the
      // compositor thread play them -- main-thread stalls cannot stutter
      // the wreckage. A piece's animation ends when it exits the tab.
      const G = 2600;                 // px/s^2 -- gravity does the ending
      const DT = 1 / 30;
      for (const q of parts) {
        const kf = [];
        let x = 0;
        let y = 0;
        let rot = 0;
        let vy = q.vy;
        for (let i = 0; i < 96; i++) {          // up to ~3.2s of flight
          kf.push({ transform:
            `translate(${x}px,${y}px) rotate(${rot}deg)` });
          vy += G * q.g * DT;
          x += q.vx * DT;
          y += vy * DT;
          rot += q.w * DT;
          if (view.top + y > innerHeight + 260 ||
              Math.abs(x) > innerWidth + 300) break;
        }
        kf.push({ transform: `translate(${x}px,${y}px) rotate(${rot}deg)` });
        const anim = q.el.animate(kf,
          { duration: (kf.length - 1) * DT * 1000,
            easing: "linear", fill: "forwards" });
        anim.onfinish = () => q.el.remove();
      }
      setTimeout(() => wrap.remove(), 3400);
    };
  }

  function debris(card) {
    const spawn = (cls, n, make) => {
      for (let i = 0; i < n; i++) {
        const d = document.createElement("div");
        d.className = cls;
        d.style.left = 50 + (Math.random() * 26 - 13) + "%";
        d.style.top = 50 + (Math.random() * 18 - 9) + "%";
        make(d);
        card.appendChild(d);
        setTimeout(() => d.remove(), 3600);
      }
    };
    spawn("lie-shard", 12, (d) => {
      const w = 7 + Math.random() * 15;
      d.style.width = w + "px";
      d.style.height = w * (0.6 + Math.random() * 0.8) + "px";
      d.style.setProperty("--dx", (Math.random() * 260 - 130) + "px");
      d.style.setProperty("--rot", (Math.random() * 760 - 380) + "deg");
      d.style.animationDuration = 1.4 + Math.random() * 1.3 + "s";
      d.style.animationDelay = Math.random() * 0.9 + "s";
    });
    spawn("lie-spark", 10, (d) => {
      const a = Math.random() * 2 * Math.PI;
      const r = 90 + Math.random() * 190;
      d.style.setProperty("--dx", Math.cos(a) * r + "px");
      d.style.setProperty("--dy", (Math.sin(a) * r - 40) + "px");
      d.style.animationDuration = 0.6 + Math.random() * 1.1 + "s";
      d.style.animationDelay = Math.random() * 0.7 + "s";
    });
  }

  // ------------------------------------------------------------------
  // THE FULL SEQUENCE. nuke() is the conductor: it checks that this post
  // should (still) get the show, then schedules every beat on one
  // timeline matched to the audio.
  // ------------------------------------------------------------------
  function nuke(card, key, v) {
    if (card.querySelector(":scope > .lie-hole")) return;    // already done
    if (card.querySelector(":scope > .lie-fx")) return;      // mid-animation
    if (animated.has(key)) { hole(card); return; }           // seen before:
                                 // LinkedIn re-rendered the card, so just
                                 // put the hole back without re-animating
    if (!inView(card)) return;   // fire only once it is actually on screen
    if (firing) return;          // another nuke is mid-flight; retry next tick
    firing = true;
    animated.add(key);
    card.style.position = "relative";
    const fx = document.createElement("div");
    fx.className = "lie-fx";
    card.appendChild(fx);
    // Matched to the scene audio: incantation ends ~2.2s. Then the orb
    // soars BEHIND the viewer (only its light rising from the bottom of
    // the screen) while the whoosh plays, and at 3.4s it rips past and
    // slams into the post in under a second. Impact at 4.2s.
    const loomAt = 2200;
    const flyAt = 3600;     // the strike is the last 600ms before impact
    const impactAt = 3700;  // blast clip's crash peak sits 0.5s in -> 4200
    const holeAt = 4200;
    const doneAt = 4500;
    conjure(holeAt);   // page-wide blue+red merging to purple, ends on impact
    let loom = null;
    let ignite = null;
    let comet = null;
    setTimeout(() => {
      loom = document.createElement("div");
      loom.className = "lie-loom";
      loom.style.animationDuration = flyAt - loomAt + "ms";
      document.body.appendChild(loom);
      ignite = shatter(card);   // build the pieces now, hidden, while the
                                // screen is calm -- cheap crash frame later
      comet = makeComet(card);  // and park the orb offscreen, pre-rendered
    }, loomAt);
    setTimeout(() => {
      if (loom) loom.remove();
      // The flight itself triggers the impact, so the explosion lands in
      // the exact frame the orb arrives -- never a timer-gap freeze.
      flyby(card, holeAt - flyAt, () => {
        hole(card);
        if (ignite) ignite();   // reveal the pieces and blow them apart
        setTimeout(() => debris(card), 120);  // spawn off the impact frame
      }, comet);
    }, flyAt);
    setTimeout(() => playSound("impact", 0.8), impactAt);
    setTimeout(() => { fx.remove(); firing = false; }, doneAt);
  }

  // ------------------------------------------------------------------
  // THE SCANNER. scan() walks every post currently in the page: known
  // verdicts are applied (and slop nuked), unknown posts are collected
  // for scoring. tick() runs it every 1.2 seconds and ships the unknowns
  // to the model in background.js.
  // ------------------------------------------------------------------
  function scan() {
    let nodes = [];
    for (const sel of TEXT_SELS) {
      nodes = [...document.querySelectorAll(sel)];
      if (nodes.length) break;
    }
    const fresh = [];
    for (const n of nodes) {
      // The shatter pieces are clones of real posts -- the scanner must
      // never mistake flying wreckage for a post and nuke it again.
      if (n.closest(".lie-burst")) continue;
      const text = (n.innerText || "").trim();
      if (text.length < 40) continue;
      const key = text.slice(0, 200).toLowerCase();
      const card = cardOf(n);
      if (!card) continue;
      let v = verdicts.get(key);
      if (!v) {
        for (const k of KILL) {
          if (k.re.test(text)) {
            v = { slop: true, kill: true, label: k.label, score: 1 };
            verdicts.set(key, v);
            break;
          }
        }
      }
      if (v) {
        // Visible from DevTools and scripts alike: what was decided.
        card.dataset.lieVerdict = v.slop
          ? v.label + " " + v.score.toFixed(2) : "keep";
        if (v.kill || (MODE === "model" && v.slop)) nuke(card, key, v);
      } else if (!asked.has(key)) {
        asked.add(key);
        fresh.push({ key, text });
      }
    }
    return fresh;
  }

  function tick() {
    // After the extension is reloaded, tabs still run the OLD copy of this
    // script with no extension behind it. Notice, and shut down quietly.
    if (!chrome.runtime || !chrome.runtime.id) {
      clearInterval(timer);
      return;
    }
    // Hands off during a show: scanning reads layout across the whole
    // feed, and that work on the main thread is exactly what causes
    // stutter. The feed can wait four seconds.
    if (firing) return;
    const fresh = scan();
    document.documentElement.dataset.lieScored = String(verdicts.size);
    if (!fresh.length) return;
    try {
      sendScore(fresh);
    } catch (e) {
      clearInterval(timer);   // context died between the check and the call
    }
  }

  function sendScore(fresh) {
    chrome.runtime.sendMessage({ type: "score", items: fresh }, (resp) => {
      if (!resp || !resp.ok) {
        // Server not running; let these posts be re-asked later.
        fresh.forEach((f) => asked.delete(f.key));
        if (!serverDown) {
          serverDown = true;
          console.info(
            "[LinkedInDestroyer] scorer not ready yet (the in-extension " +
            "model loads on first use; retrying)" +
            (resp && resp.error ? " -- " + resp.error : "")
          );
        }
        return;
      }
      serverDown = false;
      for (const [k, v] of Object.entries(resp.verdicts)) verdicts.set(k, v);
      scan(); // apply immediately for anything on screen
    });
  }

  const timer = setInterval(tick, 1200);
  tick();
})();
