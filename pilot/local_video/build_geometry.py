"""Compose a court->image homography for every stable camera segment.

Each camera view has one hand-calibrated reference plate (court->image homography from court-line
constraints). Other segments of the same view are linked to that plate by a SIFT image->image
homography on the static hall (valid because the camera only panned/tilted between them).

Usage: build_geometry.py WORK_OUT_DIR
Reads  plate_<start>_<end>.png, H_V1.npy (plate 600_1900), H_V2.npy (plate 2210_3090)
Writes geometry.json: [{start, end, view, inliers, H}]  with H mapping court (u, v) metres -> pixels.
Court frame: u = 0..9 across (left->right as seen from the camera), v = -9..9 along, v = 0 at the net,
v < 0 is the camera-side (near) half.
"""
import glob
import json
import re
import sys

import cv2
import numpy as np

out = sys.argv[1]
refs = {"V1": ("600_1900", np.load(f"{out}/H_V1.npy")), "V2": ("2210_3090", np.load(f"{out}/H_V2.npy"))}
sift = cv2.SIFT_create(4000)


def feats(path):
    g = cv2.imread(path, 0)
    m = np.zeros_like(g); m[150:] = 255  # skip scoreboard overlay
    return sift.detectAndCompute(g, m)


ref_feats = {k: feats(f"{out}/plate_{p}.png") for k, (p, _) in refs.items()}
geometry = []
for plate in sorted(glob.glob(f"{out}/plate_*.png"), key=lambda s: int(re.findall(r"_(\d+)_", s)[0])):
    a, b = map(int, re.findall(r"plate_(\d+)_(\d+)", plate)[0])
    kb, db = feats(plate)
    best = None
    for view, (ka, da) in ref_feats.items():
        m = cv2.BFMatcher().knnMatch(da, db, k=2)
        good = [x for x, y in m if x.distance < 0.7 * y.distance]
        if len(good) < 12:
            continue
        src = np.float32([ka[x.queryIdx].pt for x in good]); dst = np.float32([kb[x.trainIdx].pt for x in good])
        Him, inl = cv2.findHomography(src, dst, cv2.RANSAC, 3)
        if Him is not None and (best is None or inl.sum() > best[1]):
            best = (view, int(inl.sum()), Him)
    if best is None or best[1] < 60:
        print(f"{a}-{b}: no reliable view match, skipped"); continue
    view, inl, Him = best
    H = Him @ refs[view][1]
    H /= H[2, 2]
    geometry.append({"start": a, "end": b, "view": view, "inliers": inl, "H": H.tolist()})
    print(f"{a}-{b}: view {view}, {inl} inliers")
json.dump(geometry, open(f"{out}/geometry.json", "w"), indent=1)
