# Render brief v2: the Hollow Purple throw

You are rendering one short VFX clip in Blender. It plays composited over a
LinkedIn post inside a Chrome extension: the post dims, your clip plays on
top at full-post size, and at your distant detonation a cracked hole appears
punched through the post.

**The staging is first-person.** The viewer is the one attacking. The sphere
charges up HUGE in the foreground — as if held right in front of the lens —
and is then hurled AWAY from the camera, shrinking into the distance with
perspective, where it detonates. Charge close, throw away, explode far.

## What the previous render got wrong (do not repeat)

1. **Everything was tiny.** Small rings drifting mid-frame. The charge must
   fill close to half the frame — it has to feel inches from the lens.
2. **The orbs were flat outline rings.** They must be solid, glowing energy
   spheres: emission core, volumetric glow, bloom. Nothing should ever read
   as a 2D circle.
3. **It flew toward the camera.** Wrong direction. The throw goes AWAY from
   the viewer, into the screen, ending in a distant burst.

## The shot, beat by beat (2.8 s total, 30 fps, 84 frames)

| time | what happens |
|---|---|
| 0.0 – 1.4 s | **Charge, in the foreground.** A blue energy sphere (#38bdf8, white-hot core) and a red energy sphere (#ff2d3d, white-hot core) arc in and spiral together LOW and CENTER in frame (center ≈ x 50%, y 62%), merging into a single violet sphere (#a855f7, white core). By 1.4 s it spans **40–50% of frame width**, crackling with thin white-violet arcs and orbiting particles, its glow washing the edges of frame. Slight handheld camera wobble sells that we're holding it. |
| 1.4 – 1.7 s | **Anticipation.** The sphere drops back toward us a touch (≈10% larger), brightens hard, arcs intensify — the wind-up before a throw. |
| 1.7 – 2.1 s | **The throw.** The sphere launches AWAY from the camera toward frame center, shrinking fast with perspective — from ~50% of frame width down to **~6%** — trailing motion-blurred streaks of violet light that point back toward the viewer. It should feel like it is flying down a corridor away from us. Camera recoils 1–2% at release. |
| 2.1 – 2.2 s | **Distant detonation.** The tiny sphere bursts at frame center: a hard white-violet flash expanding to ~55% of frame width, with an expanding shockwave ring. (The extension reveals the hole in the post at this moment, underneath your burst.) |
| 2.2 – 2.6 s | The burst decays; sparks/embers drift outward and fade. |
| 2.6 – 2.8 s | Fully transparent (alpha delivery) or pure black (fallback). Nothing visible. |

## Look

- Jujutsu Kaisen "Hollow Purple": violet #a855f7 dominant, white-hot
  centers; blue and red identities visible only during the charge.
- Solid volumetric energy spheres — emission shaders, bloom, glow halos.
  Eevee is fine (fast bloom); Cycles + denoise also fine.
- **Nothing else in frame.** No floor, no room, no backdrop object, no
  text, no watermark. The sphere floats in nothing.

## Delivery (hard requirements — unchanged from v1)

- **Frame:** square, 720×720.
- **Duration/rate:** 2.8 s at 30 fps (84 frames).
- **Preferred — WebM with alpha:** transparent film, PNG sequence, then:

  ```bash
  ffmpeg -framerate 30 -i frame_%04d.png -c:v libvpx-vp9 \
    -pix_fmt yuva420p -b:v 0 -crf 32 hollow-shot.webm
  ```

- **Fallback — MP4 on pure black** (0,0,0 everywhere; it is screen-keyed):

  ```bash
  ffmpeg -framerate 30 -i frame_%04d.png -c:v libx264 \
    -pix_fmt yuv420p -crf 20 hollow-shot.mp4
  ```

- **File size:** ≤ 4 MB. **No audio.**
- **Drop at:** `extension/hollow-shot.webm` (or `.mp4`). The extension
  already prefers these filenames, plays them full-post, and reveals the
  hole at your 2.1–2.2 s detonation. Reload at `chrome://extensions`.

## Self-check before you hand it off

1. 84 frames, 720×720, ≤ 4 MB, no audio; alpha delivery shows `yuva420p`
   in `ffprobe`.
2. Scrub frame 42 (1.4 s): the sphere spans ≥ 40% of frame width, sits
   low-center, and looks like a glowing volumetric ball — not a ring.
3. Scrub frame 60 (2.0 s): the sphere is small near frame center with a
   light trail pointing back toward the viewer.
4. Scrub frame 65 (~2.17 s): the detonation flash is at or near its peak.
5. Last frame: fully transparent (webm) or pure black (mp4).
6. Play it over any white webpage screenshot: the charge should feel like
   it is in YOUR hand, and the throw should visibly travel away from you
   into the page.
