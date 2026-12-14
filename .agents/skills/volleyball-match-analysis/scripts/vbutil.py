"""Shared helpers for the volleyball analysis scripts. Python stdlib + ffmpeg only."""
import json
import os
import shutil
import subprocess
import sys


def need(tool):
    if shutil.which(tool) is None:
        sys.exit(f"error: '{tool}' not found on PATH. Install ffmpeg (brew install ffmpeg / apt install ffmpeg).")


def probe(video):
    need("ffprobe")
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate:format=duration",
         "-of", "json", video],
        check=True, capture_output=True, text=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {"width": int(s["width"]), "height": int(s["height"]),
            "fps": float(num) / float(den), "duration": float(j["format"]["duration"])}


def hms(t):
    t = max(0.0, float(t))
    h, rem = divmod(int(t), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def parse_time(v):
    """Accept seconds ('754.2') or h:mm:ss / mm:ss."""
    v = str(v).strip()
    if ":" not in v:
        return float(v)
    parts = [float(p) for p in v.split(":")]
    t = 0.0
    for p in parts:
        t = t * 60 + p
    return t


def parse_crop(c):
    """'x:y:w:h' -> tuple of ints."""
    x, y, w, h = (int(float(p)) for p in c.split(":"))
    return x, y, w, h


def grab_frame(video, t, out_path, vf=None, quality=3):
    """Extract one frame at time t (fast seek). vf: optional ffmpeg filter string."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-q:v", str(quality), out_path]
    subprocess.run(cmd, check=True)


def tile_images(pattern_dir, prefix, cols, rows, out_prefix, count, quality=3):
    """Tile prefix_%05d.jpg images (all the same size) into sheets of cols x rows.
    Returns the list of sheet paths. Sheet k holds images k*cols*rows ... (k+1)*cols*rows-1, row-major."""
    per = cols * rows
    sheets = []
    for k in range((count + per - 1) // per):
        out = f"{out_prefix}_{k + 1:03d}.jpg"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-start_number", str(k * per),
             "-i", os.path.join(pattern_dir, f"{prefix}_%05d.jpg"),
             "-frames:v", "1", "-vf", f"tile={cols}x{rows}:padding=4:color=white",
             "-q:v", str(quality), out], check=True)
        sheets.append(out)
    return sheets


def write_index(path, sheets, times, cols, rows, extra=None):
    """Write a human/agent readable index mapping sheet tiles to timestamps."""
    per = cols * rows
    with open(path, "w") as f:
        f.write(f"# Tiles are read left-to-right, top-to-bottom. Grid: {cols} cols x {rows} rows.\n")
        for k, sheet in enumerate(sheets):
            f.write(f"\n## {os.path.basename(sheet)}\n")
            for i, t in enumerate(times[k * per:(k + 1) * per]):
                r, c = divmod(i, cols)
                label = f" {extra[k * per + i]}" if extra else ""
                f.write(f"tile r{r + 1}c{c + 1}  t={t:.1f}s ({hms(t)}){label}\n")
