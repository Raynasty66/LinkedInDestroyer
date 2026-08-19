// The storyboard, and a clock the recorder can drive by hand.
//
// Everything on the sheet is a real image: the feed is a screenshot of an actual
// LinkedIn feed with slopify's parody posts on it, the icon and the orb are the
// extension's own art, and the burst is its own footage stepped a frame at a time.
//
// WHY THE CLOCK IS SET UP LIKE THIS. Screen recording a page tops out at 25fps, and
// resampling that to 30 means inventing five frames a second by repetition -- an uneven
// 5:6 cadence that reads as judder on exactly the sort of long, even slide this scene is
// made of. So the scene does not animate in real time when it is being recorded. Every
// animation is registered and paused, and seekTo() puts the whole page at an exact
// moment. The recorder steps it one frame at a time and photographs each one, so the
// output is a true 60fps with nothing dropped, repeated or jittered.

const RENDER = new URLSearchParams(location.search).has("render");

const BLACK_MS = 800;
const PREROLL = 1200;
const END_MS = 20000;

const T0 = performance.now();
let clock = 0;                 // the moment currently being drawn
const queue = [];              // storyboard beats, {t, fn, done}
const tracked = [];            // every animation, with the moment it was created

// Wrap animate() before anything uses it: in render mode each animation is parked so it
// can be positioned by hand instead of running on its own.
const nativeAnimate = Element.prototype.animate;
Element.prototype.animate = function (frames, opts) {
  const anim = nativeAnimate.call(this, frames, opts);
  if (RENDER) {
    anim.pause();
    tracked.push({ anim, start: clock });
  }
  return anim;
};

function at(t, fn) {
  const when = PREROLL + t;
  if (RENDER) {
    queue.push({ t: when, fn, done: false });
    return;
  }
  setTimeout(fn, Math.max(0, when - (performance.now() - T0)));
}

// Sound cues. record.py plays demo/assets/sfx/<name>.mp3 at each one -- a swish every
// time something slides, a pop every time a kill word is ringed.
const CUES = [];
function cue(t, sfx) {
  CUES.push({ at: PREROLL + t, sfx });
  return t;
}

// Times the recorder needs, in the same clock seekTo takes. All fixed, because the
// clock is driven rather than measured.
window.sceneCues = {
  black: BLACK_MS,
  conjure: PREROLL + 10200,
  impact: PREROLL + 14400,
  end: END_MS,
  sfx: CUES,
};

// Puts the whole page at a given moment.
window.seekTo = (ms) => {
  queue.sort((a, b) => a.t - b.t);
  for (const q of queue) {
    if (q.done || q.t > ms) continue;
    q.done = true;
    clock = q.t;              // so animations made here are stamped with their own beat
    q.fn();
  }
  clock = ms;
  for (const { anim, start } of tracked) {
    const timing = anim.effect.getComputedTiming();
    const span = (timing.delay || 0) + (timing.activeDuration || 0);
    anim.currentTime = Math.max(0, Math.min(ms - start, span));
  }
  return ms;
};

const $ = (id) => document.getElementById(id);
const desk = $("desk");
const paper = $("paper");
const world = $("world");

// The scene is authored at 1600x900 and scaled up to whatever size the render runs at.
const STAGE_W = 1600, STAGE_H = 900;
const scale = () => innerWidth / STAGE_W;
paper.style.transform = `scale(${scale()})`;

// A box in stage coordinates. getBoundingClientRect reports what is on the screen, which
// at 4K is 2.4x these numbers; feeding that straight back into a style on an element that
// is itself inside the scaled stage would apply the scale a second time.
function rectOf(el) {
  const b = el.getBoundingClientRect();
  const s = scale();
  return { left: b.left / s, top: b.top / s, width: b.width / s, height: b.height / s };
}
const chip = $("chip");
const before = $("feedBefore");
const after = $("feedAfter");
const target = $("target");
const orb = $("orb");
const flash = $("flash");

const blackout = $("blackout");
at(BLACK_MS - PREROLL, () => blackout.remove());

// ------------------------------------------------------------------ HELPERS

// Slides a sticker in from off the sheet. The start position goes on before it is made
// visible, or a big sticker paints one frame at its resting place first.
function slideIn(el, from, rot, ms) {
  el.style.transform =
    `translate(${from[0]}px,${from[1]}px) rotate(${rot - 14}deg) scale(.84)`;
  el.classList.add("on");
  el.animate(
    [
      { transform: `translate(${from[0]}px,${from[1]}px) rotate(${rot - 14}deg) scale(.84)` },
      { transform: `translate(0,0) rotate(${rot + 2}deg) scale(1.03)`, offset: 0.72 },
      { transform: `translate(0,0) rotate(${rot}deg) scale(1)` },
    ],
    { duration: ms, easing: "cubic-bezier(.2,.85,.3,1.05)", fill: "forwards" }
  );
}

