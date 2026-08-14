# Render brief: the Hollow Purple shot

You are rendering one short VFX clip in Blender. It will be composited over
a LinkedIn post inside a Chrome extension: the post dims, your clip plays on
top of it at full-post size, and at the moment your clip whites out, a
cracked hole appears punched through the post. Your footage is the entire
attack — charge-up, the sphere **fired straight at the camera**, impact.

## The shot, beat by beat (2.8 s total, 30 fps, 84 frames)

| time | what happens |
|---|---|
| 0.0 – 0.5 s | A blue energy orb (#38bdf8, white-hot core) and a red energy orb (#ff2D3D, white-hot core) fly in from opposite sides and begin orbiting each other tightly at frame center. Small scale — together they span ~15% of frame width. |
| 0.5 – 1.5 s | The orbs spiral inward and merge into a single violet sphere (#a855f7 body, white core, strong volumetric glow). It grows to ~25% of frame width, crackling — thin white/violet arcs, orbiting particles, energy being drawn inward. Tension builds. |
| 1.5 – 1.8 s | Anticipation: the sphere contracts ~15% and brightens hard, like it is being pulled back before a throw. |
| 1.8 – 2.2 s | **The throw.** The sphere launches DIRECTLY AT THE CAMERA — this is the beat that must sell. It accelerates from ~25% of frame width to overshooting the frame entirely (≥130%), with heavy motion blur, glow trails streaming behind it, the camera shaking 1–2% during the approach. The viewer should flinch. |
| 2.2 – 2.6 s | Impact whiteout: frame floods white-violet as the sphere hits the lens, then decays rapidly. |
| 2.6 – 2.8 s | Fully transparent (alpha delivery) or fully black (fallback delivery). Nothing visible. The extension reveals the hole at 2.2 s, under your decaying whiteout. |

## Look

- Jujutsu Kaisen "Hollow Purple": violet #a855f7 dominant, white-hot centers,
  the blue and red identities visible only during the charge.
- Emission shaders + bloom (Eevee is fine and fast; Cycles + denoise also
  fine). Volumetric glow around the sphere. Particles/energy arcs welcome.
- **Nothing else in frame.** No floor, no ground plane, no room, no
  backdrop object, no text, no watermark. The failure mode of the previous
  asset was a grey studio floor that could not be keyed out — the sphere
  must float in nothing.

## Delivery (hard requirements)

- **Frame:** square, 720×720. Sphere centered.
- **Duration/rate:** 2.8 s at 30 fps (84 frames).
- **Preferred format — WebM with alpha:** render with transparent film
  (Render Properties → Film → Transparent), export a PNG sequence with
  RGBA, then encode:

  ```bash
  ffmpeg -framerate 30 -i frame_%04d.png -c:v libvpx-vp9 \
    -pix_fmt yuva420p -b:v 0 -crf 32 hollow-shot.webm
  ```

- **Fallback format — MP4 on pure black:** only if alpha is impossible.
  Background must be true black (0,0,0) everywhere — it is keyed with a
  screen blend, and anything above black will ghost over the page:

  ```bash
  ffmpeg -framerate 30 -i frame_%04d.png -c:v libx264 \
    -pix_fmt yuv420p -crf 20 hollow-shot.mp4
  ```

- **File size:** ≤ 4 MB.
- **No audio track.**
- **Drop the file at:** `extension/hollow-shot.webm` (or `.mp4`) in this
  repository. Nothing else to wire up — the extension already looks for
  exactly these filenames, prefers the webm, sizes it to cover the whole
  post, and times the hole reveal to your 2.2 s whiteout. Reload the
  extension at `chrome://extensions` and the next slop post uses it.

## Self-check before you hand it off

1. 84 frames, 720×720, ≤ 4 MB, no audio.
2. Scrub frame ~66 (2.2 s): the sphere/flash fills ≥ 95% of the frame.
3. Scrub the last frame: fully transparent (webm) or pure black (mp4).
4. Alpha delivery: `ffprobe hollow-shot.webm` shows pixel format `yuva420p`
   (the `a` is the alpha plane).
5. Play it at 1× over any white webpage screenshot: during the charge you
   should see the page through everything except the sphere itself; during
   the throw the sphere should feel like it leaves the screen plane.
