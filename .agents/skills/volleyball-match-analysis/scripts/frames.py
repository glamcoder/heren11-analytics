#!/usr/bin/env python3
"""Sample frames from a time window and tile them into contact sheets you can look at.

Examples
  # Whole-match overview, one frame every 30 s
  python3 -I frames.py VIDEO --every 30 --out analysis/overview
  # One rally in detail: 3 frames/s from 1:02:10 to 1:02:31
  python3 -I frames.py VIDEO --start 1:02:10 --end 1:02:31 --fps 3 --out analysis/rallies/s2r14
  # Zoom on a region (x:y:w:h in source pixels), e.g. to read shirt numbers
  python3 -I frames.py VIDEO --start 3725 --end 3729 --fps 4 --crop 700:500:900:450 --width 900 --cols 2 --rows 2 --out ...

Outputs in --out: sheet_NNN.jpg plus index.txt mapping every tile to its timestamp.
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vbutil  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", default="0", help="seconds or h:mm:ss (default 0)")
    ap.add_argument("--end", default=None, help="seconds or h:mm:ss (default end of video)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--fps", type=float, help="frames per second to sample")
    g.add_argument("--every", type=float, help="seconds between samples")
    ap.add_argument("--crop", help="x:y:w:h region of the source frame")
    ap.add_argument("--width", type=int, default=480, help="width of each tile in px (default 480)")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--quality", type=int, default=5, help="JPEG quality 2..31, lower is sharper (default 5)")
    ap.add_argument("--keep-frames", action="store_true", help="keep the individual frames")
    a = ap.parse_args()

    vbutil.need("ffmpeg")
    info = vbutil.probe(a.video)
    start = vbutil.parse_time(a.start)
    end = min(vbutil.parse_time(a.end), info["duration"]) if a.end else info["duration"]
    if end <= start:
        sys.exit("error: --end must be after --start")
    period = a.every if a.every else (1.0 / a.fps if a.fps else 1.0)

    os.makedirs(a.out, exist_ok=True)
    fdir = os.path.join(a.out, "frames")
    shutil.rmtree(fdir, ignore_errors=True)
    os.makedirs(fdir)

    vf = [f"fps=1/{period}"]
    if a.crop:
        x, y, w, h = vbutil.parse_crop(a.crop)
        vf.append(f"crop={w}:{h}:{x}:{y}")
    vf.append(f"scale={a.width}:-2")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}",
                    "-i", a.video, "-an", "-vf", ",".join(vf), "-q:v", str(a.quality), "-start_number", "0",
                    os.path.join(fdir, "f_%05d.jpg")], check=True)
    n = len([f for f in os.listdir(fdir) if f.endswith(".jpg")])
    if n == 0:
        sys.exit("error: no frames extracted")
    times = [start + i * period for i in range(n)]
    sheets = vbutil.tile_images(fdir, "f", a.cols, a.rows, os.path.join(a.out, "sheet"), n, quality=a.quality)
    vbutil.write_index(os.path.join(a.out, "index.txt"), sheets, times, a.cols, a.rows)
    if not a.keep_frames:
        shutil.rmtree(fdir)
    print(f"{n} frames -> {len(sheets)} sheet(s) in {a.out} (see index.txt)")


if __name__ == "__main__":
    main()