// ------------------------------------------------- WHERE THE POST AND THE AI ARE

// Measured in the page when the screenshot was taken, not eyeballed off the picture.
let box = null;
const ready = fetch("assets/posts/manifest.json").then((r) => r.json()).then((m) => {
  box = m;
  const fw = before.clientWidth, fh = before.clientHeight;
  target.style.left = before.offsetLeft + 13 + m.card.x * fw + "px";
  target.style.top = before.offsetTop + 13 + m.card.y * fh + "px";
  target.style.width = m.card.w * fw + "px";
  target.style.height = m.card.h * fh + "px";
});
window.sceneReady = ready;

// A marker ring around one of the AI hits, drawn inside the post so it turns and is
// thrown with it. The stroke draws itself on as an animation, so it seeks with the rest.
function ringAI(i) {
  if (!box || !box.ai[i]) return;
  const a = box.ai[i], c = box.card;
  const tw = target.clientWidth, th = target.clientHeight;
  const wordW = (a.w / c.w) * tw;
  const wordH = (a.h / c.h) * th;
  const fx = (a.x - c.x) / c.w + (a.w / c.w) / 2;
  const fy = (a.y - c.y) / c.h + (a.h / c.h) / 2 + (wordH * 0.22) / th;
  const w = wordW + 26, h = wordH + 15;
  const rx = w / 2, ry = h / 2, pad = 16;

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ink");
  svg.style.cssText =
    `position:absolute;left:calc(${fx * 100}% - ${rx + pad}px);` +
    `top:calc(${fy * 100}% - ${ry + pad}px);width:${w + pad * 2}px;height:${h + pad * 2}px`;
  const x = rx + pad, y = ry + pad;
  svg.innerHTML =
    `<path d="M${x + rx * .78},${y - ry * .6}` +
    ` C${x + rx * 1.14},${y + ry * .4} ${x + rx * .34},${y + ry * 1.18} ${x - rx * .26},${y + ry * 1.04}` +
    ` C${x - rx * 1.06},${y + ry * .86} ${x - rx * 1.18},${y - ry * .44} ${x - rx * .58},${y - ry * 1.06}` +
    ` C${x - rx * .08},${y - ry * 1.3} ${x + rx * .78},${y - ry * 1.16} ${x + rx * 1.0},${y - ry * .34}"/>`;
  target.appendChild(svg);

  const path = svg.firstChild;
  const len = path.getTotalLength();
  path.style.strokeDasharray = len;
  path.animate(
    [{ strokeDashoffset: len }, { strokeDashoffset: 0 }],
    { duration: 340, easing: "cubic-bezier(.5,0,.4,1)", fill: "forwards" }
  );
}

// ================================================================== ACT ONE
// "make a Chrome extension" -- the icon drops in. No label: the picture is the point.

at(cue(2900, "swish1"), () => {
  chip.classList.add("on");
  chip.animate(
    [
      { transform: "translate(0,-820px) rotate(-26deg) scale(1.35)" },
      { transform: "translate(0,34px) rotate(9deg) scale(1.06)", offset: 0.66 },
      { transform: "translate(0,0) rotate(-4deg) scale(1)" },
    ],
    { duration: 820, easing: "cubic-bezier(.2,.85,.3,1.12)", fill: "forwards" }
  );
});

// ================================================================== ACT TWO
// "...where we can see what's inside the browser" -- so this is where LinkedIn shows up.

at(cue(4900, "swish2"), () => {
  // Only the feed with the post on it slides in. The copy without it stays off until the
  // moment it is needed -- switched on here it shows first and the real one lands on top,
  // which looks like two LinkedIns arriving.
  slideIn(before, [980, 120], 1.4, 720);
  target.classList.add("on");
  target.style.opacity = "0";
  target.animate([{ opacity: 0 }, { opacity: 1 }],
    { duration: 1, delay: 720, fill: "forwards" });
});

// "...any AI." Every AI on the post gets ringed: the marker touching down, then the
// stroke being scribbled round the word.
[9300, 9650].forEach((t, i) => {
  cue(t, "pop");
  at(cue(t, "write"), () => ringAI(i));
});

// ================================================================ ACT THREE
// "...and if there is, we go smite it with the might of Gojo."

