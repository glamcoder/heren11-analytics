#!/usr/bin/env python3
"""Detect likely referee whistles from the audio track (band-limited loudness bursts).

Useful when the video has NO usable scoreboard: whistles mark serve permission and rally end,
so pairs of whistles bracket rallies. It is a hint generator, not ground truth: crowd cheers,
shoe squeaks and other courts' whistles create false positives. Confirm with frames.py.

Example
  python3 -I whistles.py VIDEO --out analysis/audio [--start 0 --end 3600]

Outputs whistles.csv (t_start, t_end, peak_db, hms) in --out.
"""
import argparse
import csv
import os
import re
import statistics
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vbutil  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", default="0")
    ap.add_argument("--end", default=None)
    ap.add_argument("--freq", type=float, default=3300, help="band centre Hz (whistles ~2.5-4.5 kHz)")
    ap.add_argument("--band", type=float, default=1600, help="band width Hz")
    ap.add_argument("--margin", type=float, default=12.0,
                    help="dB above the running median that counts as a whistle (default 12)")
    ap.add_argument("--min-len", type=float, default=0.2, help="minimum burst length in s")
    a = ap.parse_args()

    vbutil.need("ffmpeg")
    info = vbutil.probe(a.video)
    start = vbutil.parse_time(a.start)
    end = min(vbutil.parse_time(a.end), info["duration"]) if a.end else info["duration"]
    win = 0.05  # 50 ms windows at 16 kHz = 800 samples
    af = (f"aresample=16000,highpass=f={a.freq - a.band / 2},lowpass=f={a.freq + a.band / 2},"
          f"asetnsamples=n=800:p=0,astats=metadata=1:reset=1,"
          f"ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-")
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}",
                          "-i", a.video, "-vn", "-af", af, "-f", "null", "-"],
                         check=True, capture_output=True, text=True).stdout
    times, levels = [], []
    t = None
    for line in out.splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
            continue
        m = re.search(r"RMS_level=(-?[\d.]+|-inf)", line)
        if m and t is not None:
            v = m.group(1)
            times.append(start + t)
            levels.append(-120.0 if v == "-inf" else float(v))
    if not levels:
        sys.exit("error: no audio levels read (does the video have an audio track?)")

    # Running median over ~10 s as the noise floor.
    half = int(5 / win)
    bursts, cur = [], None
    step = 20  # recompute the median every second for speed
    floor = statistics.median(levels[:2 * half])
    for i, (ti, lv) in enumerate(zip(times, levels)):
        if i % step == 0:
            lo, hi = max(0, i - half), min(len(levels), i + half)
            floor = statistics.median(levels[lo:hi])
        if lv > floor + a.margin:
            if cur is None:
                cur = [ti, ti, lv]
            else:
                cur[1], cur[2] = ti, max(cur[2], lv)
        elif cur is not None:
            if ti - cur[1] > 0.15:  # allow tiny gaps inside one whistle
                if cur[1] - cur[0] + win >= a.min_len:
                    bursts.append(cur)
                cur = None
    if cur is not None and cur[1] - cur[0] + win >= a.min_len:
        bursts.append(cur)

    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "whistles.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["n", "t_start", "t_end", "peak_db", "hms"])
        for n, (s, e, p) in enumerate(bursts, 1):
            w.writerow([n, f"{s:.2f}", f"{e + win:.2f}", f"{p:.1f}", vbutil.hms(s)])
    print(f"{len(bursts)} whistle candidates -> {path}")


if __name__ == "__main__":
    main()
