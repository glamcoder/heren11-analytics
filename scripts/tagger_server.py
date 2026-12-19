#!/usr/bin/env python3
"""Local-only video tagging server (see docs/video-tagger.md).

Serves the tagging page, streams the private match video from
recordings/video/ with HTTP Range support, and appends tag events to
recordings/work/<id>/tagging/tags.jsonl. It listens on 127.0.0.1 only;
nothing it reads or writes leaves the machine.

Usage:
  python3 scripts/tagger_server.py [--port 8765] [--season 2026-27]
  open http://127.0.0.1:8765/
"""
import argparse
import csv
import datetime as dt
import json
import mimetypes
import re
import subprocess
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import tag_compile  # noqa: E402

REPO = HERE.parent
STATIC = HERE / "tagger_static"
VIDEO_DIR = REPO / "recordings/video"
MATCH_ID = re.compile(r"^\d{5,9}$")
VIDEO_EXT = {".mp4", ".m4v", ".mov", ".webm"}
MAX_BODY = 64 * 1024
CHUNK = 1 << 20
_lock = threading.Lock()
_durations = {}


def probe_duration(path):
    key = (str(path), path.stat().st_mtime)
    if key not in _durations:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(path)],
                             capture_output=True, text=True, check=False)
        try:
            _durations[key] = float(out.stdout.strip())
        except ValueError:
            _durations[key] = None
    return _durations[key]


def find_videos(manifest, match_id):
    """Map video_id -> local file by recorded duration (+-1 s).

    A local override recordings/work/<id>/tagging/videos.json
    ({"part1": "/abs/path.mp4"}) wins when present.
    """
    override = REPO / "recordings/work" / match_id / "tagging/videos.json"
    if override.is_file():
        data = json.loads(override.read_text(encoding="utf-8"))
        return {k: Path(v) for k, v in data.items() if Path(v).is_file()}
    files = [p for p in VIDEO_DIR.glob("*") if p.suffix.lower() in VIDEO_EXT] if VIDEO_DIR.is_dir() else []
    found = {}
    for v in manifest["videos"]:
        want = float(v["duration_seconds"])
        hits = [p for p in files if (d := probe_duration(p)) is not None and abs(d - want) <= 1.0]
        if len(hits) == 1:
            found[v["video_id"]] = hits[0]
    return found