// Gojo's hand in the icon art, as a fraction of it.
const HAND = [0.28, 0.58];

// 10200: it found one. The orb winds up in his fingers -- staying put, just turning
// faster and faster. Even keyframe spacing with rotations that grow each step, played
// linear, so the spin accelerates without the orb going anywhere.
at(10200, () => {
  const c = rectOf(chip);
  orb.style.left = c.left + 16 + (c.width - 32) * HAND[0] - 150 + "px";
  orb.style.top = c.top + 16 + (c.height - 32) * HAND[1] - 150 + "px";
  orb.animate(
    [
      { opacity: 0, transform: "scale(.06) rotate(0deg)" },
      { opacity: 1, transform: "scale(.26) rotate(70deg)", offset: 0.2 },
      { opacity: 1, transform: "scale(.36) rotate(250deg)", offset: 0.4 },
      { opacity: 1, transform: "scale(.44) rotate(620deg)", offset: 0.6 },
      { opacity: 1, transform: "scale(.5) rotate(1240deg)", offset: 0.8 },
      { opacity: 1, transform: "scale(.56) rotate(2200deg)" },
    ],
    { duration: 3400, easing: "linear", fill: "forwards" }
  );
});

// 13800: thrown, straight out of his hand into the post.
at(cue(13800, "swish4"), () => {
  const tb = rectOf(target);
  const ob = rectOf(orb);
  const dx = tb.left + tb.width / 2 - (ob.left + ob.width / 2);
  const dy = tb.top + tb.height / 2 - (ob.top + ob.height / 2);
  // translate has to come first. Written scale-then-translate the scale multiplies the
  // distance, so at .62 the orb covers under two thirds of the gap and blows up short of
  // the post instead of landing on it.
  orb.animate(
    [
      { transform: "translate(0,0) scale(.56) rotate(2200deg)" },
      { transform: `translate(${-dx * .09}px,${-dy * .09}px) scale(.7) rotate(2420deg)`, offset: .26 },
      { transform: `translate(${dx}px,${dy}px) scale(.62) rotate(3100deg)` },
    ],
    { duration: 600, easing: "cubic-bezier(.55,0,.8,.75)", fill: "forwards" }
  );
});

// 14400: it lands. White blows out, the sheet is knocked, the post is flung off, and the
// feed underneath closes up behind it. No hole -- it just goes.
//
// The crash sound is not cued here. record.py lines the recording's own bang up with this
// instant, and the whoosh of the post leaving is held back a touch so it follows the bang
// rather than smearing across it.
cue(14480, "swish5");
at(14400, () => {
  // The feed minus the post has been sitting underneath all along; it only has to exist
  // from the frame the one on top starts to go.
  after.classList.add("on");
  after.style.transform = "rotate(1.4deg)";

  const b = rectOf(target);
  flash.style.setProperty("--fx", ((b.left + b.width / 2) / STAGE_W) * 100 + "%");
  flash.style.setProperty("--fy", ((b.top + b.height / 2) / STAGE_H) * 100 + "%");
  flash.animate(
    [{ opacity: 0 }, { opacity: 1, offset: 0.12 }, { opacity: 0 }],
    { duration: 500, easing: "cubic-bezier(.1,.75,.3,1)", fill: "forwards" }
  );

  world.animate(
    [
      { transform: "translate(0,0) rotate(0)" },
      { transform: "translate(-18px,10px) rotate(-.6deg)", offset: .18 },
      { transform: "translate(15px,-9px) rotate(.5deg)", offset: .38 },
      { transform: "translate(-10px,-6px) rotate(-.3deg)", offset: .6 },
      { transform: "translate(7px,4px) rotate(.18deg)", offset: .82 },
      { transform: "translate(0,0) rotate(0)" },
    ],
    { duration: 420, easing: "cubic-bezier(.36,.07,.19,.97)", fill: "forwards" }
  );

  orb.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 160, fill: "forwards" });

  before.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 200, fill: "forwards" });

  target.classList.add("loose");
  target.style.zIndex = "70";
  target.animate(
    [
      { transform: "translate(0,0) rotate(0) scale(1)", opacity: 1 },
      { transform: "translate(-160px,-120px) rotate(-24deg) scale(1.08)", opacity: 1, offset: 0.16 },
      { transform: "translate(-1120px,430px) rotate(-360deg) scale(.62)", opacity: 1, offset: 0.82 },
      { transform: "translate(-1680px,860px) rotate(-520deg) scale(.4)", opacity: 0 },
    ],
    { duration: 1250, easing: "cubic-bezier(.2,.5,.55,1)", fill: "forwards" }
  );
});
