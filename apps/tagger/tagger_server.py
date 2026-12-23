#!/usr/bin/env python3
"""Video tagging server (see docs/video-tagger.md).

Serves the tagging page, plays each match from its unlisted YouTube upload
(or streams the private file from recordings/video/ with HTTP Range support),
and appends tag events to recordings/work/<id>/tagging/tags.jsonl.

By default it listens on 127.0.0.1 without a login. To host it (Docker behind
a Cloudflare tunnel), set TAGGER_USER and TAGGER_PASSWORD: every request then
needs that one shared login, and the server refuses to listen on any other
address without it.

Usage:
  python3 apps/tagger/tagger_server.py [--host 127.0.0.1] [--port 8765] [--season 2026-27]
  open http://127.0.0.1:8765/

Environment: TAGGER_HOST, TAGGER_PORT, TAGGER_USER, TAGGER_PASSWORD,
TAGGER_VIDEO_DIR, TAGGER_ORIGIN (public https origin, for the POST origin
check), TAGGER_TRUST_CF=1 (take the client address from CF-Connecting-IP).
Publishing from the page (a pull request per match) needs GITHUB_TOKEN,
GITHUB_REPO (owner/name) and TAGGER_PUBLISH_DIR (a writable folder for its
working clone); see tagger_publish.py. TAGGER_DATA_DIR (a writable folder)
adds "Pull from GitHub" on the match list: it fetches the latest match data
from GitHub without a redeploy; see tagger_update.py.
"""
import argparse
import base64
import csv
import datetime as dt
import hmac
import ipaddress
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path[:0] = [str(HERE), str(REPO / "scripts")]  # scripts: the compile step shared with the analysis tools

import tag_compile  # noqa: E402
import tagger_publish  # noqa: E402
import tagger_update  # noqa: E402

DEFAULT_GITHUB_REPO = "glamcoder/heren11-analytics"
STATIC = HERE / "static"
VIDEO_DIR = Path(os.environ.get("TAGGER_VIDEO_DIR") or REPO / "recordings/video")
MATCH_ID = re.compile(r"^\d{5,9}$")
VIDEO_EXT = {".mp4", ".m4v", ".mov", ".webm"}
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
MAX_BODY = 64 * 1024
CHUNK = 1 << 20
_lock = threading.Lock()
_durations = {}


def probe_duration(path):
    key = (str(path), path.stat().st_mtime)
    if key not in _durations:
        try:
            out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                  "-of", "default=nw=1:nk=1", str(path)],
                                 capture_output=True, text=True, check=False)
            _durations[key] = float(out.stdout.strip())
        except (OSError, ValueError):  # no ffprobe, or not a readable video
            _durations[key] = None
    return _durations[key]


def video_config(repo, match_id):
    """Optional recordings/work/<id>/tagging/videos.json, keyed by video_id.

    A value is a file path ("part1": "match.mp4", relative to the video
    folder or absolute) or an object {"file": ..., "youtube": <url or id>,
    "offset": <seconds>}, where YouTube time = recording time + offset.
    """
    path = Path(repo) / "recordings/work" / match_id / "tagging/videos.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: ({"file": v} if isinstance(v, str) else v) for k, v in data.items() if isinstance(v, (str, dict))}


def youtube_id(value):
    """The 11-character video id of a YouTube URL (watch, youtu.be, embed, live) or bare id."""
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    if YT_ID.match(value):
        return value
    u = urlparse(value)
    host = (u.hostname or "").lower()
    segs = [x for x in u.path.split("/") if x]
    cand = None
    if host == "youtu.be" and segs:
        cand = segs[0]
    elif host == "youtube.com" or host.endswith(".youtube.com") or host.endswith("youtube-nocookie.com"):
        cand = (parse_qs(u.query).get("v") or [None])[0]
        if cand is None and len(segs) >= 2 and segs[0] in ("embed", "live", "shorts", "v"):
            cand = segs[1]
    return cand if cand and YT_ID.match(cand) else None


