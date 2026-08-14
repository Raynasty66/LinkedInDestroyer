Drop the Gojo channeling clip here as gojo-channel.mp4 (or .webm).

The page detects it automatically: if it loads, the clip drives the channel
beat and the CSS orbs stand down. If it is absent, the orbs play instead.

Notes:
  - A clip with a black background composites cleanly; mix-blend-mode:screen
    drops the black out. Footage on a white background will not key out.
  - Keep it short. Only the first ~700ms is visible before the collision.
  - Square framing works best; the element is 340x340 and object-fit:contain.
