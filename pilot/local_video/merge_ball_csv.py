"""Stitch ball.csv files computed on pieces of one video into a single match-time ball.csv.

The VballNet runner stops silently at some frames; re-encoding the rest of the video in pieces and
running each recovers the remainder. Each piece's frames are shifted by START * fps; where pieces
overlap, the later-starting piece wins.

Usage: merge_ball_csv.py OUT.csv BASE.csv PIECE.csv:START_SECONDS [PIECE.csv:START_SECONDS ...] [--fps 30]
"""
import csv
import sys

args = [x for x in sys.argv[1:] if not x.startswith("--")]
fps = float(sys.argv[sys.argv.index("--fps") + 1]) if "--fps" in sys.argv else 30.0
out, base, pieces = args[0], args[1], args[2:]
rows = {}
for r in csv.DictReader(open(base)):
    rows[int(r["Frame"])] = r
for spec in sorted(pieces, key=lambda s: float(s.rsplit(":", 1)[1])):
    path, start = spec.rsplit(":", 1)
    offset = int(round(float(start) * fps))
    for r in csv.DictReader(open(path)):
        f = int(r["Frame"]) + offset
        rows[f] = dict(r, Frame=str(f))
with open(out, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["Frame", "Visibility", "X", "Y", "Radius"])
    w.writeheader()
    for f in sorted(rows):
        w.writerow({k: rows[f][k] for k in w.fieldnames})
print(f"{len(rows)} frames written, last frame {max(rows)}")