def _youtube_sets(entry):
    """Per-set overrides of one part: {"3": {"offset": x}} or {"3": {"skip": true}}."""
    out = {}
    raw = entry.get("sets") if isinstance(entry.get("sets"), dict) else {}
    for k, v in raw.items():
        if not (isinstance(k, str) and k.isdigit() and 1 <= int(k) <= 5 and isinstance(v, dict)):
            continue
        if v.get("skip") is True:
            out[k] = {"skip": True}
        elif type(v.get("offset")) in (int, float):
            out[k] = {"offset": float(v["offset"])}
    return out


def find_youtube(manifest, config):
    """Map video_id -> {"id", "offset", "aligned", "sets"}.

    A videos.json entry with "youtube" wins. Every other part gets the manifest's
    youtube_url with offset 0, unaligned: one upload often covers several parts,
    each at its own offset, so the page asks for each part to be aligned (A).
    "sets" holds per-set offsets (an upload with cut sets needs one per set) and
    sets missing from the upload ("skip"); other sets use the part offset.
    """
    out = {}
    default = youtube_id(manifest.get("youtube_url"))
    for v in manifest["videos"]:
        entry = config.get(v["video_id"], {})
        if "youtube" in entry:
            vid = youtube_id(entry["youtube"])
            off = entry.get("offset", 0)
            if vid and type(off) in (int, float):
                out[v["video_id"]] = {"id": vid, "offset": float(off), "aligned": "offset" in entry,
                                      "sets": _youtube_sets(entry)}
        elif default:
            out[v["video_id"]] = {"id": default, "offset": 0.0, "aligned": False, "sets": {}}
    return out


def find_videos(manifest, match_id, config=None, repo=REPO):
    """Map video_id -> local file: the videos.json path when given, otherwise
    the one file in the video folder whose duration matches (+-1 s)."""
    config = video_config(repo, match_id) if config is None else config
    found, want = {}, []
    for v in manifest["videos"]:
        file = config.get(v["video_id"], {}).get("file")
        if file:
            p = Path(file) if Path(file).is_absolute() else VIDEO_DIR / file
            if p.is_file():
                found[v["video_id"]] = p
        else:
            want.append(v)
    if want and VIDEO_DIR.is_dir():
        files = [p for p in VIDEO_DIR.glob("*") if p.suffix.lower() in VIDEO_EXT]
        for v in want:
            dur = float(v["duration_seconds"])
            hits = [p for p in files if (d := probe_duration(p)) is not None and abs(d - dur) <= 1.0]
            if len(hits) == 1:
                found[v["video_id"]] = hits[0]
    return found


class Auth:
    """One shared HTTP Basic login, with a lockout per client after repeated failures."""
    MAX_FAILS, WINDOW, LOCKOUT = 10, 600, 900

    def __init__(self, user=None, password=None):
        self.expected = f"{user}:{password}".encode("utf-8") if user and password else None
        self._fails, self._locked = {}, {}
        self._lock = threading.Lock()

    @property
    def enabled(self):
        return self.expected is not None

    def check(self, header, client, now=None):
        """Return "ok", "missing", "denied" or "locked"."""
        if not self.enabled:
            return "ok"
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._locked.get(client, 0) > now:
                return "locked"
            if not header:
                return "missing"
            scheme, _, token = header.partition(" ")
            try:
                given = base64.b64decode(token.strip(), validate=True)
            except ValueError:
                given = b""
            if scheme.lower() == "basic" and hmac.compare_digest(given, self.expected):
                self._fails.pop(client, None)
                return "ok"
            fails = [t for t in self._fails.get(client, []) if now - t < self.WINDOW] + [now]
            self._fails[client] = fails
            if len(fails) >= self.MAX_FAILS:
                self._locked[client] = now + self.LOCKOUT
                self._fails.pop(client, None)
            if len(self._fails) > 10000:  # keep memory bounded under a spray of clients
                self._fails = {k: v for k, v in self._fails.items() if now - v[-1] < self.WINDOW}
                self._locked = {k: v for k, v in self._locked.items() if v > now}
            return "denied"


