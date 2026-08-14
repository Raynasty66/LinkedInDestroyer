# Render brief v3: the Hollow Purple flyby

You are rendering one short VFX clip in Blender. Understand the full
sequence it belongs to, because your footage is only the FINAL act:

1. **The conjuring (not yours):** the Chrome extension tints the whole
   LinkedIn page — blue light gathering from the LEFT edge, red from the
   RIGHT — slowly merging into a single purple hue over everything, while
   Gojo's conjuring audio plays. This is page CSS; do not render it.
2. **The flyby (yours):** out of that purple atmosphere, the orb WHOOSHES
   PAST the viewer — enormous, motion-blurred, clipping the edge of frame
   like it passed our shoulder — and rockets away into the distance.
3. **The kill (shared):** your orb detonates far off at frame center; at
   that instant the extension punches the cracked hole through the post,
   under your burst.

So: **your clip is empty for the first 2.2 seconds.** No charge-up, no
orbs forming — the page tint is doing that. Then the flyby, then the
detonation, then empty again. The timing mirrors the source scene's audio:
the incantation ends at 2.2 s, the orb travels for two full seconds, and
the blast hits at 4.2 s.

## What earlier renders got wrong (do not repeat)

1. Tiny flat outline rings floating mid-frame. The orb must be a solid,
   glowing, volumetric energy sphere — emission core, glow halo, bloom —
   and during the flyby it must be HUGE, partially out of frame.
2. Flying toward the camera. The travel is AWAY from the viewer.
3. A visible floor/backdrop. Nothing but the orb, ever.

## The shot, beat by beat (4.4 s total, 30 fps, 132 frames)

| time | what happens |
|---|---|
| 0.0 – 2.2 s | **Empty.** Fully transparent (alpha) / pure black (fallback). The page-level conjuring and incantation are happening; your frame shows nothing. |
| 2.2 – 2.6 s | **The pass.** The violet sphere (#a855f7 body, white-hot core) enters from the lower-left or lower-right corner EXTREMELY close — so close its edge fills 60–80% of the frame and part of it is cut off by the frame border, heavily motion-blurred, like it just passed our shoulder. |
| 2.6 – 4.0 s | **The travel.** The sphere recedes into the distance with perspective — a long, readable flight, not a blink: it shrinks steadily from filling the frame down to **~6% of frame width** at center, violet light trail streaming behind it back toward the viewer, small perspective drift so it feels alive. This beat is 1.4 s long on purpose; the audio's whoosh rides it. |
| 4.0 – 4.2 s | **Detonation.** The distant sphere bursts at frame center: hard white-violet flash expanding to ~55% of frame width plus an expanding shockwave ring, peaking near 4.15 s. (The extension reveals the hole at 4.2 s.) |
| 4.2 – 4.4 s | Burst decays fast; sparks fade; end empty. |

## Look

- Jujutsu Kaisen "Hollow Purple": violet #a855f7 dominant, white-hot core.
  (No blue/red in your clip — the page tint owns those.)
- Solid volumetric energy sphere: emission shaders, bloom, glow. Eevee is
  fine; Cycles + denoise also fine. Real motion blur on the flyby frames.
- **Nothing else in frame.** No floor, no room, no backdrop, no text.

## Delivery (hard requirements — unchanged)

- **Frame:** square, 720×720. **Duration:** 4.4 s at 30 fps (132 frames).
- **Preferred — WebM with alpha** (transparent film, PNG sequence, then):

  ```bash
  ffmpeg -framerate 30 -i frame_%04d.png -c:v libvpx-vp9 \
    -pix_fmt yuva420p -b:v 0 -crf 32 hollow-shot.webm
  ```

- **Fallback — MP4 on pure black** (0,0,0 everywhere; screen-keyed):

  ```bash
  ffmpeg -framerate 30 -i frame_%04d.png -c:v libx264 \
    -pix_fmt yuv420p -crf 20 hollow-shot.mp4
  ```

- **File size:** ≤ 4 MB. **No audio track** (the extension plays the
  conjuring sound separately from `extension/hollow-sound.mp3`).
- **Drop at:** `extension/hollow-shot.webm` (or `.mp4`), then reload the
  extension at `chrome://extensions`. Timing, sizing, and the hole reveal
  are already wired to this spec.

## Self-check before you hand it off

1. 132 frames, 720×720, ≤ 4 MB, no audio; alpha shows `yuva420p` in ffprobe.
2. Scrub frame 45 (1.5 s): completely empty.
3. Scrub frame 72 (2.4 s): the sphere is huge, clipped by the frame edge,
   motion-blurred — unmistakably passing close by.
4. Scrub frame 100 (3.33 s): mid-travel — the sphere is clearly smaller and
   receding, trail pointing back toward the viewer.
5. Scrub frame 118 (3.93 s): small sphere near center, about to burst.
6. Scrub frame 125 (~4.17 s): detonation at or near peak.
7. Last frame: fully transparent (webm) or pure black (mp4).
