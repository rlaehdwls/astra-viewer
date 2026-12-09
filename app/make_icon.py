"""Draws the app icon (a camera bar with three lenses over a depth gradient) -> AstraViewer.icns"""
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np

S = 1024
out_dir = os.path.dirname(os.path.abspath(__file__))

# depth-style gradient background (red near -> blue far)
grad = np.tile(np.linspace(255, 0, S, dtype=np.uint8)[:, None], (1, S))
img = cv2.applyColorMap(grad, cv2.COLORMAP_JET)
img = cv2.addWeighted(img, 0.85, np.zeros_like(img), 0.15, 0)

# rounded-square mask (macOS style)
mask = np.zeros((S, S), np.uint8)
r, m = 190, 70
cv2.rectangle(mask, (m + r, m), (S - m - r, S - m), 255, -1)
cv2.rectangle(mask, (m, m + r), (S - m, S - m - r), 255, -1)
for cx, cy in [(m + r, m + r), (S - m - r, m + r), (m + r, S - m - r), (S - m - r, S - m - r)]:
    cv2.circle(mask, (cx, cy), r, 255, -1, cv2.LINE_AA)

# camera bar with three lenses
cv2.rectangle(img, (170, 400), (854, 624), (35, 35, 35), -1)
cv2.rectangle(img, (170, 400), (854, 624), (90, 90, 90), 8)
for x, ring in [(310, (60, 60, 200)), (512, (200, 200, 200)), (714, (200, 120, 60))]:
    cv2.circle(img, (x, 512), 72, ring, 10, cv2.LINE_AA)
    cv2.circle(img, (x, 512), 50, (10, 10, 10), -1, cv2.LINE_AA)
    cv2.circle(img, (x - 18, 494), 12, (230, 230, 230), -1, cv2.LINE_AA)

rgba = np.dstack([img, mask])
iconset = os.path.join(out_dir, "build", "AstraViewer.iconset")
shutil.rmtree(iconset, ignore_errors=True)
os.makedirs(iconset)
for size in [16, 32, 128, 256, 512]:
    for scale in [1, 2]:
        px = size * scale
        name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
        cv2.imwrite(os.path.join(iconset, name), cv2.resize(rgba, (px, px), interpolation=cv2.INTER_AREA))
subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(out_dir, "AstraViewer.icns")], check=True)
print("icon written")
sys.exit(0)
