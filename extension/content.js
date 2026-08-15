"use strict";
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
//                         card, the pieces built by shatter() explode
//                         out of the tab, debris() rains embers after
//
//   4. The hole stays. The post underneath is never modified.
//
// THE BUTTER RULE, everywhere in this file: JavaScript never moves
// anything frame by frame. Every motion is either a CSS animation or a
// precomputed set of keyframes handed to element.animate() -- both play
// on the browser's compositor thread, which keeps running at full frame
// rate even when LinkedIn's main thread is completely stalled.
(() => {
    if (window.top !== window)
        return; // run in the main page only, not iframes
    // The hole artwork: a hand-drawn SVG (source: src/lie/fx.py) packed into
    // a data URI so no file needs to load. One big torn black void.
    const HOLE_URI = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMDAgMjAwIj4KPHBhdGggZD0iTTE3OCAxMDAgTDE1MCAxMTIgTDE3MyAxNDIgTDEzNiAxMzIgTDE0MCAxNTcgTDExMSAxNDMKTDEwMyAxODIgTDkzIDE2MCBMNzQgMTcxIEw3MyAxMzIgTDQ3IDE0MyBMMjYgMTMwIEw1NSAxMDggTDI4IDk2Ckw1MiA4NiBMMjggNjIgTDYwIDYyIEw1OCAzOCBMODUgNTggTDg4IDE2IEwxMDQgNDIgTDEyMyAyOCBMMTI4IDYxCkwxNTkgNDYgTDE0OSA3NCBMMTcxIDgxIFoiIGZpbGw9IiMwMDAiLz4KPC9zdmc+";
    // ------------------------------------------------------------------
    // WHERE TO FIND POSTS. LinkedIn renames its CSS classes constantly, so
    // each list is ordered newest-markup-first; the scanner uses the first
    // selector that matches anything on the page.
    // ------------------------------------------------------------------
    const POST_TEXT_SELECTORS = [
        "[data-testid='expandable-text-box']",
        "[data-view-name='feed-commentary']",
        "div.update-components-text",
        "span.break-words",
    ];
    const POST_CARD_SELECTORS = [
        "[data-testid='mainFeed'] [role='listitem']",
        "[data-view-name='feed-full-update']",
        "div.feed-shared-update-v2",
        "div[data-urn*='activity']",
        "article",
    ];
    // ------------------------------------------------------------------
    // THE LOOK. Every color, size, and CSS animation lives in this one
    // stylesheet, injected into the page. All class names start with
    // "lie-". Short inner class names used below:
    //   .lie-comet .t = the light trail    .lie-comet .o = the orb itself
    //   .lie-charge .b/.r/.p = the blue, red, and purple wash layers
    // ------------------------------------------------------------------
    const style = document.createElement("style");
    style.textContent = `
    /* The dark veil over the condemned post. It holds until the moment
       of impact, then cuts out together with the purple wash, so the
       hole appears exactly as everything purple vanishes. */
    .lie-fx { position:absolute; inset:0; pointer-events:none; z-index:60; overflow:hidden;
      background:rgba(8,4,16,.82); animation:lieDim 4.4s ease forwards; }
    @keyframes lieDim { 0%{opacity:0} 12%{opacity:1} 95%{opacity:1}
                        100%{opacity:0} }

    /* THE LOOM (2.2s - 3.6s): the orb is still BEHIND the viewer. Nothing
       is on screen but its light rising from the bottom edge, brighter
       and brighter, while the whoosh sound soars. */
    .lie-loom { position:fixed; inset:0; pointer-events:none;
      will-change:opacity; z-index:2147482000; opacity:0; background:
      radial-gradient(120% 95% at 50% 120%, rgba(233,213,255,.9),
        rgba(168,85,247,.55) 42%, rgba(124,58,237,.25) 62%,
        rgba(124,58,237,0) 75%);
      animation:lieLoom 1.2s ease-in forwards; }
    @keyframes lieLoom { 0%{opacity:0} 55%{opacity:.5} 100%{opacity:1} }
    /* ...and the purple is alive while it looms: pale lilac low-left and
       deep violet low-right breathe in and out over the base glow. */
    .lie-loom::after { content:""; position:absolute; inset:0; opacity:0;
      will-change:opacity; background:
      radial-gradient(130% 85% at 16% 114%, rgba(216,180,254,.75),
        rgba(216,180,254,0) 58%),
      radial-gradient(130% 85% at 84% 114%, rgba(107,33,168,.8),
        rgba(107,33,168,0) 58%);
      animation:lieLoomPulse 1.05s ease-in-out infinite alternate; }
    @keyframes lieLoomPulse { from{opacity:.12} to{opacity:.85} }

    /* THE COMET (the orb in flight). It lives on the PAGE, not in the
       post, so it can be screen-filling as it passes your shoulder. Its
       flight keyframes are computed in flyby(). No CSS blur on purpose:
       blurring a screen-sized layer every frame causes visible freezes. */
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
    /* When the sprite image (hollow-orb.png) is present it replaces the
       CSS-gradient ball: the churning energy sphere, slowly rolling. */
    .lie-comet .o.art { background:none; box-shadow:none; border-radius:0;
      animation:lieSpin 1.4s linear infinite; }
    .lie-comet .o.art img { width:100%; height:100%; display:block; }
    @keyframes lieSpin { to { transform:rotate(360deg); } }

    /* THE DETONATION at impact: a white-violet core burst, two expanding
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

    /* THE WRECKAGE: the punched-out material of the post, broken into
       randomized pieces. It rides the TAB (fixed position, above all of
       LinkedIn's UI) so pieces can fly across the entire viewport. Each
       piece keeps a small drop-shadow so it reads as a physical chunk --
       small on purpose: big soft shadows take hundreds of ms to draw. */
    .lie-burst { position:fixed; z-index:2147482001; pointer-events:none; }
    .lie-piece { position:absolute; inset:0; background:#fff; overflow:hidden;
      will-change:transform;
      filter:drop-shadow(0 3px 4px rgba(0,0,0,.45)); }

    /* Small black chips and violet embers that rain out of the hole for
       a few seconds after impact, riding the rumble of the blast audio.
       They are children of the post, so they scroll with it. */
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

    /* THE HOLE that stays behind, popping in with a tiny overshoot. */
    .lie-hole { position:absolute; left:50%; top:50%; pointer-events:none;
      z-index:55; background:url("${HOLE_URI}") center/100% 100% no-repeat;
      animation:lieHole .28s cubic-bezier(.2,.8,.3,1.25) forwards; }
    @keyframes lieHole {
      0%{opacity:0;transform:translate(-50%,-50%) scale(.25) rotate(-18deg)}
      100%{opacity:1;transform:translate(-50%,-50%) scale(1) rotate(0)} }

    /* THE CONJURING (0s - 2.2s), on the whole tab: blue gathers from the
       left edge, red from the right... */
    .lie-charge { position:fixed; inset:0; pointer-events:none;
      z-index:2147482000; }
    .lie-charge > div { position:absolute; inset:0; opacity:0;
      will-change:transform,opacity;   /* rasterize up front, not mid-show */
      animation-duration:var(--lieDur, 2.2s);
      animation-fill-mode:forwards; animation-timing-function:ease; }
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
    const sounds = { conjure: null, impact: null };
    function loadSound(slot, filenames, index) {
        if (index >= filenames.length)
            return;
        fetch(chrome.runtime.getURL(filenames[index]))
            .then((response) => (response.ok ? response.blob() : Promise.reject()))
            .then((blob) => { sounds[slot] = URL.createObjectURL(blob); })
            .catch(() => loadSound(slot, filenames, index + 1));
    }
    loadSound("conjure", ["hollow-sound.mp3", "hollow-sound.ogg"], 0);
    loadSound("impact", ["hollow-impact.mp3", "hollow-impact.ogg"], 0);
    function playSound(slot, volume) {
        const src = sounds[slot];
        if (!src)
            return;
        const audio = new Audio(src);
        audio.volume = volume;
        audio.play().catch(() => { });
    }
    // The orb's face: a churning Hollow Purple energy-ball image.
    let orbArt = null;
    fetch(chrome.runtime.getURL("hollow-orb.png"))
        .then((response) => (response.ok ? response.blob() : Promise.reject()))
        .then((blob) => {
        orbArt = URL.createObjectURL(blob);
        // Decode the image NOW so the first strike never stalls on it.
        const warmup = new Image();
        warmup.src = orbArt;
        if (warmup.decode)
            warmup.decode().catch(() => { });
    })
        .catch(() => { });
    // Same for the hole artwork: decode once at startup, not at impact.
    const holeWarmup = new Image();
    holeWarmup.src = HOLE_URI;
    // ------------------------------------------------------------------
    // THE SHOW. Each function below is one visual beat; nuke() at the
    // bottom of this section schedules them all on one timeline.
    // ------------------------------------------------------------------
    // Builds the comet (orb + light trail) ahead of time, parked at its
    // start position at full size but invisible -- so its big textures are
    // already drawn by the time the strike begins, instead of causing a
    // freeze in that exact frame.
    function makeComet(card) {
        const comet = document.createElement("div");
        comet.className = "lie-comet";
        comet.innerHTML = '<div class="t"></div><div class="o"></div>';
        if (orbArt) {
            const orb = comet.lastElementChild;
            orb.className = "o art";
            const image = document.createElement("img");
            image.src = orbArt;
            orb.appendChild(image);
        }
        // The orb enters from a bottom corner of the SCREEN -- from beside and
        // below the viewer -- choosing whichever side has more empty room.
        const cardBox = card.getBoundingClientRect();
        const cardIsOnLeft = cardBox.left + cardBox.width / 2 < innerWidth / 2;
        comet.startX = innerWidth * (cardIsOnLeft ? 1.25 : -0.25);
        comet.startY = innerHeight * 1.3;
        // At its closest, the orb is 2.3x the screen's larger dimension --
        // "it just passed my shoulder" size. (120 = the orb's base pixel size.)
        comet.maxScale = (2.3 * Math.max(innerWidth, innerHeight)) / 120;
        comet.style.opacity = "0.01";
        comet.style.transform =
            `translate(${comet.startX}px,${comet.startY}px) scale(${comet.maxScale})`;
        document.body.appendChild(comet);
        return comet;
    }
    // THE STRIKE: the orb rips past the viewer and slams into the post.
    // Both its position and its size follow a camera-style 1/depth curve,
    // which is what makes it read as "flying away from my head" rather
    // than just shrinking. The whole flight is precomputed into keyframes
    // (see the butter rule at the top of the file).
    function flyby(card, durationMs, onImpact, prebuiltComet) {
        const comet = prebuiltComet || makeComet(card);
        const trail = comet.firstElementChild;
        const cardBox = card.getBoundingClientRect();
        const targetX = cardBox.left + cardBox.width / 2;
        const targetY = cardBox.top + cardBox.height / 2;
        const DEPTH_GAIN = 9; // how far away the orb ends up (1 -> 1/10 size)
        const depthAtEnd = 1 / (1 + DEPTH_GAIN);
        const orbFrames = [];
        const trailFrames = [];
        const FRAME_COUNT = 40;
        for (let i = 0; i <= FRAME_COUNT; i++) {
            const timeFraction = i / FRAME_COUNT;
            // Two shaping tricks on time:
            //  * ^1.5 holds the huge close-up for a beat, then whooshes;
            //  * *0.755 cuts the tail where the 1/depth curve would leave the
            //    orb parked at the post doing nothing -- it now moves every
            //    frame right up to the detonation.
            const shapedTime = Math.pow(timeFraction * 0.755, 1.5);
            const depth = 1 / (1 + DEPTH_GAIN * shapedTime);
            // "closeness" runs 1 (at your ear) -> 0 (arrived at the post) and
            // drives position, size, and how strong the light trail is.
            const closeness = (depth - depthAtEnd) / (1 - depthAtEnd);
            const x = targetX + (comet.startX - targetX) * closeness;
            const y = targetY + (comet.startY - targetY) * closeness;
            const scale = Math.max(0.5, comet.maxScale * closeness);
            const headingAngle = Math.atan2(targetY - y, targetX - x) || 0;
            orbFrames.push({
                transform: `translate(${x}px,${y}px) rotate(${headingAngle}rad) scale(${scale})`,
                opacity: timeFraction < 0.04 ? timeFraction / 0.04 : 1,
            });
            trailFrames.push({ opacity: 0.25 + 0.75 * closeness });
        }
        const flight = comet.animate(orbFrames, { duration: durationMs, easing: "linear", fill: "forwards" });
        trail.animate(trailFrames, { duration: durationMs, easing: "linear", fill: "forwards" });
        flight.onfinish = () => {
            // Impact happens the moment the flight ends -- orb gone, explosion
            // on, hole punched -- one continuous motion with no timer gap.
            comet.remove();
            detonate(targetX, targetY);
            if (onImpact)
                onImpact();
        };
    }
    // The explosion at the moment the orb lands: core flash, two shockwave
    // rings, a fan of rays at random angles, and the page shudders.
    function detonate(screenX, screenY) {
        const blast = document.createElement("div");
        blast.className = "lie-det";
        blast.style.left = screenX + "px";
        blast.style.top = screenY + "px";
        let html = '<div class="core"></div><div class="ring"></div>' +
            '<div class="ring late"></div>';
        for (let i = 0; i < 12; i++) {
            html += `<div class="ray" style="--a:${Math.round(Math.random() * 360)}deg;` +
                `animation-delay:${Math.round(Math.random() * 90)}ms"></div>`;
        }
        blast.innerHTML = html;
        document.body.appendChild(blast);
        document.body.classList.add("lie-shake");
        setTimeout(() => {
            blast.remove();
            document.body.classList.remove("lie-shake");
        }, 800);
    }
    // THE CONJURING: the blue/red/purple wash over the whole tab, plus the
    // conjuring audio. Runs for the given duration, ending on impact.
    function conjure(durationMs) {
        if (document.querySelector(".lie-charge"))
            return; // one at a time
        const wash = document.createElement("div");
        wash.className = "lie-charge";
        wash.style.setProperty("--lieDur", durationMs + "ms");
        wash.innerHTML =
            '<div class="b"></div><div class="r"></div><div class="p"></div>';
        document.body.appendChild(wash);
        setTimeout(() => wash.remove(), durationMs + 200);
        playSound("conjure", 0.7);
    }
    // Punches the hole through the post. Oversized (1.75x the card) so its
    // black core blots out the whole post, cracks spilling past the edges.
    function hole(card) {
        if (card.querySelector(":scope > .lie-hole"))
            return;
        card.style.position = "relative";
        const holePunch = document.createElement("div");
        holePunch.className = "lie-hole";
        holePunch.style.width = card.offsetWidth * 1.75 + "px";
        holePunch.style.height = card.offsetHeight * 1.75 + "px";
        card.appendChild(holePunch);
    }
    // THE SHATTER. Builds the punched-out material of the post as a set of
    // randomized pieces -- invisible for now -- and returns an ignite()
    // function that reveals them and blows them apart at impact.
    //
    // Why build early: cloning a card into a dozen pieces is the most
    // expensive moment of the whole show. It happens during the calm loom
    // (one piece per frame), and the pieces sit painted-but-invisible so
    // the crash frame only flips one opacity value.
    function shatter(card) {
        const cardWidth = card.offsetWidth;
        const cardHeight = card.offsetHeight;
        const wreckage = document.createElement("div");
        wreckage.className = "lie-burst";
        // opacity 0.001 instead of visibility:hidden -- an element that is
        // technically visible gets DRAWN by the browser, which is exactly the
        // pre-warming we want. Position it over the card now; re-pinned at
        // impact in case the feed scrolled meanwhile.
        wreckage.style.opacity = "0.001";
        const cardBoxNow = card.getBoundingClientRect();
        wreckage.style.left = cardBoxNow.left + "px";
        wreckage.style.top = cardBoxNow.top + "px";
        wreckage.style.width = cardBoxNow.width + "px";
        wreckage.style.height = cardBoxNow.height + "px";
        // A clean copy of the post to cut pieces from: our own overlays and
        // any <video>/<iframe> (they would render as dead boxes) removed.
        const cleanCopy = card.cloneNode(true);
        cleanCopy.querySelectorAll(".lie-fx,.lie-hole,.lie-burst,.lie-shard,.lie-spark,video,iframe").forEach((element) => element.remove());
        cleanCopy.removeAttribute("data-lie-verdict");
        // THE FRACTURE. 6-8 spokes fan out from a jittered impact point;
        // every vertex sits at its own random radius, and most sectors crack
        // again partway along -- no two shatters are alike. All radii stop
        // near the hole's rim: the pieces are the punched-out material only,
        // the rest of the card stays where it is.
        // (Coordinates are in % of the card, for CSS clip-path polygons.)
        const impactX = 50 + Math.random() * 24 - 12;
        const impactY = 50 + Math.random() * 24 - 12;
        const spokeCount = 6 + Math.floor(Math.random() * 3);
        const spokes = [];
        for (let i = 0; i < spokeCount; i++) {
            spokes.push({
                angle: ((i + Math.random() * 0.6 - 0.3) / spokeCount) * 2 * Math.PI,
                innerRadius: 14 + Math.random() * 18,
                outerRadius: 40 + Math.random() * 26,
            });
        }
        spokes.push(spokes[0]); // close the fan
        const pointAt = (angle, radius) => impactX + Math.cos(angle) * radius + "% " +
            (impactY + Math.sin(angle) * radius) + "%";
        const chunks = [];
        const buildChunk = (polygon, midAngle, isInnerChunk) => {
            const chunk = document.createElement("div");
            chunk.className = "lie-piece";
            chunk.style.clipPath = polygon;
            const face = cleanCopy.cloneNode(true);
            face.style.cssText =
                `width:${cardWidth}px;height:${cardHeight}px;margin:0;` +
                    `pointer-events:none;`;
            chunk.appendChild(face);
            wreckage.appendChild(chunk);
            // Three clean fates, no diagonal arcs: a chunk either DROPS straight
            // down under full gravity, or is blasted straight OUT to the left or
            // right -- so fast that gravity barely bends it before it exits.
            // Which side it takes comes from where it sits around the blast.
            let speedX;
            let speedY;
            let gravityFactor;
            if (isInnerChunk || Math.random() < 0.3) { // straight down
                speedX = Math.random() * 80 - 40;
                speedY = 120 + Math.random() * 280;
                gravityFactor = 1;
            }
            else if (Math.cos(midAngle) < 0) { // out to the left
                speedX = -(900 + Math.random() * 800);
                speedY = Math.random() * 120 - 60;
                gravityFactor = 0.22;
            }
            else { // out to the right
                speedX = 900 + Math.random() * 800;
                speedY = Math.random() * 120 - 60;
                gravityFactor = 0.22;
            }
            chunks.push({
                el: chunk, speedX, speedY, gravityFactor,
                spin: (Math.random() < 0.5 ? -1 : 1) * (100 + Math.random() * 380),
            });
        };
        // Plan every piece's outline first...
        const plans = [];
        for (let i = 0; i < spokeCount; i++) {
            const spokeA = spokes[i];
            const spokeB = spokes[i + 1];
            const midAngle = (spokeA.angle + (i + 1 === spokeCount
                ? spokeA.angle + (2 * Math.PI) / spokeCount : spokeB.angle)) / 2;
            const innerMidRadius = (spokeA.innerRadius + spokeB.innerRadius) / 2 *
                (0.85 + Math.random() * 0.6);
            const outerMidRadius = (spokeA.outerRadius + spokeB.outerRadius) / 2 *
                (0.95 + Math.random() * 0.35);
            if (Math.random() < 0.75) {
                // This sector cracks in two: a small inner chunk and an outer one.
                plans.push([`polygon(${impactX}% ${impactY}%, ` +
                        `${pointAt(spokeA.angle, spokeA.innerRadius)}, ` +
                        `${pointAt(midAngle, innerMidRadius)}, ` +
                        `${pointAt(spokeB.angle, spokeB.innerRadius)})`, midAngle, true]);
                plans.push([`polygon(${pointAt(spokeA.angle, spokeA.innerRadius)}, ` +
                        `${pointAt(midAngle, innerMidRadius)}, ` +
                        `${pointAt(spokeB.angle, spokeB.innerRadius)}, ` +
                        `${pointAt(spokeB.angle, spokeB.outerRadius)}, ` +
                        `${pointAt(midAngle, outerMidRadius)}, ` +
                        `${pointAt(spokeA.angle, spokeA.outerRadius)})`, midAngle, false]);
            }
            else {
                // This sector stays whole.
                plans.push([`polygon(${impactX}% ${impactY}%, ` +
                        `${pointAt(spokeA.angle, spokeA.outerRadius)}, ` +
                        `${pointAt(midAngle, outerMidRadius)}, ` +
                        `${pointAt(spokeB.angle, spokeB.outerRadius)})`, midAngle, false]);
            }
        }
        document.body.appendChild(wreckage);
        // ...then build ONE piece per frame. Cloning them all at once would
        // visibly stall the conjure; spread out, no frame pays for more than
        // one clone, and the whole set is ready long before impact.
        (function buildNext(i) {
            if (i >= plans.length)
                return;
            buildChunk(plans[i][0], plans[i][1], plans[i][2]);
            requestAnimationFrame(() => buildNext(i + 1));
        })(0);
        return function ignite() {
            // Pin the wreckage exactly over the card as it sits RIGHT NOW.
            const cardBox = card.getBoundingClientRect();
            wreckage.style.left = cardBox.left + "px";
            wreckage.style.top = cardBox.top + "px";
            wreckage.style.width = cardBox.width + "px";
            wreckage.style.height = cardBox.height + "px";
            wreckage.style.opacity = "1";
            // Butter rule again: integrate each chunk's whole flight (impulse +
            // gravity + spin) into keyframes NOW and let the compositor play
            // them. A chunk's animation simply ends where it exits the tab.
            const GRAVITY = 2600; // px per second, per second
            const TICK = 1 / 30; // seconds per simulated step
            for (const chunk of chunks) {
                const flightFrames = [];
                let x = 0;
                let y = 0;
                let spinDeg = 0;
                let fallSpeed = chunk.speedY;
                for (let step = 0; step < 96; step++) { // up to ~3.2s of flight
                    flightFrames.push({ transform: `translate(${x}px,${y}px) rotate(${spinDeg}deg)` });
                    fallSpeed += GRAVITY * chunk.gravityFactor * TICK;
                    x += chunk.speedX * TICK;
                    y += fallSpeed * TICK;
                    spinDeg += chunk.spin * TICK;
                    const belowTab = cardBox.top + y > innerHeight + 260;
                    const pastSides = Math.abs(x) > innerWidth + 300;
                    if (belowTab || pastSides)
                        break;
                }
                flightFrames.push({ transform: `translate(${x}px,${y}px) rotate(${spinDeg}deg)` });
                const flight = chunk.el.animate(flightFrames, { duration: (flightFrames.length - 1) * TICK * 1000,
                    easing: "linear", fill: "forwards" });
                flight.onfinish = () => chunk.el.remove();
            }
            setTimeout(() => wreckage.remove(), 3400);
        };
    }
    // Small black chips and violet embers spilling out of the fresh hole,
    // stretched over ~3 seconds to ride the blast audio's rumble tail.
    function debris(card) {
        const sprinkle = (className, count, decorate) => {
            for (let i = 0; i < count; i++) {
                const bit = document.createElement("div");
                bit.className = className;
                bit.style.left = 50 + (Math.random() * 26 - 13) + "%";
                bit.style.top = 50 + (Math.random() * 18 - 9) + "%";
                decorate(bit);
                card.appendChild(bit);
                setTimeout(() => bit.remove(), 3600);
            }
        };
        sprinkle("lie-shard", 12, (bit) => {
            const size = 7 + Math.random() * 15;
            bit.style.width = size + "px";
            bit.style.height = size * (0.6 + Math.random() * 0.8) + "px";
            bit.style.setProperty("--dx", (Math.random() * 260 - 130) + "px");
            bit.style.setProperty("--rot", (Math.random() * 760 - 380) + "deg");
            bit.style.animationDuration = 1.4 + Math.random() * 1.3 + "s";
            bit.style.animationDelay = Math.random() * 0.9 + "s";
        });
        sprinkle("lie-spark", 10, (bit) => {
            const angle = Math.random() * 2 * Math.PI;
            const distance = 90 + Math.random() * 190;
            bit.style.setProperty("--dx", Math.cos(angle) * distance + "px");
            bit.style.setProperty("--dy", (Math.sin(angle) * distance - 40) + "px");
            bit.style.animationDuration = 0.6 + Math.random() * 1.1 + "s";
            bit.style.animationDelay = Math.random() * 0.7 + "s";
        });
    }
    // ------------------------------------------------------------------
    // DECIDING WHAT DIES.
    // ------------------------------------------------------------------
    // WHO PULLS THE TRIGGER -- flip this one word to switch versions:
    //   "killwords"  only the KILL list below destroys (AI, YC, Claude...)
    //   "model"      the trained model's slop verdicts destroy too
    // Either way the model scores every post and stamps its opinion on the
    // card as data-lie-verdict (right-click a post > Inspect to see it).
    const MODE = "killwords";
    // THE KILL LIST: any post mentioning one of these is destroyed on
    // sight, in both modes. Add or remove lines to taste.
    const KILL = [
        { pattern: /\bA\.?I\.?\b/, label: "says AI" },
        { pattern: /y\s*combinator|\bYC\b/i, label: "Y Combinator" },
        { pattern: /claude/i, label: "Claude" },
        { pattern: /GPT/i, label: "GPT" },
        { pattern: /OpenAI/i, label: "OpenAI" },
        { pattern: /anthropic/i, label: "Anthropic" },
        { pattern: /\bLLMs?\b/, label: "LLM" },
        { pattern: /agentic/i, label: "agentic" },
        { pattern: /copilot/i, label: "Copilot" },
        { pattern: /gemini/i, label: "Gemini" },
    ];
    // A post is identified by its first 200 characters (its "key"). LinkedIn
    // constantly destroys and re-creates card elements as you scroll; the
    // key is how the same post keeps one verdict and one show forever.
    const verdicts = new Map(); // key -> the decision
    const asked = new Set(); // keys already sent to the model
    const animated = new Set(); // keys that already had their show
    let firing = false; // one spectacle at a time; the next slop post waits
    let scorerWasDown = false;
    // Walks up from a text node to the post card that contains it.
    const cardOf = (textNode) => {
        const listItem = textNode.closest("[role='listitem']");
        if (listItem)
            return listItem;
        for (const selector of POST_CARD_SELECTORS) {
            const match = textNode.closest(selector);
            if (match)
                return match;
        }
        return null;
    };
    const isOnScreen = (element) => {
        const box = element.getBoundingClientRect();
        return box.bottom > 0 && box.top < innerHeight && box.height > 0;
    };
    // ------------------------------------------------------------------
    // THE FULL SEQUENCE. nuke() is the conductor: it checks that this post
    // should (still) get the show, then schedules every beat on one
    // timeline matched to the audio.
    // ------------------------------------------------------------------
    function nuke(card, key) {
        if (card.querySelector(":scope > .lie-hole"))
            return; // already done
        if (card.querySelector(":scope > .lie-fx"))
            return; // mid-animation
        if (animated.has(key)) {
            // This post already had its show; LinkedIn just re-created its card
            // element. Put the hole back without re-animating.
            hole(card);
            return;
        }
        if (!isOnScreen(card))
            return; // fire only when actually visible
        if (firing)
            return; // another nuke is mid-flight; next tick
        firing = true;
        animated.add(key);
        card.style.position = "relative";
        const dimLayer = document.createElement("div");
        dimLayer.className = "lie-fx";
        card.appendChild(dimLayer);
        // The timeline, matched to the audio: the incantation ends ~2.2s in,
        // the blast clip's crash peak sits 0.5s into that file, so starting
        // it at 3.7s lands the BANG exactly on the 4.2s impact.
        const loomAt = 2200; // orb behind you, light rising
        const flyAt = 3600; // the strike: the last 600ms before impact
        const impactSoundAt = 3700;
        const impactAt = 4200;
        const doneAt = 4500;
        conjure(impactAt); // blue+red merging to purple, ends on impact
        let loomLight = null;
        let igniteWreckage = null;
        let comet = null;
        setTimeout(() => {
            loomLight = document.createElement("div");
            loomLight.className = "lie-loom";
            loomLight.style.animationDuration = flyAt - loomAt + "ms";
            document.body.appendChild(loomLight);
            igniteWreckage = shatter(card); // build the pieces now, hidden,
            // while the screen is calm
            comet = makeComet(card); // park the orb offscreen, pre-drawn
        }, loomAt);
        setTimeout(() => {
            if (loomLight)
                loomLight.remove();
            // The flight itself triggers the impact, so the explosion lands in
            // the exact frame the orb arrives -- never a timer-gap freeze.
            flyby(card, impactAt - flyAt, () => {
                hole(card);
                if (igniteWreckage)
                    igniteWreckage();
                setTimeout(() => debris(card), 120); // spawn off the impact frame
            }, comet);
        }, flyAt);
        setTimeout(() => playSound("impact", 0.8), impactSoundAt);
        setTimeout(() => { dimLayer.remove(); firing = false; }, doneAt);
    }
    // ------------------------------------------------------------------
    // THE SCANNER. scan() walks every post currently in the page: known
    // verdicts are applied (and condemned posts nuked), unknown posts are
    // collected. tick() runs it every 1.2 seconds and ships the unknowns
    // to the model in background.ts.
    // ------------------------------------------------------------------
    function scan() {
        let textNodes = [];
        for (const selector of POST_TEXT_SELECTORS) {
            textNodes = [...document.querySelectorAll(selector)];
            if (textNodes.length)
                break;
        }
        const unscored = [];
        for (const textNode of textNodes) {
            // The shatter pieces are clones of real posts -- never mistake
            // flying wreckage for a post and nuke it again.
            if (textNode.closest(".lie-burst"))
                continue;
            const text = (textNode.innerText || "").trim();
            if (text.length < 40)
                continue; // too short to judge
            const key = text.slice(0, 200).toLowerCase();
            const card = cardOf(textNode);
            if (!card)
                continue;
            let verdict = verdicts.get(key);
            if (!verdict) {
                for (const rule of KILL) {
                    if (rule.pattern.test(text)) {
                        verdict = { slop: true, kill: true, label: rule.label, score: 1 };
                        verdicts.set(key, verdict);
                        break;
                    }
                }
            }
            if (verdict) {
                // Stamp the decision on the card, visible in DevTools.
                card.dataset.lieVerdict = verdict.slop
                    ? verdict.label + " " + verdict.score.toFixed(2) : "keep";
                const condemned = verdict.kill || (MODE === "model" && verdict.slop);
                if (condemned)
                    nuke(card, key);
            }
            else if (!asked.has(key)) {
                asked.add(key);
                unscored.push({ key, text });
            }
        }
        return unscored;
    }
    function tick() {
        // After the extension is reloaded, open tabs still run the OLD copy
        // of this script with no extension behind it. Notice, and stop.
        if (!chrome.runtime || !chrome.runtime.id) {
            clearInterval(timer);
            return;
        }
        // Hands off while a show is playing: scanning reads layout across the
        // whole feed, and that main-thread work is exactly what causes
        // stutter. The feed can wait four seconds.
        if (firing)
            return;
        const unscored = scan();
        document.documentElement.dataset.lieScored = String(verdicts.size);
        if (!unscored.length)
            return;
        try {
            sendToModel(unscored);
        }
        catch (e) {
            clearInterval(timer); // context died between the check and the call
        }
    }
    function sendToModel(unscored) {
        chrome.runtime.sendMessage({ type: "score", items: unscored }, (reply) => {
            if (!reply || !reply.ok) {
                // Model still loading; let these posts be re-asked later.
                unscored.forEach((item) => asked.delete(item.key));
                if (!scorerWasDown) {
                    scorerWasDown = true;
                    console.info("[LinkedInDestroyer] scorer not ready yet (the in-extension " +
                        "model loads on first use; retrying)" +
                        (reply && reply.error ? " -- " + reply.error : ""));
                }
                return;
            }
            scorerWasDown = false;
            for (const [key, verdict] of Object.entries(reply.verdicts)) {
                verdicts.set(key, verdict);
            }
            scan(); // apply immediately for anything on screen
        });
    }
    const timer = setInterval(tick, 1200);
    tick();
})();