class Tagger:
    def __init__(self, repo, season):
        self.repo, self.season = Path(repo), season
        self._compile_locks = {}

    def paths(self, match_id):
        return tag_compile.paths(self.repo, self.season, match_id)

    def matches(self):
        root = self.repo / "recordings/matches" / self.season
        out = []
        for d in sorted(root.iterdir()) if root.is_dir() else []:
            if not (d / "manifest.json").is_file() or not MATCH_ID.match(d.name):
                continue
            m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
            with (d / "rallies.csv").open(newline="", encoding="utf-8") as fh:
                n_rows = sum(1 for _ in csv.DictReader(fh))
            state = tag_compile.load_state(self.paths(d.name)["tagging"] / "tags.jsonl")
            out.append({"match_id": d.name, "date": m["match_date"], "opponent": m["opponent"],
                        "sets": m["official_set_scores"], "logged_rallies": n_rows,
                        "expected_rallies": sum(sum(s) for s in m["official_set_scores"]),
                        "tagged": len(state["rallies"]), "lineups": len(state["lineups"]),
                        "videos_found": len(find_videos(m, d.name)), "videos": len(m["videos"])})
        return sorted(out, key=lambda m: m["date"])

    def match(self, match_id):
        p = self.paths(match_id)
        manifest = json.loads((p["published"] / "manifest.json").read_text(encoding="utf-8"))
        with (p["published"] / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        existing = {}
        pa = p["evidence"] / "player-actions.json"
        if pa.is_file():
            for r in json.loads(pa.read_text(encoding="utf-8"))["rallies"]:
                existing[f"{r['set']}:{r['rally']}"] = len(r["actions"])
        found = find_videos(manifest, match_id)
        keep = ("set", "rally", "video_id", "t_serve", "t_end", "score_us_before", "score_them_before",
                "score_us_after", "score_them_after", "serving", "winner", "outcome", "actor",
                "visibility", "t_score_change", "timing_confidence")
        return {
            "match_id": match_id, "season": self.season, "date": manifest["match_date"],
            "opponent": manifest["opponent"], "sets": manifest["official_set_scores"],
            "roster": tag_compile.load_roster(self.repo, self.season, match_id),
            "videos": [{"video_id": v["video_id"], "duration": v["duration_seconds"],
                        "available": v["video_id"] in found} for v in manifest["videos"]],
            "rows": [{k: r[k] for k in keep} for r in rows],
            "existing_actions": existing,
            "state": tag_compile.load_state(p["tagging"] / "tags.jsonl"),
        }

    def append(self, match_id, event):
        tag_compile.validate_event(event)
        event = dict(event, at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
        log = self.paths(match_id)["tagging"] / "tags.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        with _lock, log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")

    def compile(self, match_id):
        # One build-and-validate at a time per match: a second compile would delete the candidate in use.
        with _lock:
            lock = self._compile_locks.setdefault(match_id, threading.Lock())
        with lock:
            return self._compile(match_id)

    def _compile(self, match_id):
        cand, report = tag_compile.build_candidate(self.repo, self.season, match_id)
        helper = self.repo / ".agents/skills/volleyball-match-analysis/scripts/export_helper.py"
        r = subprocess.run([sys.executable, str(helper), "validate", str(cand)], cwd=self.repo,
                           capture_output=True, text=True, check=False)
        validation = None
        try:
            validation = json.loads(r.stdout) if r.stdout.strip() else None
        except ValueError:
            pass
        return {"candidate": str(cand.relative_to(self.repo)), "report": report,
                "valid": r.returncode in (0, 3) and validation is not None,
                "validation": validation, "error": r.stderr.strip()[-2000:] or None}


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "HS11Tagger/1"

        def log_message(self, fmt, *args):  # quiet: one line per error only
            if args and str(args[1]).startswith(("4", "5")):
                sys.stderr.write("%s %s\n" % (self.command, fmt % args))

        def send_json(self, obj, status=HTTPStatus.OK):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def fail(self, status, msg):
            sys.stderr.write(f"{self.command} {urlparse(self.path).path} rejected: {msg}\n")
            self.send_json({"error": msg}, status)

        def parts(self):
            return [unquote(x) for x in urlparse(self.path).path.split("/") if x]

        def do_GET(self):
            p = self.parts()
            try:
                if not p:
                    return self.static("index.html")
                if p[0] == "static" and len(p) == 2:
                    return self.static(p[1])
                if p == ["api", "matches"]:
                    return self.send_json(app.matches())
                if len(p) == 3 and p[:2] == ["api", "match"] and MATCH_ID.match(p[2]):
                    return self.send_json(app.match(p[2]))
                if len(p) == 3 and p[0] == "video" and MATCH_ID.match(p[1]):
                    return self.video(p[1], p[2])
            except (BrokenPipeError, ConnectionResetError):
                return  # the browser went away (reload, seek); nothing to answer
            except (tag_compile.TagError, OSError, ValueError, KeyError) as exc:
                return self.fail(HTTPStatus.BAD_REQUEST, str(exc))
            self.fail(HTTPStatus.NOT_FOUND, "not found")

        def do_POST(self):
            p = self.parts()
            if len(p) != 4 or p[:2] != ["api", "match"] or not MATCH_ID.match(p[2]):
                return self.fail(HTTPStatus.NOT_FOUND, "not found")
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self.fail(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "body too large")
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if p[3] == "event":
                    app.append(p[2], body)
                    return self.send_json({"ok": True})
                if p[3] == "compile":
                    return self.send_json(app.compile(p[2]))
            except (BrokenPipeError, ConnectionResetError):
                return
            except (tag_compile.TagError, ValueError, OSError, KeyError) as exc:
                return self.fail(HTTPStatus.BAD_REQUEST, str(exc))
            self.fail(HTTPStatus.NOT_FOUND, "not found")

        def static(self, name):
            path = (STATIC / name).resolve()
            if path.parent != STATIC.resolve() or not path.is_file():
                return self.fail(HTTPStatus.NOT_FOUND, "not found")
            body = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", (mimetypes.guess_type(path.name)[0] or "text/plain") + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def video(self, match_id, video_id):
            manifest = json.loads((app.paths(match_id)["published"] / "manifest.json").read_text(encoding="utf-8"))
            path = find_videos(manifest, match_id).get(video_id)
            if path is None:
                return self.fail(HTTPStatus.NOT_FOUND, "video file not found locally")
            size = path.stat().st_size
            start, end = 0, size - 1
            rng = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
            if rng and (rng[1] or rng[2]):
                if rng[1]:
                    start = int(rng[1])
                    end = min(int(rng[2]), size - 1) if rng[2] else size - 1
                else:
                    start = max(0, size - int(rng[2]))
                if start > end or start >= size:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(HTTPStatus.PARTIAL_CONTENT)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            try:
                with path.open("rb") as fh:
                    fh.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = fh.read(min(CHUNK, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the player seeks by dropping connections

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--season", default="2026-27")
    args = ap.parse_args(argv)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(Tagger(REPO, args.season)))
    except OSError as exc:
        print(f"Cannot listen on 127.0.0.1:{args.port} ({exc.strerror}). Another tagger may already be "
              f"running there: open http://127.0.0.1:{args.port}/ or pass --port.", file=sys.stderr)
        return 1
    print(f"HS11 tagger on http://127.0.0.1:{args.port}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
