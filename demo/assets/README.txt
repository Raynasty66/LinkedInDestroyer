Drop the Gojo channeling clip here as gojo-channel.mp4 (or .webm).

The page actually plays gojo-channel-key.mp4 -- the raw clip trimmed to the
channel beat with its background crushed to black, so mix-blend-mode:screen
keys it out cleanly. Rebuild the keyed file from a new source clip with:

  ffmpeg -ss 0.9 -t 4.4 -i gojo-channel.mp4 \
    -vf "crop=380:360:130:0,curves=all='0/0 0.5/0.05 0.72/0.38 1/1',setpts=(PTS-STARTPTS)/1.9,fps=30" \
    -an -c:v libx264 -pix_fmt yuv420p -crf 20 gojo-channel-key.mp4

  (-ss/-t pick the converge->merge->starburst window; curves crushes the
   grey backdrop toward black; setpts compresses it to the 2.3s beat.)

The page detects the file automatically: if it loads, the clip drives the
channel beat, the CSS orbs stand down, and the flash/beam/shred timings
stretch to land on the starburst at ~2.2s. If no file is present the CSS
orbs play on the original 1.4s timeline instead -- nothing to configure.

Notes:
  - Only footage on a black (or crushed-to-black) background composites;
    screen blend drops black out. White or grey backgrounds will ghost.
  - Square-ish framing works best; the element is 340x340 object-fit:contain.
