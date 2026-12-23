#!/usr/bin/env python3
"""HS11 roster app: set the match roster in Nevobo's DWF from one page. See docs/roster-app.md.

Everyone signs in with their own Nevobo account. The password is passed to Nevobo once and
never stored or logged; the resulting DWF session lives in memory only.

Settings (environment):
  ROSTER_HOST, ROSTER_PORT   where to listen (default 127.0.0.1:8766)
  ROSTER_ORIGIN              public https address; required to listen on anything but loopback
  ROSTER_WRITERS             who may save: empty = nobody (read-only), comma-separated
                             relatienummers, or * for everyone who can sign in
  ROSTER_ALLOWED_USERS       DWF account numbers that may sign in besides the HS11 team list
  ROSTER_TRUST_CF=1          take the client address from CF-Connecting-IP
  ROSTER_DWF_URL             a fake DWF on this computer (loopback only), for development and tests
"""
from __future__ import annotations

import datetime as dt
import hashlib
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from apps.roster import dwf, rules  # noqa: E402

TEAM, CLUB = "clk5c5a-hs-11", "CLK5C5A"
STATIC = Path(__file__).resolve().parent / "static"
MATCH_ID = re.compile(r"[0-9a-fA-F-]{36}")
MAX_BODY = 64 * 1024
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
       "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
mimetypes.add_type("font/woff2", ".woff2")


class Refused(Exception):
    def __init__(self, status: HTTPStatus, message: str, **extra) -> None:
        super().__init__(message)
        self.status, self.body = status, {"error": message, **extra}


class Throttle:
    """Slow down password guessing, and keep Nevobo from locking a teammate's account."""
    WINDOW, LIMITS = 900, {"user": 5, "client": 15}

    def __init__(self) -> None:
        self._fails: dict[tuple, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: tuple, now: float) -> list[float]:
        return [t for t in self._fails.get(key, []) if now - t < self.WINDOW]

    def take(self, user: str, client: str) -> None:
        """Count an attempt up front, so parallel guesses can't slip through."""
        now, keys = time.monotonic(), (("user", user), ("client", client))
        with self._lock:
            if len(self._fails) > 5000:
                self._fails = {k: v for k, v in self._fails.items() if now - v[-1] < self.WINDOW}
            if any(len(self._recent(k, now)) >= self.LIMITS[k[0]] for k in keys):
                raise Refused(HTTPStatus.TOO_MANY_REQUESTS, "Too many sign-in attempts. Wait 15 minutes.")
            for k in keys:
                self._fails[k] = self._recent(k, now) + [now]

    def give_back(self, user: str, client: str) -> None:
        """The attempt wasn't a wrong password."""
        with self._lock:
            for k in (("user", user), ("client", client)):
                left = self._fails.get(k, [])[:-1]
                if left:
                    self._fails[k] = left
                else:
                    self._fails.pop(k, None)


class Session:
    def __init__(self, client: dwf.Client, name: str, user: str, relation: str) -> None:
        self.client, self.name, self.relation = client, name, relation
        self.account = hashlib.sha256(user.encode()).hexdigest()[:12]  # lets the page tell two people apart
        self.found: dict[str, dict] = {}  # people from searches, needed to add them
        self.used = time.monotonic()


def _words(*names) -> frozenset:
    text = unicodedata.normalize("NFKD", " ".join(n or "" for n in names)).casefold()
    return frozenset("".join(c for c in text if not unicodedata.combining(c)).replace("-", " ").split())


def relation_of(me: dict, team: dict) -> str:
    """The relatienummer of this account's person on the HS11 list, or "" if it isn't exactly one of them.

    DWF's person ids are relatienummers, but signing in only gives an account number, a name and
    clubs. So the person is found by full name within the club.
    """
    if CLUB not in {str(c).upper() for c in me.get("clubs") or []}:
        return ""
    people = [e["person"] for e in team["players"] + team["teamOfficials"]]
    mine = _words(me.get("givenName"), me.get("familyName"))
    found = {p["id"] for p in people if len(mine) > 1 and _words(p.get("first"), p.get("last")) == mine}
    return found.pop() if len(found) == 1 else ""