def same_origin(headers, allowed=()):
    """CSRF guard for POSTs: JSON body only, and no cross-site browser request."""
    if headers.get_content_type() != "application/json":
        return False
    if headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
        return False
    origin = headers.get("Origin")
    if origin is None:
        return True
    u = urlparse(origin)
    hosts = {h for h in (headers.get("Host"), headers.get("X-Forwarded-Host")) if h}
    return u.netloc in hosts or origin.rstrip("/") in allowed


class Tagger:
    def __init__(self, repo, season, auth=None, origins=(), trust_cf=False, publisher=None, updater=None):
        # repo: the deployed code, and recordings/work (tags). Published match data comes
        # from data(): the latest pulled snapshot when there is a newer one (tagger_update).
        self.repo, self.season = Path(repo), season
        self.publisher, self.updater = publisher, updater
        self.auth = auth or Auth()
        self.origins = tuple(o.rstrip("/") for o in origins if o)
        self.trust_cf = trust_cf
        self._compile_locks = {}

    def data(self):
        root = self.updater.current()[0] if self.updater else None
        return root or self.repo

    def paths(self, match_id, data=None):
        return tag_compile.paths(data or self.data(), self.season, match_id, self.repo / "recordings/work")

    def matches(self):
        data = self.data()
        roots = (data / "recordings/matches" / self.season, data / "data" / self.season / "matches")
        matches = {d.name: d for root in roots if root.is_dir() for d in root.iterdir()
                   if (d / "manifest.json").is_file()}
        out = []
        for d in sorted(matches.values()):
            if not (d / "manifest.json").is_file() or not MATCH_ID.match(d.name):
                continue
            m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
            n_rows = len(self._rows(d))
            paths = self.paths(d.name, data)
            state = tag_compile.load_state(paths["tagging"] / "tags.jsonl")
            ai, _ = self.ai_state(paths["ai"], None)
            open_keys = [f"{r['set']}:{r['rally']}" for r in self._rows(d) if f"{r['set']}:{r['rally']}" not in state["rallies"]]
            ai_high = sum(ai["rallies"].get(k, {}).get("confidence") == "high" for k in open_keys)
            ai_low = sum(ai["rallies"].get(k, {}).get("confidence") == "low" for k in open_keys)
            config = video_config(self.repo, d.name)
            out.append({"match_id": d.name, "date": m["match_date"], "opponent": m["opponent"],
                        "sets": m["official_set_scores"], "logged_rallies": n_rows,
                        "expected_rallies": sum(sum(s) for s in m["official_set_scores"]),
                        "tagged": len(state["rallies"]), "lineups": len(state["lineups"]),
                        "ai_high": ai_high, "ai_low": ai_low, "todo": len(open_keys) - ai_high - ai_low,
                        "has_ai": paths["ai"].is_file(),
                        "videos_found": len(find_videos(m, d.name, config, self.repo)),
                        "youtube": len(find_youtube(m, config)), "videos": len(m["videos"])})
        return sorted(out, key=lambda m: m["date"], reverse=True)

    @staticmethod
    def _rows(published):
        with (Path(published) / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    @staticmethod
    def ai_state(path, roster):
        """AI pre-tags, or empty with the reason when the file is invalid (the page still works)."""
        try:
            return tag_compile.load_ai_state(path, roster), None
        except tag_compile.TagError as exc:
            return {"rallies": {}, "lineups": {}}, str(exc)

    def match(self, match_id):
        data = self.data()
        p = self.paths(match_id, data)
        manifest = json.loads((p["published"] / "manifest.json").read_text(encoding="utf-8"))
        with (p["published"] / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        existing = {}
        pa = p["evidence"] / "player-actions.json"
        if pa.is_file():
            for r in json.loads(pa.read_text(encoding="utf-8"))["rallies"]:
                existing[f"{r['set']}:{r['rally']}"] = len(r["actions"])
        config = video_config(self.repo, match_id)
        found = find_videos(manifest, match_id, config, self.repo)
        youtube = find_youtube(manifest, config)
        keep = ("set", "rally", "video_id", "t_serve", "t_end", "score_us_before", "score_them_before",
                "score_us_after", "score_them_after", "serving", "winner", "outcome", "actor",
                "visibility", "t_score_change", "timing_confidence")
        roster = tag_compile.load_roster(data, self.season, match_id)
        sheet, sheet_error = tag_compile.load_sheet(p["sheet"], match_id, roster, rows)
        return {
            "match_id": match_id, "season": self.season, "date": manifest["match_date"],
            "opponent": manifest["opponent"], "sets": manifest["official_set_scores"],
            "roster": roster, "sheet": sheet, "sheet_error": sheet_error,
            "videos": [{"video_id": v["video_id"], "duration": v["duration_seconds"],
                        "available": v["video_id"] in found, "youtube": youtube.get(v["video_id"])}
                       for v in manifest["videos"]],
            "rows": [{k: r[k] for k in keep} for r in rows],
            "existing_actions": existing,
            "state": tag_compile.load_state(p["tagging"] / "tags.jsonl"),
            **dict(zip(("ai", "ai_error"), self.ai_state(p["ai"], roster))),
        }

    def append(self, match_id, event):
        tag_compile.validate_event(event)
        # Microseconds, so saves from two machines rarely tie when their logs are merged.
        event = dict(event, at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds"))
        log = self.paths(match_id)["tagging"] / "tags.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        with _lock, log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")

    def set_youtube_offset(self, match_id, body):
        """Save YouTube timing for one video part in videos.json (other entries kept).

        YouTube time = recording time + offset. Body: video_id, and either
        - offset: the part's offset; or
        - set + offset: that set's offset (also the part's, if the part has none yet);
        - set + skip: true/false: the set is (not) in the upload; false also drops
          the set's own offset, so the set falls back to the part's.
        """
        video_id, offset, set_no, skip = body.get("video_id"), body.get("offset"), body.get("set"), body.get("skip")
        need = tag_compile.need
        need(isinstance(video_id, str), "needs video_id")
        need(set_no is None or (type(set_no) is int and 1 <= set_no <= 5), "set must be 1..5")
        need(skip is None or (type(skip) is bool and set_no is not None), "skip needs a set and true/false")
        need(offset is None or (type(offset) in (int, float) and -86400 < offset < 86400), "offset must be seconds")
        need((offset is None) != (skip is None), "give either an offset or skip")
        by = body.get("by") if isinstance(body.get("by"), str) and body.get("by") else None
        if by:
            tag_compile.validate_event({"type": "remove", "id": "x", "by": by})
        p = self.paths(match_id)
        manifest = json.loads((p["published"] / "manifest.json").read_text(encoding="utf-8"))
        path = p["tagging"] / "videos.json"
        with _lock:
            config = video_config(self.repo, match_id)
            current = find_youtube(manifest, config).get(video_id)
            need(current is not None, f"{video_id} has no YouTube video to align")
            raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            entry = raw.get(video_id)
            entry = {"file": entry} if isinstance(entry, str) else dict(entry or {})
            entry["youtube"] = current["id"]
            if set_no is None:
                entry["offset"] = round(float(offset), 2)
            else:
                sets = dict(entry.get("sets") or {})
                if skip is True:
                    sets[str(set_no)] = {"skip": True}
                elif skip is False:
                    sets.pop(str(set_no), None)
                else:
                    sets[str(set_no)] = {"offset": round(float(offset), 2)}
                    entry.setdefault("offset", round(float(offset), 2))
                entry["sets"] = sets
            if by:
                entry["aligned_by"] = by
            raw[video_id] = entry
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(path)
            mapped = find_youtube(manifest, video_config(self.repo, match_id))[video_id]
        return {"video_id": video_id, "youtube": mapped}

    def compile(self, match_id):
        # One build-and-validate at a time per match: a second compile would delete the candidate in use.
        with _lock:
            lock = self._compile_locks.setdefault(match_id, threading.Lock())
        with lock:
            return self._compile(match_id)

    def _compile(self, match_id):
        data = self.data()  # validate against the same data the tags were compiled on
        cand, report = tag_compile.build_candidate(data, self.season, match_id, self.repo / "recordings/work")
        helper = data / ".agents/skills/volleyball-match-analysis/scripts/export_helper.py"
        r = subprocess.run([sys.executable, str(helper), "validate", str(cand)], cwd=data,
                           capture_output=True, text=True, check=False)
        validation = None
        try:
            validation = json.loads(r.stdout) if r.stdout.strip() else None
        except ValueError:
            pass
        return {"candidate": str(cand.relative_to(self.repo)), "report": report,
                "valid": r.returncode in (0, 3) and validation is not None,
                "validation": validation, "error": r.stderr.strip()[-2000:] or None}


CSP = ("default-src 'self'; script-src 'self' https://www.youtube.com https://s.ytimg.com; "
       "frame-src https://www.youtube-nocookie.com https://www.youtube.com; img-src 'self' data: https://i.ytimg.com; "
       "style-src 'self'; media-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
       "frame-ancestors 'none'; form-action 'self'")


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "HS11Tagger/1"
        sys_version = ""

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            # YouTube embeds need the page origin as referrer; nothing more is sent.
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Content-Security-Policy", CSP)
            super().end_headers()

        def client(self):
            if app.trust_cf and self.headers.get("CF-Connecting-IP"):
                return self.headers["CF-Connecting-IP"].strip()
            return self.client_address[0]

        def authorized(self):
            verdict = app.auth.check(self.headers.get("Authorization"), self.client())
            if verdict == "ok":
                return True
            if verdict == "locked":
                sys.stderr.write(f"login locked for {self.client()}\n")
                self.send_response(HTTPStatus.TOO_MANY_REQUESTS)
                self.send_header("Retry-After", str(Auth.LOCKOUT))
            else:
                if verdict == "denied":
                    sys.stderr.write(f"login failed from {self.client()}\n")
                self.send_response(HTTPStatus.UNAUTHORIZED)
                self.send_header("WWW-Authenticate", 'Basic realm="HS11 tagger", charset="UTF-8"')
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return False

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
            if not self.authorized():
                return
            p = self.parts()
            try:
                if not p:
                    return self.static("index.html")
                if p[0] == "static" and len(p) == 2:
                    return self.static(p[1])
                if p == ["api", "config"]:
                    return self.send_json({"hosted": app.auth.enabled, "publish": app.publisher is not None,
                                           "update": app.updater is not None})
                if p == ["api", "update"]:
                    if app.updater is None:
                        return self.fail(HTTPStatus.NOT_FOUND, "pulling from GitHub is not set up")
                    return self.send_json(app.updater.status())
                if len(p) == 4 and p[:2] == ["api", "match"] and MATCH_ID.match(p[2]) and p[3] == "publish":
                    if app.publisher is None:
                        return self.fail(HTTPStatus.NOT_FOUND, "publishing is not set up")
                    return self.send_json(app.publisher.status(p[2]))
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
            if not self.authorized():
                return
            if not same_origin(self.headers, app.origins):
                return self.fail(HTTPStatus.FORBIDDEN, "cross-site or non-JSON request refused")
            p = self.parts()
            if p != ["api", "update"] and (len(p) != 4 or p[:2] != ["api", "match"] or not MATCH_ID.match(p[2])):
                return self.fail(HTTPStatus.NOT_FOUND, "not found")
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self.fail(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "body too large")
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if p == ["api", "update"]:
                    if app.updater is None:
                        return self.fail(HTTPStatus.NOT_FOUND, "pulling from GitHub is not set up")
                    by = body.get("by") if isinstance(body, dict) and isinstance(body.get("by"), str) else None
                    try:
                        return self.send_json(app.updater.start(by), HTTPStatus.ACCEPTED)
                    except tagger_update.UpdateError as exc:
                        return self.fail(HTTPStatus.CONFLICT, str(exc))
                if p[3] == "event":
                    app.append(p[2], body)
                    return self.send_json({"ok": True})
                if p[3] == "compile":
                    return self.send_json(app.compile(p[2]))
                if p[3] == "youtube-offset":
                    return self.send_json(app.set_youtube_offset(p[2], body))
                if p[3] == "publish":
                    if app.publisher is None:
                        return self.fail(HTTPStatus.NOT_FOUND, "publishing is not set up")
                    try:
                        by = body.get("by") if isinstance(body.get("by"), str) else None
                        return self.send_json(app.publisher.start(p[2], by), HTTPStatus.ACCEPTED)
                    except tagger_publish.PublishError as exc:
                        return self.fail(HTTPStatus.CONFLICT, str(exc))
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
            path = find_videos(manifest, match_id, None, app.repo).get(video_id)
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


def is_loopback(host):
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def main(argv=None, env=os.environ):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=env.get("TAGGER_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(env.get("TAGGER_PORT", 8765)))
    ap.add_argument("--season", default=env.get("TAGGER_SEASON", "2026-27"))
    args = ap.parse_args(argv)
    user, password = env.get("TAGGER_USER", ""), env.get("TAGGER_PASSWORD", "")
    if bool(user) != bool(password):
        print("Set both TAGGER_USER and TAGGER_PASSWORD, or neither.", file=sys.stderr)
        return 2
    if not is_loopback(args.host) and not password:
        print(f"Refusing to listen on {args.host} without a login: set TAGGER_USER and TAGGER_PASSWORD.",
              file=sys.stderr)
        return 2
    if password and len(password) < 12:
        print("TAGGER_PASSWORD must be at least 12 characters.", file=sys.stderr)
        return 2
    publisher = None
    if env.get("GITHUB_TOKEN"):
        if not (env.get("GITHUB_REPO") and env.get("TAGGER_PUBLISH_DIR")):
            print("GITHUB_TOKEN is set: also set GITHUB_REPO and TAGGER_PUBLISH_DIR.", file=sys.stderr)
            return 2
        if not password:
            print("Publishing needs the login: set TAGGER_USER and TAGGER_PASSWORD.", file=sys.stderr)
            return 2
        publisher = tagger_publish.Publisher(REPO, args.season, env["GITHUB_TOKEN"], env["GITHUB_REPO"],
                                             env["TAGGER_PUBLISH_DIR"], base=env.get("GITHUB_BASE", "main"),
                                             remote_url=env.get("TAGGER_PUBLISH_REMOTE") or None)
    updater = None
    if env.get("TAGGER_DATA_DIR"):
        if not password:
            print("Pulling from GitHub needs the login: set TAGGER_USER and TAGGER_PASSWORD.", file=sys.stderr)
            return 2
        updater = tagger_update.Updater(env["TAGGER_DATA_DIR"], env.get("GITHUB_REPO") or DEFAULT_GITHUB_REPO,
                                        token=env.get("GITHUB_TOKEN") or None, base=env.get("GITHUB_BASE", "main"),
                                        remote_url=env.get("TAGGER_PUBLISH_REMOTE") or None, fallback=REPO)
    app = Tagger(REPO, args.season, Auth(user, password),
                 origins=env.get("TAGGER_ORIGIN", "").split(","), trust_cf=env.get("TAGGER_TRUST_CF") == "1",
                 publisher=publisher, updater=updater)
    try:
        server = ThreadingHTTPServer((args.host, args.port), make_handler(app))
    except OSError as exc:
        print(f"Cannot listen on {args.host}:{args.port} ({exc.strerror}). Another tagger may already be "
              f"running there: open http://{args.host}:{args.port}/ or pass --port.", file=sys.stderr)
        return 1
    print(f"HS11 tagger on http://{args.host}:{args.port}/  login {'on' if password else 'off'}"
          f"  publishing {'on' if publisher else 'off'}  pull {'on' if updater else 'off'}  (Ctrl+C to stop)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
