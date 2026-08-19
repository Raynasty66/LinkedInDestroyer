"""Renders demo/scene.html to a video and lays the soundtrack over it.

    uv run python demo/record.py

Writes demo/assets/demo.mp4. Needs ffmpeg on PATH and a Chromium for Playwright
(`uv run playwright install chromium`). The scene is served over HTTP because it
fetches its own manifest.

It does not screen-record. Playwright's recorder tops out at 25fps, and resampling that
to 30 means inventing five frames a second by repetition -- an uneven 5:6 cadence that
reads as judder on long even slides. Instead the scene hands over its clock: this steps
it one frame at a time, photographs each frame, and pipes the lot into ffmpeg at a true
60fps. Nothing is dropped, repeated or jittered, and because the clock is driven rather
than measured, every sound cue is a fixed number instead of something to go looking for
in the picture afterwards.
"""

import argparse
import functools
import http.server
import shutil
import socketserver
import subprocess
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "demo" / "assets"

WIDTH, HEIGHT = 1600, 900
FPS = 60

# Where the word "Gojo" starts in the narration, off the transcript's word timings. The
# orb has to land on it.
GOJO_AT = 14.32
# How far into the blast clip the bang actually is. Measured off the waveform, not guessed:
# the file opens with a third of a second of rumble and the transient itself is at 0.42.
# Half a second was putting the bang 80ms ahead of the picture.
BLAST_PEAK = 0.42

NARRATION = OUT_DIR / "narration.m4a"
CONJURE = ROOT / "extension" / "hollow-sound.mp3"
BLAST = ROOT / "extension" / "hollow-impact.mp3"
SFX_DIR = OUT_DIR / "sfx"

# How loud each effect sits under the voice. The throw gets room; the post leaving is
# pulled back so it does not swamp the bang it is supposed to be following.
SFX_GAIN = {"swish4": 0.85, "swish5": 0.6, "pop": 0.45, "write": 0.8}
SFX_DEFAULT = 0.55


def serve(root: Path):
    """Serves the repo over HTTP on a free port, in a daemon thread."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    httpd.RequestHandlerClass.log_message = lambda *a, **k: None
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd.server_address[1]


BROWSER_ARGS = [
    "--force-device-scale-factor=1",
    "--hide-scrollbars",
    "--ignore-gpu-blocklist",
    "--enable-gpu-rasterization",
    "--use-angle=d3d11",
    "--enable-unsafe-swiftshader",
]


def audio_args(cues: dict, duration: float):
    """The soundtrack: one input per track, each delayed to its own cue."""
    tracks = [
        (NARRATION, cues["narration"], 1.0),
        (CONJURE, cues["conjure"], 0.5),
        (BLAST, cues["impact"] - BLAST_PEAK, 0.9),
    ]
    for when, sfx in cues["sfx"]:
        path = SFX_DIR / f"{sfx}.mp3"
        if not path.exists():
            raise SystemExit(f"the scene asks for a sound that is not there: {path}")
        tracks.append((path, when, SFX_GAIN.get(sfx, SFX_DEFAULT)))

    inputs, chains = [], []
    for i, (path, delay, volume) in enumerate(tracks, start=1):
        inputs += ["-i", str(path)]
        ms = max(0, int(round(delay * 1000)))
        chains.append(f"[{i}:a]aformat=channel_layouts=stereo,"
                      f"adelay={ms}|{ms},volume={volume}[a{i}]")
    mixed = "".join(f"[a{i}]" for i in range(1, len(tracks) + 1))
    chains.append(f"{mixed}amix=inputs={len(tracks)}:duration=longest:normalize=0,"
                  "alimiter=level_in=1:level_out=0.95[a]")
    return inputs, ";".join(chains), len(tracks)


def render(port: int, headed: bool, out: Path):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed, args=BROWSER_ARGS)
        page = browser.new_context(
            viewport={"width": WIDTH, "height": HEIGHT},
            device_scale_factor=1,
        ).new_page()
        page.goto(f"http://127.0.0.1:{port}/demo/scene.html?render=1",
                  wait_until="networkidle")
        # The scene lays the condemned post over the feed once its manifest arrives, and
        # every frame depends on that having happened.
        page.evaluate("() => window.sceneReady")
        page.wait_for_timeout(400)

        cues = page.evaluate("() => window.sceneCues")
        duration = cues["end"] / 1000
        frames = int(duration * FPS)

        sound_in, chains, _ = audio_args({
            "narration": (cues["impact"] / 1000) - GOJO_AT,
            "conjure": cues["conjure"] / 1000,
            "impact": cues["impact"] / 1000,
            "sfx": [(s["at"] / 1000, s["sfx"]) for s in cues["sfx"]],
        }, duration)

        # Frames come over as JPEG, not PNG: Chrome takes ~1.2s to encode a 1600x900 PNG
        # and ~0.1s for a JPEG, which is 25 minutes against 2 for the same 1200 frames.
        # At quality 95 into x264 crf 17 there is nothing to see either way.
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostats",
            "-f", "image2pipe", "-vcodec", "mjpeg",
            "-framerate", str(FPS), "-i", "-",
            *sound_in,
            "-filter_complex", chains,
            "-map", "0:v", "-map", "[a]",
            "-t", f"{duration:.2f}",
            "-c:v", "libx264", "-preset", "slow", "-crf", "17",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k",
            str(out),
        ]
        # ffmpeg's stderr goes to a file, never a pipe. On a pipe nobody drains, ffmpeg
        # blocks once the 64K buffer fills, stops reading frames, and the whole thing
        # deadlocks with both sides waiting on each other.
        log = OUT_DIR / "ffmpeg.log"
        with open(log, "wb") as errfile:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=errfile)

            print(f"rendering {frames} frames at {FPS}fps ({duration:.1f}s)", flush=True)
            for n in range(frames):
                page.evaluate("t => window.seekTo(t)", n * 1000 / FPS)
                proc.stdin.write(page.screenshot(type="jpeg", quality=95))
                if n % 180 == 0:
                    print(f"  {n}/{frames}", flush=True)
            proc.stdin.close()
            code = proc.wait()
        if code != 0:
            raise SystemExit("ffmpeg failed:\n" + log.read_text(errors="replace")[-2000:])
        browser.close()

    return cues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--headed", action="store_true",
                    help="show the browser while it renders")
    ap.add_argument("--size", metavar="WxH",
                    help="render at this size instead of 1600x900, e.g. 3840x2160. The "
                         "scene is a page, so this renders natively rather than "
                         "upscaling; 4K takes about four times as long.")
    args = ap.parse_args()

    if args.size:
        global WIDTH, HEIGHT
        try:
            WIDTH, HEIGHT = (int(n) for n in args.size.lower().split("x"))
        except ValueError:
            raise SystemExit(f"--size wants WxH, got {args.size!r}")

    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is not on PATH")
    if not NARRATION.exists():
        raise SystemExit(f"missing narration: {NARRATION}")

    out = OUT_DIR / "demo.mp4"
    port = serve(ROOT)
    cues = render(port, args.headed, out)
    print(f"wrote {out}")
    print(f"  impact at {cues['impact']/1000:.2f}s, "
          f"narration at {cues['impact']/1000 - GOJO_AT:.2f}s, "
          f"{len(cues['sfx'])} effects")


if __name__ == "__main__":
    main()