class App:
    IDLE, MAX_SESSIONS = 12 * 3600, 200

    def __init__(self, dwf_url=dwf.DWF_URL, login_url=dwf.LOGIN_URL, writers="", allowed="", origin="",
                 trust_cf=False) -> None:
        self.dwf_url, self.login_url = dwf_url, login_url
        self.writers = {w.strip().upper() for w in writers.split(",") if w.strip()}  # relatienummers, or *
        self.allowed = {w.strip() for w in allowed.split(",") if w.strip()}  # DWF account numbers
        self.origin, self.trust_cf = origin.rstrip("/"), trust_cf
        self.cookie = "__Host-roster" if self.origin.startswith("https://") else "roster"
        self.throttle = Throttle()
        self._sessions: dict[str, Session] = {}
        self._lock, self._save_lock = threading.Lock(), threading.Lock()

    # ---------- sessions ----------

    def sign_in(self, username, password, client_ip: str) -> str:
        if not (isinstance(username, str) and isinstance(password, str) and username.strip() and password):
            raise Refused(HTTPStatus.BAD_REQUEST, "Enter your Nevobo username and password.")
        if len(username) > 200 or len(password) > 500:
            raise Refused(HTTPStatus.BAD_REQUEST, "That username or password is too long.")
        username = username.strip()
        user = username.casefold()
        self.throttle.take(user, client_ip)
        client = dwf.Client(self.dwf_url, self.login_url)  # read-only until we know who this is
        try:
            client.login(username, password)
        except dwf.BadLogin as exc:
            raise Refused(HTTPStatus.FORBIDDEN, f"{exc} If your account asks for a code as well, "
                          "use DWF itself for now.") from None
        except dwf.DwfError:
            self.throttle.give_back(user, client_ip)
            raise
        self.throttle.give_back(user, client_ip)
        me = client.whoami()
        account, relation = str(me.get("userId") or ""), relation_of(me, client.defaults(TEAM))
        if not relation and account not in self.allowed:
            raise Refused(HTTPStatus.FORBIDDEN, "You're signed in at Nevobo, but we can't find you on the HS 11 list. "
                          f"Ask the captain to add you. Your DWF account number is {account or 'unknown'}.")
        client.writes = "*" in self.writers or relation.upper() in self.writers
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._drop_old()
            while len(self._sessions) >= self.MAX_SESSIONS:
                self._sessions.pop(min(self._sessions, key=lambda t: self._sessions[t].used))
            self._sessions[token] = Session(client, me.get("givenName") or "", user, relation)
        return token

    def _drop_old(self) -> None:
        now = time.monotonic()
        for t in [t for t, s in self._sessions.items() if now - s.used > self.IDLE]:
            del self._sessions[t]

    def session(self, token: str | None) -> Session:
        with self._lock:
            self._drop_old()
            found = self._sessions.get(token or "")
            if found is None:
                raise Refused(HTTPStatus.UNAUTHORIZED, "Sign in to continue.")
            found.used = time.monotonic()
            return found

    def sign_out(self, token: str | None) -> None:
        with self._lock:
            self._sessions.pop(token or "", None)

    # ---------- reading ----------

    def _match(self, m: dict) -> dict:
        teams = m.get("teams") or []
        i = next((i for i, t in enumerate(teams) if t["id"] == TEAM), None)
        if i is None or len(teams) != 2:
            raise dwf.DwfError("This isn't an HS 11 match.")
        team, wait = teams[i], (m.get("isEditableIn") or {}).get("teams") or []
        place = m.get("location") or {}
        started = any(not s.get("isDemo") for s in m.get("scoresheets") or [])
        # A roster that is there counts as filled, whatever the flag says: it must never be replaced unseen.
        filled = bool(team.get("teamLoaded") or team["players"] or team["teamOfficials"])
        ready = len(wait) == 2 and isinstance(wait[i], (int, float)) and wait[i] <= 0
        return {"id": m["id"], "code": m.get("reference"), "start": m["timestamp"], "home": i == 0,
                "opponent": teams[1 - i]["name"], "place": ", ".join(filter(None, (place.get("name"), place.get("city")))),
                "filled": filled, "open": m.get("status") == "PLANNED" and not started and ready,
                "squads": sorted(rules.squads_of(m)), "team": rules.public_team(team),
                "url": f"{dwf.DWF_URL}/matches/{m['id']}"}

    def _safe_match(self, s: Session, ref: dict) -> dict:
        """One match for the list. One that can't be read is listed as such and doesn't break the others."""
        try:
            return self._match(s.client.match(ref["id"]))
        except dwf.SessionExpired:
            raise
        except (dwf.DwfError, KeyError, TypeError, ValueError, AttributeError) as exc:
            sys.stderr.write(f"one match could not be read: {type(exc).__name__}\n")
            teams = ref.get("teams") or []
            other = next((t.get("name") for t in teams if t.get("id") != TEAM), None)
            return {"id": ref["id"], "code": ref.get("reference"), "start": ref["timestamp"], "broken": True,
                    "home": bool(teams) and teams[0].get("id") == TEAM, "opponent": other or "Opponent unknown",
                    "place": "", "filled": False, "open": False, "squads": [],
                    "team": rules.public_team({"players": [], "teamOfficials": []}),
                    "url": f"{dwf.DWF_URL}/matches/{ref['id']}"}

    @staticmethod
    def _upcoming(ref: dict) -> bool:
        try:
            start = dt.datetime.fromisoformat(ref["timestamp"].replace("Z", "+00:00"))
        except (KeyError, AttributeError, ValueError):
            return False
        return ref.get("status") != "FINISHED" and start > dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)

    def state(self, s: Session) -> dict:
        refs = [m for m in s.client.matches(TEAM) if self._upcoming(m)]
        with ThreadPoolExecutor(4) as pool:
            defaults = pool.submit(s.client.defaults, TEAM)
            matches = list(pool.map(lambda m: self._safe_match(s, m), refs))
            team = defaults.result()
        if refs and all(m.get("broken") for m in matches):
            raise dwf.DwfError("DWF's matches can't be read right now. Try again in a minute, or use DWF itself.")
        return {"user": s.name, "account": s.account, "relation": s.relation, "canSave": s.client.writes,
                "matches": sorted(matches, key=lambda m: m["start"]),
                "defaults": self._defaults(team)}

    @staticmethod
    def _defaults(team: dict) -> dict:
        return {"open": bool(team.get("isCompositionEditable")), "team": rules.public_team(team)}

    def search(self, s: Session, body: dict) -> dict:
        text, match_id = body.get("q"), body.get("match")
        if not isinstance(text, str) or not 3 <= len(text.strip()) <= 60:
            raise Refused(HTTPStatus.BAD_REQUEST, "Type at least 3 letters.")
        if match_id is not None and not (isinstance(match_id, str) and MATCH_ID.fullmatch(match_id)):
            raise Refused(HTTPStatus.BAD_REQUEST, "Unknown match.")
        people = s.client.people(text.strip(), TEAM, match_id)[:20]
        if len(s.found) > 500:
            s.found.clear()
        s.found.update({p["id"]: p for p in people})
        return {"people": [{"person": p["id"], "first": p.get("first") or p.get("name"), "last": p.get("last") or ""}
                           for p in people]}

    # ---------- saving ----------

    @staticmethod
    def _run(s: Session, steps: list[dict]) -> None:
        """Send the steps in order. What really happened is read back afterwards, so refusals are not fatal."""
        for step in steps:
            try:
                s.client.mutate(step["mutation"], step["variables"])
            except (dwf.Unreachable, dwf.SessionExpired):
                return  # no point in sending the rest
            except dwf.ReadOnly:
                raise
            except dwf.DwfError as exc:
                sys.stderr.write(f"DWF refused {step['mutation']}: {type(exc).__name__}\n")

    @staticmethod
    def _confirm(read, steps, plan):
        """Read DWF back. A step worked if it isn't needed any more; new differences came from elsewhere."""
        try:
            after = read()
            left = {x["key"] for x in plan(after)}
        except (dwf.DwfError, rules.DraftError):
            raise Refused(HTTPStatus.BAD_GATEWAY, "DWF stopped answering, so we don't know what was saved. "
                          "Reload to see what DWF has now.") from None
        return after, {"results": [{"text": x["text"], "ok": x["key"] not in left} for x in steps],
                       "differs": bool(left - {x["key"] for x in steps})}

    def _people(self, s: Session, *teams: dict) -> dict:
        people = dict(s.found)
        for team in teams:
            for entry in team["players"] + team["teamOfficials"]:
                if entry["person"].get("__typename") != "CustomPerson":
                    people[entry["person"]["id"]] = entry["person"]
        return people

    @staticmethod
    def _may_save(s: Session) -> None:
        if not s.client.writes:
            raise Refused(HTTPStatus.FORBIDDEN, "Saving is off for now. Nothing was sent to DWF.")

    @staticmethod
    def _own(match: dict) -> dict:
        return next(t for t in match["teams"] if t["id"] == TEAM)

    def save_match(self, s: Session, match_id: str, body: dict) -> dict:
        self._may_save(s)
        draft = rules.read_draft(body.get("draft"))
        with self._save_lock:
            before = s.client.match(match_id)
            shown = self._match(before)
            if not shown["open"]:
                raise Refused(HTTPStatus.CONFLICT, "This roster can't be changed here any more. Use DWF.", match=shown)
            if body.get("rev") != shown["team"]["rev"] or body.get("filled") is not shown["filled"]:
                raise Refused(HTTPStatus.CONFLICT, "Someone changed this roster in the meantime. "
                              "Here is the latest; make your change again.", match=shown)
            defaults = s.client.defaults(TEAM)
            if not shown["filled"] and body.get("defaultsRev") != self._defaults(defaults)["team"]["rev"]:
                raise Refused(HTTPStatus.CONFLICT, "The team defaults changed in the meantime. Check the roster "
                              "and save again.", match=shown, defaults=self._defaults(defaults))
            rules.check_draft(draft, rules.squads_of(before))
            people = self._people(s, defaults, self._own(before))
            if not shown["filled"]:
                # DWF's own first step for an empty match. Without it DWF would refill the roster later.
                rules.match_steps(match_id, self._own(before), draft, people)  # fails early on unknown people
                before = self._fill(s, match_id)

            new_coach = draft["coach"] != rules.shown_coach(self._own(before)["teamOfficials"])

            def plan(match):
                return rules.match_steps(match_id, self._own(match), draft, people, one_coach=new_coach)
            steps = plan(before)
            self._run(s, steps)
            after, outcome = self._confirm(lambda: s.client.match(match_id), steps, plan)
        issues = sorted({i["type"] for i in self._own(after).get("issues") or []})
        return {"match": self._match(after), "issues": issues, **outcome}

    def _fill(self, s: Session, match_id: str) -> dict:
        """Let DWF put the defaults on an empty form, and never leave it unclear whether that happened."""
        failed = None
        try:
            s.client.mutate("preparation_loadDefaultTeam", {"teamId": TEAM, "matchId": match_id})
        except dwf.DwfError as exc:
            failed = exc
        try:
            now = s.client.match(match_id)
        except dwf.DwfError:
            raise Refused(HTTPStatus.BAD_GATEWAY, "DWF stopped answering halfway. The match form may now hold the "
                          "full default team, without your changes. Reload and check it.") from None
        if not self._match(now)["filled"]:
            raise failed or dwf.DwfError("DWF didn't fill the match form. Nothing was saved.")
        return now

    def save_defaults(self, s: Session, body: dict) -> dict:
        self._may_save(s)
        draft = rules.read_draft(body.get("draft"))
        with self._save_lock:
            before = s.client.defaults(TEAM)
            shown = self._defaults(before)
            if not shown["open"]:
                raise Refused(HTTPStatus.CONFLICT, "Nevobo doesn't allow changes to the defaults right now.",
                              defaults=shown)
            if body.get("rev") != shown["team"]["rev"]:
                raise Refused(HTTPStatus.CONFLICT, "Someone changed the defaults in the meantime. "
                              "Here is the latest; make your change again.", defaults=shown)
            rules.check_draft(draft)
            people = self._people(s, before)

            new_coach = draft["coach"] != rules.shown_coach(before["teamOfficials"])

            def plan(team):
                return rules.default_steps(team, draft, people, one_coach=new_coach)
            steps = plan(before)
            self._run(s, steps)
            after, outcome = self._confirm(lambda: s.client.defaults(TEAM), steps, plan)
        return {"defaults": self._defaults(after), "issues": [], **outcome}


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "HS11Roster/1", ""
        timeout = 30

        def log_message(self, fmt, *args):
            pass  # requests are not logged; see fail()

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Robots-Tag", "noindex")
            if app.origin.startswith("https://"):
                self.send_header("Strict-Transport-Security", "max-age=31536000")
            super().end_headers()

        def client(self) -> str:
            address = (app.trust_cf and self.headers.get("CF-Connecting-IP", "").strip()) or self.client_address[0]
            try:
                ip = ipaddress.ip_address(address)
            except ValueError:
                return address[:60]
            # One home or phone has a whole IPv6 /64, so count that as one client.
            return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else address

        def token(self) -> str | None:
            try:
                found = SimpleCookie(self.headers.get("Cookie", "")).get(app.cookie)
            except CookieError:
                return None
            return found.value if found else None

        def answer(self, body: bytes, kind: str, status=HTTPStatus.OK, cookie=None, cache="no-store"):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            if cookie is not None:
                secure = "; Secure" if app.cookie.startswith("__Host-") else ""
                age = "" if cookie else "; Max-Age=0"
                self.send_header("Set-Cookie", f"{app.cookie}={cookie}; Path=/; HttpOnly; SameSite=Strict{secure}{age}")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, obj, status=HTTPStatus.OK, cookie=None):
            self.answer(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", status, cookie)

        def guarded(self, action):
            """Run one request and turn every failure into a short answer. Nothing personal is logged."""
            path = urlsplit(self.path).path
            try:
                return action([p for p in path.split("/") if p])
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                self.close_connection = True
                return
            except Refused as exc:
                status, body = exc.status, exc.body
            except rules.DraftError as exc:
                status, body = HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)}
                if isinstance(exc, rules.UnknownPerson):
                    body["unknown"] = exc.person
            except dwf.SessionExpired as exc:
                app.sign_out(self.token())
                status, body = HTTPStatus.UNAUTHORIZED, {"error": str(exc)}
            except dwf.DwfError as exc:
                status, body = HTTPStatus.BAD_GATEWAY, {"error": str(exc)}
            except Exception as exc:  # noqa: BLE001 - the type only: messages could hold names
                sys.stderr.write(f"{self.command} failed: {type(exc).__name__}\n")
                status, body = HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Something went wrong here. Reload the page."}
            sys.stderr.write(f"{self.command} {int(status)}\n")
            self.send_json(body, status)

        def do_GET(self):
            self.guarded(self.get)

        def get(self, p):
            if p == ["healthz"]:
                return self.send_json({"ok": True})
            if p == ["api", "state"]:
                return self.send_json(app.state(app.session(self.token())))
            name = "index.html" if not p else p[1] if len(p) == 2 and p[0] == "static" else ""
            path = STATIC / name
            if not re.fullmatch(r"[a-z0-9-]+\.(html|css|js|svg|woff2)", name) or not path.is_file():
                raise Refused(HTTPStatus.NOT_FOUND, "Not found.")
            kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
            font = name.endswith(".woff2")
            self.answer(path.read_bytes(), kind if font else f"{kind}; charset=utf-8",
                        cache="public, max-age=604800" if font else "no-cache")

        def do_POST(self):
            self.guarded(self.post)

        def body(self) -> dict:
            """The JSON body, if the request comes from our own page."""
            self.close_connection = True  # a refused body is left unread
            site, origin = self.headers.get("Sec-Fetch-Site", "same-origin"), self.headers.get("Origin")
            ours = app.origin or f"http://{self.headers.get('Host')}"
            if (self.headers.get_content_type() != "application/json" or site != "same-origin"
                    or (origin is not None and origin != ours)):
                raise Refused(HTTPStatus.FORBIDDEN, "This request didn't come from the roster page.")
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 < length <= MAX_BODY:
                raise Refused(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "That request is too large or empty.")
            try:
                data = json.loads(self.rfile.read(length))
            except (ValueError, RecursionError):
                data = None
            if not isinstance(data, dict):
                raise Refused(HTTPStatus.BAD_REQUEST, "That request is not valid.")
            return data

        def post(self, p):
            data = self.body()
            if p == ["api", "login"]:
                token = app.sign_in(data.get("username"), data.get("password"), self.client())
                return self.send_json({"ok": True}, cookie=token)
            if p == ["api", "logout"]:
                app.sign_out(self.token())
                return self.send_json({"ok": True}, cookie="")
            session = app.session(self.token())
            if p == ["api", "search"]:
                return self.send_json(app.search(session, data))
            if p == ["api", "defaults"]:
                return self.send_json(app.save_defaults(session, data))
            if len(p) == 3 and p[:2] == ["api", "matches"] and MATCH_ID.fullmatch(p[2]):
                return self.send_json(app.save_match(session, p[2], data))
            raise Refused(HTTPStatus.NOT_FOUND, "Not found.")

    return Handler


