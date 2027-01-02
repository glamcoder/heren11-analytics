"""Convert pilot outputs into the inputs of the vendored VballNet court-aware analyser
(asigatchov/fast-volleyball-tracking-inference, MIT): one court JSON per camera segment and a
ravel-vb-predictions-v1 players file.

Usage: to_vendor_inputs.py GEOMETRY.json PLAYERS.jsonl OUT_DIR [--fps 30]
Writes OUT_DIR/court_<start>_<end>.json and OUT_DIR/players_v1.json
Court corner order expected by the vendor: (-L/2,-W/2), (L/2,-W/2), (L/2,W/2), (-L/2,W/2) with x along
the 18 m length. Pilot frame: u across (0..9), v along (-9..9). So x = v, y = u - 4.5.
"""
import json
import sys

import numpy as np

geometry_path, players_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
fps = float(sys.argv[sys.argv.index("--fps") + 1]) if "--fps" in sys.argv else 30.0

# Net-top tape where it crosses each sideline, read off the reference plates (pixels).
NET_TOP = {"V1": [(578, 496), (1440, 489)], "V2": [(501, 490), (1314, 494)]}
REF_H = {}
for g in json.load(open(geometry_path)):
    if g["start"] in (600, 2210):
        REF_H[g["view"]] = np.array(g["H"])

for g in json.load(open(geometry_path)):
    H = np.array(g["H"])
    pts = []
    # 1_back_left, 2_back_left, 3_back_right, 4_back_right, 5_center_left, 6_center_right in pilot (u, v)
    for u, v in [(0, -9), (0, 9), (9, 9), (9, -9), (0, 0), (9, 0)]:
        p = H @ [u, v, 1.0]
        pts += [round(float(p[0] / p[2]), 1), round(float(p[1] / p[2]), 1), 2]
    Him = H @ np.linalg.inv(REF_H[g["view"]])  # reference plate -> this segment
    for x, y in NET_TOP[g["view"]]:  # 7_net_left, 8_net_right
        p = Him @ [x, y, 1.0]
        pts += [round(float(p[0] / p[2]), 1), round(float(p[1] / p[2]), 1), 2]
    court = {"images": [{"width": 1920, "height": 1080}], "annotations": [{"keypoints": pts}],
             "segment": [g["start"], g["end"]], "view": g["view"]}
    json.dump(court, open(f"{out}/court_{g['start']}_{g['end']}.json", "w"), indent=1)

preds = []
for line in open(players_path):
    d = json.loads(line)
    frame = int(round(d["t"] * fps))
    for p in d["p"]:
        if p[5] < 0:
            continue
        # keep track ids unique across rallies
        preds.append({"frame_index": frame, "time_sec": d["t"], "class_name": "player",
                      "track_id": d["set"] * 100000 + d["rally"] * 1000 + p[5], "score": p[4],
                      "bbox_xyxy": [p[0], p[1], p[2], p[3]]})
json.dump({"format": "ravel-vb-predictions-v1", "fps": fps, "source_size": [1920, 1080], "predictions": preds},
          open(f"{out}/players_v1.json", "w"))
print("courts + players written:", len(preds), "player boxes")
