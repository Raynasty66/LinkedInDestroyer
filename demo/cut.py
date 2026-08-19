"""Assembles the finished video from its parts.

    uv run python demo/cut.py            # -> demo/assets/cut.mp4
    uv run python demo/cut.py --list     # just print the running order

Edit SEGMENTS below; that list is the timeline. Each entry is one clip:

    Clip("path/to/file.mkv")                     as recorded
    Clip("file.mkv", speed=10)                   1000% -- a 10x timelapse
    Clip("file.mkv", start=4, end=19)            trimmed, in seconds
    Clip("file.mkv", mute=True)                  picture only

Everything is scaled to fit TARGET without distorting it and padded to fill, so 4K
screen captures, phone footage and the 16:9 demo can sit in the same timeline.
"""

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
OUT = ROOT / "demo" / "assets" / "cut.mp4"

# The demo renders at 60fps, so the timeline is 60fps: at 30 it would be thrown away.
# 30fps sources get their frames doubled, which is what any editor would do.
TARGET = (3840, 2160)
FPS = 60


@dataclass
class Clip:
    path: str
    speed: float = 1.0      # 10 = 1000%
    start: float | None = None
    end: float | None = None
    mute: bool = False
    note: str = ""

    def resolve(self) -> Path:
        p = Path(self.path)
        for base in (Path("."), ROOT, HOME):
            q = (base / p) if not p.is_absolute() else p
            if q.exists():
                return q
        return p


# ---------------------------------------------------------------- THE TIMELINE

SEGMENTS = [
    # TODO: the intro goes here. Drop the file in and it lands in front of the demo.
    # Clip("Videos/<intro>.mkv", note="intro"),

    Clip("demo/assets/demo.mp4", note="the extension demo"),

    # Sped up 1000%. Source audio is dropped -- at 10x it is only chatter.
    Clip("Videos/2026-08-15 21-11-09.mkv", speed=10, mute=True, note="timelapse, 1000%"),
]


# ------------------------------------------------------------------- BUILDING

def has_audio(path: Path) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True).stdout.strip()
    return bool(out)


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def atempo_chain(speed: float) -> str:
    """atempo only takes 0.5-2.0 at a time, so a 10x speed-up is a chain of them."""
    parts, remaining = [], speed
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.6f}")
    return ",".join(parts)


def build(segments):
    w, h = TARGET
    inputs, chains, joins = [], [], []

    for i, clip in enumerate(segments):
        path = clip.resolve()
        if not path.exists():
            raise SystemExit(f"segment {i + 1} is missing: {clip.path}")

        pre = []
        if clip.start is not None:
            pre += ["-ss", str(clip.start)]
        if clip.end is not None:
            pre += ["-to", str(clip.end)]
        inputs += pre + ["-i", str(path)]

        # Fit inside the frame without distorting it, then pad out to fill.
        v = (f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
             f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,"
             f"setsar=1,fps={FPS}")
        if clip.speed != 1.0:
            v += f",setpts=PTS/{clip.speed}"
        chains.append(v + f"[v{i}]")

        if clip.mute or not has_audio(path):
            chains.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{max(0.1, duration(path) / clip.speed)}[a{i}]")
        else:
            a = f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
            if clip.speed != 1.0:
                a += "," + atempo_chain(clip.speed)
            chains.append(a + f"[a{i}]")

        joins.append(f"[v{i}][a{i}]")

    chains.append("".join(joins) + f"concat=n={len(segments)}:v=1:a=1[v][a]")

    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostats",
        *inputs,
        "-filter_complex", ";".join(chains),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-r", str(FPS), "-c:a", "aac", "-b:a", "192k",
        str(OUT),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="print the running order and stop")
    args = ap.parse_args()

    if not SEGMENTS:
        raise SystemExit("SEGMENTS is empty -- nothing to cut")

    at = 0.0
    print(f"{len(SEGMENTS)} segment(s), {TARGET[0]}x{TARGET[1]} @ {FPS}fps\n")
    for i, clip in enumerate(SEGMENTS, start=1):
        path = clip.resolve()
        here = "MISSING" if not path.exists() else f"{duration(path) / clip.speed:6.1f}s"
        speed = f"  {clip.speed * 100:.0f}%" if clip.speed != 1.0 else ""
        print(f"  {i}. {at:6.1f}s  {here}{speed}  {path.name}"
              + (f"   ({clip.note})" if clip.note else ""))
        if path.exists():
            at += duration(path) / clip.speed
    print(f"\n  total {at:.1f}s")

    if args.list:
        return
    print("\ncutting...", flush=True)
    subprocess.run(build(SEGMENTS), check=True)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