def is_loopback(host: str) -> bool:
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def app_from_env(env, host: str) -> App:
    origin, fake = env.get("ROSTER_ORIGIN", "").rstrip("/"), env.get("ROSTER_DWF_URL", "").rstrip("/")
    if not is_loopback(host) and not re.fullmatch(r"https://[A-Za-z0-9.-]+", origin):
        raise SystemExit(f"Refusing to listen on {host}: set ROSTER_ORIGIN to the public https address.")
    if fake and not is_loopback(urlsplit(fake).hostname or ""):
        raise SystemExit("ROSTER_DWF_URL is for a fake DWF on this computer only.")
    for name, shape, what in (("ROSTER_WRITERS", r"\*|[A-Za-z]{3}[0-9][A-Za-z0-9]{3}", "relatienummers (like ABC1D2E)"),
                              ("ROSTER_ALLOWED_USERS", r"[0-9]+", "DWF account numbers")):
        if not all(re.fullmatch(shape, v.strip()) for v in env.get(name, "").split(",") if v.strip()):
            raise SystemExit(f"{name} takes {what} separated by commas, not usernames or emails.")
    return App(fake or dwf.DWF_URL, fake or dwf.LOGIN_URL, writers=env.get("ROSTER_WRITERS", ""),
               allowed=env.get("ROSTER_ALLOWED_USERS", ""), origin=origin, trust_cf=env.get("ROSTER_TRUST_CF") == "1")


def main() -> None:
    host, port = os.environ.get("ROSTER_HOST", "127.0.0.1"), int(os.environ.get("ROSTER_PORT", "8766"))
    app = app_from_env(os.environ, host)
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    saving = "everyone" if "*" in app.writers else f"{len(app.writers)} account(s)" if app.writers else "off"
    print(f"HS11 roster on http://{host}:{port} (saving: {saving}; DWF: {app.dwf_url})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
