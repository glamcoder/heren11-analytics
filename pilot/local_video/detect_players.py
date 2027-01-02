"""Person detection + tracking inside rally windows, with a torso colour signature per box.

Windows come from the verified score flow (each rally ends at its scoreboard change), so only
live play is processed:  [t_score_change - PRE, t_score_change + POST].

Usage: detect_players.py VIDEO RALLIES_CSV OUT.jsonl [--fps 10] [--model yolo11s.pt] [--imgsz 1280]
                         [--pre 25] [--post 1.5] [--limit N]
Output (one line per processed frame): {"t", "set", "rally", "p": [[x1,y1,x2,y2,conf,track_id,red,white,green,dark]]}
The four colour fractions are measured on the torso (20-55% of box height) and are used only to
check which team stands on which side; they never identify a person.
"""
import argparse
import csv
import json

import cv2
import numpy as np
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("rallies"); ap.add_argument("out")
ap.add_argument("--fps", type=float, default=10); ap.add_argument("--model", default="yolo11s.pt")
ap.add_argument("--imgsz", type=int, default=1280); ap.add_argument("--pre", type=float, default=25)
ap.add_argument("--post", type=float, default=1.5); ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--sets", default=None, help="comma-separated set numbers to process")
a = ap.parse_args()

rows = list(csv.DictReader(open(a.rallies)))
model = YOLO(a.model)
cap = cv2.VideoCapture(a.video)
src_fps = cap.get(cv2.CAP_PROP_FPS)
step = max(1, round(src_fps / a.fps))


def colours(frame, x1, y1, x2, y2):
    h = y2 - y1
    crop = frame[int(y1 + 0.2 * h):int(y1 + 0.55 * h), int(x1 + 0.2 * (x2 - x1)):int(x2 - 0.2 * (x2 - x1))]
    if crop.size == 0:
        return [0, 0, 0, 0]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    hh, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    red = ((hh < 8) | (hh > 170)) & (s > 110) & (v > 70)
    white = (s < 40) & (v > 170)
    green = (hh > 35) & (hh < 85) & (s > 80) & (v > 70)
    dark = v < 60
    n = len(hsv)
    return [round(float(x.sum()) / n, 3) for x in (red, white, green, dark)]


prev_end = -1
with open(a.out, "w") as f:
    for i, r in enumerate(rows):
        if a.limit and i >= a.limit:
            break
        tc = float(r["t_score_change"])
        start = max(tc - a.pre, prev_end)
        end = tc + a.post
        prev_end = end
        if a.sets and r["set"] not in a.sets.split(","):
            continue
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
        model.predictor = None  # fresh tracker per rally
        n = 0
        while True:
            ok = cap.grab()
            if not ok:
                break
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if t > end:
                break
            n += 1
            if n % step:
                continue
            ok, frame = cap.retrieve()
            res = model.track(frame, persist=True, classes=[0], conf=0.25, imgsz=a.imgsz, device="mps",
                              verbose=False, tracker="bytetrack.yaml")[0]
            people = []
            for b in res.boxes:
                x1, y1, x2, y2 = b.xyxy[0].tolist()
                people.append([round(x1), round(y1), round(x2), round(y2), round(float(b.conf), 2),
                               int(b.id) if b.id is not None else -1] + colours(frame, x1, y1, x2, y2))
            f.write(json.dumps({"t": round(t, 3), "set": int(r["set"]), "rally": int(r["rally"]), "p": people}) + "\n")
        f.flush()
