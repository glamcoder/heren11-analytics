#!/usr/bin/env python3
"""Find every moment the on-screen scoreboard changes, and make sheets of the scoreboard
right after each change so the score can be read quickly.

Give one --crop per area that changes when a point is scored (each points box, the set
number, the sets counter). Crops are x:y:w:h in source pixels. Find them first by looking at
one full frame (frames.py --start T --end T+1 --cols 1 --rows 1 --width 1920).

Example
  python3 -I score_changes.py VIDEO --out analysis/score \
      --crop 570:885:235:165 --crop 1185:885:235:165 --crop 955:930:80:80

Outputs in --out:
  changes.csv          t_change seconds, h:mm:ss, which crops changed
  board_NNN.jpg        scoreboard image just after each change, tiled
  index.txt            maps every tile to its change number and timestamp

The scoreboard is usually updated by a person, so a change typically lands 1-10 s after the
rally actually ended. Overlay pop-ups (set summaries, sponsor cards) also show up as changes.
"""
import argparse
import csv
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
    ap.add_argument("--crop", action="append", required=True, help="x:y:w:h (repeatable)")
    ap.add_argument("--fps", type=float, default=2.0, help="samples per second (default 2)")
    ap.add_argument("--threshold", type=int, default=170,
                    help="gray level 0-255 above which a pixel counts as 'digit' (default 170; "
                         "use --invert for dark digits on a light board)")
    ap.add_argument("--invert", action="store_true")
    ap.add_argument("--tol", type=float, default=0.04,
                    help="fraction of a crop's pixels that must flip to count as a change (default 0.04)")
    ap.add_argument("--persist", type=int, default=3,
                    help="samples the new state must hold before it is accepted (default 3)")
    ap.add_argument("--start", default="0")
    ap.add_argument("--end", default=None)
    ap.add_argument("--board-crop", help="x:y:w:h shown in the sheets (default: box around all crops)")
    ap.add_argument("--board-width", type=int, default=480)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--rows", type=int, default=10)
    a = ap.parse_args()

    vbutil.need("ffmpeg")
    info = vbutil.probe(a.video)
    start = vbutil.parse_time(a.start)
    end = min(vbutil.parse_time(a.end), info["duration"]) if a.end else info["duration"]
    crops = [vbutil.parse_crop(c) for c in a.crop]

    # Every crop is scaled to a fixed height H and stacked side by side into one gray strip.
    H = 24
    widths = [max(8, round(w * H / h)) for (_, _, w, h) in crops]
    parts = [f"[0:v]fps={a.fps},split={len(crops)}" + "".join(f"[s{i}]" for i in range(len(crops)))] \
        if len(crops) > 1 else [f"[0:v]fps={a.fps}[s0]"]
    for i, ((x, y, w, h), sw) in enumerate(zip(crops, widths)):
        parts.append(f"[s{i}]crop={w}:{h}:{x}:{y},scale={sw}:{H},format=gray[c{i}]")
    if len(crops) > 1:
        parts.append("".join(f"[c{i}]" for i in range(len(crops))) + f"hstack=inputs={len(crops)}[o]")
        outlabel = "[o]"
    else:
        outlabel = "[c0]"
    total_w = sum(widths)
    frame_bytes = total_w * H

    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", a.video,
         "-an", "-filter_complex", ";".join(parts), "-map", outlabel, "-f", "rawvideo", "-"],
        stdout=subprocess.PIPE)

    # Column ranges of each crop inside the stacked strip.
    ranges, x0 = [], 0
    for sw in widths:
        ranges.append((x0, x0 + sw))
        x0 += sw

    def signature(buf):
        sig = []
        for (c0, c1) in ranges:
            bits = []
            for row in range(H):
                off = row * total_w
                seg = buf[off + c0: off + c1]
                bits.extend((b < a.threshold) if a.invert else (b > a.threshold) for b in seg)
            sig.append(bits)
        return sig

    def differs(b1, b2):
        flips = sum(1 for p, q in zip(b1, b2) if p != q)
        return flips / len(b1) > a.tol

    # Each crop is tracked on its own, so one noisy crop cannot hide changes in the others.
    n = len(crops)
    stable, cand, cand_i, count = [None] * n, [None] * n, [0] * n, [0] * n
    raw = []  # (sample index, crop)
    i = 0
    period = 1.0 / a.fps
    while True:
        buf = proc.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        sig = signature(buf)
        for c in range(n):
            s = sig[c]
            if stable[c] is None:
                stable[c] = s
            elif differs(stable[c], s):
                if cand[c] is None or differs(cand[c], s):
                    cand[c], cand_i[c], count[c] = s, i, 1
                else:
                    count[c] += 1
                if count[c] >= a.persist:
                    raw.append((cand_i[c], c))
                    stable[c], cand[c] = cand[c], None
            else:
                cand[c] = None
        i += 1
    # Merge changes of different crops that start within 2 s of each other.
    raw.sort()
    changes = []
    for si, c in raw:
        t = start + si * period
        if changes and t - changes[-1][0] <= 2.0:
            if c not in changes[-1][1]:
                changes[-1][1].append(c)
        else:
            changes.append((t, [c]))
    proc.wait()
    if proc.returncode not in (0, None):
        sys.exit("error: ffmpeg failed while reading the video")

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "changes.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["n", "t_change", "hms", "changed_crops"])
        for n, (t, which) in enumerate(changes, 1):
            w.writerow([n, f"{t:.1f}", vbutil.hms(t), " ".join(str(c + 1) for c in which)])

    # Sheets of the board right after each change (+ one at the very start for reference).
    if a.board_crop:
        bx, by, bw, bh = vbutil.parse_crop(a.board_crop)
    else:
        pad = 20
        bx = max(0, min(c[0] for c in crops) - pad)
        by = max(0, min(c[1] for c in crops) - pad)
        bw = min(info["width"], max(c[0] + c[2] for c in crops) + pad) - bx
        bh = min(info["height"], max(c[1] + c[3] for c in crops) + pad) - by
    vf = f"crop={bw}:{bh}:{bx}:{by},scale={a.board_width}:-2"
    shots = [start + 0.5] + [t + (a.persist * period) + 0.3 for t, _ in changes]
    labels = ["(start)"] + [f"change #{n}" for n in range(1, len(changes) + 1)]
    bdir = os.path.join(a.out, "boards")
    shutil.rmtree(bdir, ignore_errors=True)
    os.makedirs(bdir)
    for k, t in enumerate(shots):
        vbutil.grab_frame(a.video, min(t, info["duration"] - 0.1), os.path.join(bdir, f"b_{k:05d}.jpg"), vf)
    sheets = vbutil.tile_images(bdir, "b", a.cols, a.rows, os.path.join(a.out, "board"), len(shots))
    vbutil.write_index(os.path.join(a.out, "index.txt"), sheets, shots, a.cols, a.rows, labels)
    shutil.rmtree(bdir)
    print(f"{len(changes)} scoreboard changes -> {os.path.join(a.out, 'changes.csv')}; "
          f"{len(sheets)} board sheet(s) (see index.txt)")


if __name__ == "__main__":
    main()
