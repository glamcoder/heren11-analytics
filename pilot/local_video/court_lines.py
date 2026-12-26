"""Find the long straight yellow court lines on an empty-court background plate.

Usage: court_lines.py PLATE.png OUT_PREVIEW.jpg
Prints each detected line as  angle  rho  (x1,y1)-(x2,y2)  length  so the court lines can be named.
"""
import sys

import cv2
import numpy as np

plate, preview = sys.argv[1], sys.argv[2]
img = cv2.imread(plate)
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
mask = cv2.inRange(hsv, (18, 80, 140), (36, 255, 255))
mask[:600] = 0  # nothing of the floor above the hall wall line
mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
segs = cv2.HoughLinesP(mask, 1, np.pi / 720, threshold=60, minLineLength=120, maxLineGap=25)
lines = []
for x1, y1, x2, y2 in (segs.reshape(-1, 4).tolist() if segs is not None else []):
    ang = np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180
    nx, ny = -np.sin(np.radians(ang)), np.cos(np.radians(ang))
    rho = x1 * nx + y1 * ny
    lines.append([ang, rho, x1, y1, x2, y2, np.hypot(x2 - x1, y2 - y1)])
# merge collinear segments
lines.sort(key=lambda l: -l[6])
merged = []
for l in lines:
    for m in merged:
        dang = min(abs(l[0] - m[0]), 180 - abs(l[0] - m[0]))
        if dang < 1.5 and abs(l[1] - m[1]) < 8:
            m[7].append(l); break
    else:
        merged.append(l + [[l]])
out = img.copy()
for i, m in enumerate(merged):
    pts = np.array([[s[2], s[3]] for s in m[7]] + [[s[4], s[5]] for s in m[7]], np.float32)
    vx, vy, x0, y0 = cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
    t = (pts - [x0, y0]) @ [vx, vy]
    a, b = (x0 + vx * t.min(), y0 + vy * t.min()), (x0 + vx * t.max(), y0 + vy * t.max())
    total = sum(s[6] for s in m[7])
    if total < 200:
        continue
    print(f"L{i:02d} angle {m[0]:6.1f}  ({a[0]:.0f},{a[1]:.0f})-({b[0]:.0f},{b[1]:.0f})  support {total:.0f}px")
    cv2.line(out, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), (0, 0, 255), 2)
    cv2.putText(out, f"L{i:02d}", (int((a[0] + b[0]) / 2), int((a[1] + b[1]) / 2) - 5), 0, 0.8, (0, 0, 255), 2)
cv2.imwrite(preview, out[500:])
