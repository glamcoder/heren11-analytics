#!/usr/bin/env python3
"""A small stand-in for DWF, for development and tests. Every name in it is invented.

    python3 apps/roster/fake_dwf.py          # http://127.0.0.1:8767
    ROSTER_DWF_URL=http://127.0.0.1:8767 ROSTER_WRITERS='*' python3 apps/roster/server.py

Sign in as `emil` (on the team), `gast` (not on the team) or `nieuw` (another club), password `volley`.
It copies what we know of DWF's answers. It can't prove that the real DWF accepts our saves.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
import secrets
import sys
import threading
import uuid
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

TEAM, PASSWORD = "clk5c5a-hs-11", "volley"
SQUAD = [("Alex", "de Boer", 1), ("Bram", "Visser", 4), ("Chris", "Mulder", 7), ("Daan", "Smit", 9),
         ("Emil", "Bakker", 10), ("Finn", "Dekker", 12), ("Guus", "van Dijk", 14), ("Hugo", "Peters", 18),
         ("Ivo", "Jansen", 20), ("Jan", "Kok", 105), ("Koen", "Vos", 23), ("Lars", "Bos", 217)]
OTHERS = [("Martin", "de Groot"), ("Milan", "Hendriks"), ("Niels", "Post"), ("Oscar", "Prins"), ("Pim", "Schouten")]
SQUADS = [{"regular": r, "libero": n} for r in range(6, 13) for n in (0, 1, 2) if (r, n) != (12, 1)]
USERS = {"emil": ("Emil", "Bakker", ["CLK5C5A"]), "gast": ("Gast", "Speler", ["CLK5C5A"]),
         "nieuw": ("Emil", "Bakker", ["CKL0000"])}
USER_IDS = {"emil": "1001", "gast": "1002", "nieuw": "1003"}


def person(first: str, last: str) -> dict:
    return {"__typename": "BackendPerson", "id": f"P-{first.lower()}", "first": first, "last": last,
            "name": f"{first} {last}", "picture": "photo", "hash": f"signed-{first.lower()}"}


class Fake:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.people = {p["id"]: p for p in [person(f, n) for f, n, _ in SQUAD] + [person(*o) for o in OTHERS]}
        self.team = {"id": TEAM, "name": "Spaarnestad HS 11", "clubCode": "clk5c5a", "isCompositionEditable": True,
                     "players": [{"person": person(f, n), "number": u, "isLibero": False, "isCaptain": f == "Emil",
                                  "isDefault": True, "isExtra": False} for f, n, u in SQUAD],
                     "teamOfficials": [{"person": person(*OTHERS[0]), "role": "COACH", "isDefault": True}]}
        self.matches = {}
        day = dt.datetime.now(dt.timezone.utc).replace(hour=19, minute=15, second=0, microsecond=0)
        for i, name in enumerate(["Duinrand HS 1", "Kennemer HS 2", "De Meer HS 4", "Waterland HS 3", "Zaanoever HS 6"]):
            self._add_match(i, name, day + dt.timedelta(days=9 + 8 * i))
        self.load(list(self.matches)[1])
        self.tokens, self.sso, self.codes = {}, {}, {}
        self.writes: list[str] = []      # every mutation that arrived, for tests
        self.refuse: set[str] = set()    # mutations to refuse, for tests
        self.down = False

    def _add_match(self, i: int, name: str, start: dt.datetime) -> None:
        mid, home = str(uuid.UUID(int=i + 1)), i % 2 == 1
        ours = {"id": TEAM, "name": self.team["name"], "teamLoaded": False, "players": [], "teamOfficials": []}
        theirs = {"id": f"opp-{i}", "name": name, "teamLoaded": False, "players": [], "teamOfficials": []}
        self.matches[mid] = {"id": mid, "status": "PLANNED", "reference": f"T-{i}",
                             "timestamp": start.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                             "location": {"name": "Sporthal", "city": "Haarlem"}, "configuration": {"playersMax": SQUADS},
                             "isEditableIn": {"teams": [0, 777000] if home else [777000, 0]},
                             "teams": [ours, theirs] if home else [theirs, ours], "scoresheets": []}

    def ours(self, mid: str) -> dict:
        return next(t for t in self.matches[mid]["teams"] if t["id"] == TEAM)

    def load(self, mid: str) -> None:
        t = self.ours(mid)
        t["teamLoaded"] = True
        t["players"] = [{"id": str(uuid.uuid4()), "person": copy.deepcopy(p["person"]), "number": p["number"],
                         "isLibero": p["isLibero"], "isCaptain": p["isCaptain"]}
                        for p in self.team["players"] if p["isDefault"]]
        t["teamOfficials"] = [{"id": str(uuid.uuid4()), "person": copy.deepcopy(o["person"]), "role": o["role"]}
                              for o in self.team["teamOfficials"] if o["isDefault"]]

    def issues(self, team: dict) -> list[dict]:
        if not team["teamLoaded"]:
            return [{"type": "NOT_LOADED"}]
        return [] if sum(p["isCaptain"] for p in team["players"]) == 1 else [{"type": "CAPTAIN_REQUIRED"}]

    def call(self, name: str, v: dict, user: str):
        if name == "whoami":
            first, last, clubs = USERS[user]
            return {"userId": USER_IDS[user], "givenName": first, "familyName": last, "clubs": clubs}
        if name == "lookupMatchesByTeam":
            return list(self.matches.values()) if v["teamId"] == TEAM else []
        if name == "findMatch":
            m = copy.deepcopy(self.matches.get(v["matchId"]))
            for t in m["teams"] if m else []:
                t["issues"] = self.issues(t)
            return m
        if name == "findTeam":
            return self.team
        if name == "lookupPerson":
            return [p for p in self.people.values() if v["query"].casefold() in p["name"].casefold()]
        self.writes.append(name)
        if name in self.refuse:
            raise ValueError("Refused by the fake DWF")
        if name.startswith("default_team_"):
            return self._defaults(name, v)
        return self._prepare(name, v)

    def _signed(self, p: dict) -> dict:
        known = self.people.get(p["id"])
        if not known or p.get("hash") != known["hash"] or p.get("picture") != known["picture"]:
            raise ValueError("Person is not signed")
        return copy.deepcopy(known)

    def _prepare(self, name: str, v: dict):
        t = self.ours(v["matchId"])
        if v["teamId"] != TEAM:
            raise ValueError("Forbidden resource")
        if name == "preparation_loadDefaultTeam":
            self.load(v["matchId"])
            return self.matches[v["matchId"]]
        uuid.UUID(v["deviceId"])
        if name == "preparation_removePlayer":
            t["players"].remove(next(p for p in t["players"] if p["id"] == v["playerId"]))
        elif name == "preparation_removeTeamOfficial":
            t["teamOfficials"].remove(next(o for o in t["teamOfficials"] if o["id"] == v["teamOfficialId"]))
        elif name == "preparation_addBackendPlayer":
            t["players"].append({**v["player"], "person": self._signed(v["player"]["person"])})
        elif name in ("preparation_modifyBackendPlayer", "preparation_modifyCustomPlayer"):
            next(p for p in t["players"] if p["id"] == v["player"]["id"]).update(
                {k: v["player"][k] for k in ("number", "isCaptain", "isLibero")})
        elif name == "preparation_addBackendTeamOfficial":
            t["teamOfficials"].append({**v["teamOfficial"], "person": self._signed(v["teamOfficial"]["person"])})
        elif name == "preparation_modifyBackendTeamOfficial":
            next(o for o in t["teamOfficials"] if o["id"] == v["teamOfficial"]["id"])["role"] = v["teamOfficial"]["role"]
        else:
            raise ValueError(f"Unknown mutation {name}")
        return self.matches[v["matchId"]]

    def _defaults(self, name: str, v: dict):
        entry = {k: v[k] for k in ("number", "isLibero", "isCaptain", "isDefault", "role") if k in v}
        if name == "default_team_add_player":
            self.team["players"].append({**entry, "isExtra": True, "person": self.people[v["personId"]]})
        elif name == "default_team_update_player":
            next(p for p in self.team["players"] if p["person"]["id"] == v["personId"]).update(entry)
        elif name == "default_team_add_team_official":
            self.team["teamOfficials"].append({**entry, "person": self.people[v["personId"]]})
        elif name == "default_team_update_team_official":
            next(o for o in self.team["teamOfficials"] if o["person"]["id"] == v["personId"]
                 and o["role"] == v["originalRole"]).update(entry)
        else:
            raise ValueError(f"Unknown mutation {name}")
        return entry


def make_handler(fake: Fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def cookie(self, name):
            found = SimpleCookie(self.headers.get("Cookie", "")).get(name)
            return found.value if found else ""

        def reply(self, status, body=b"", kind="text/html", **headers):
            self.send_response(status)
            for k, val in {"Content-Type": kind, "Content-Length": str(len(body)), **headers}.items():
                self.send_header(k.replace("_", "-"), val)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlsplit(self.path)
            if fake.down:
                return self.reply(503)
            if u.path == "/login":
                code = parse_qs(u.query).get("code", [""])[0]
                if code in fake.codes:
                    token = secrets.token_hex(8)
                    fake.tokens[token] = fake.codes.pop(code)
                    return self.reply(302, Location="/", Set_Cookie=f"accessToken={token}; Path=/; HttpOnly")
                return self.reply(302, Location="/authorize")
            if u.path == "/authorize":
                user = fake.sso.get(self.cookie("NEVOBO"))
                if not user:
                    return self.reply(302, Location="/nl/login")
                code = secrets.token_hex(8)
                fake.codes[code] = user
                return self.reply(302, Location=f"/login?code={code}")
            self.reply(200, b"<p>Fake DWF</p>")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if fake.down:
                return self.reply(503)
            if self.path == "/nl/login_check":
                form = parse_qs(body.decode())
                user = form.get("_username", [""])[0].casefold()
                if user not in USERS or form.get("_password") != [PASSWORD]:
                    return self.reply(302, Location="/nl/login")
                sid = secrets.token_hex(8)
                fake.sso[sid] = user
                return self.reply(302, Location="/authorize", Set_Cookie=f"NEVOBO={sid}; Path=/; HttpOnly")
            user = fake.tokens.get(self.cookie("accessToken"))
            ask = json.loads(body)
            try:
                if not user:
                    raise ValueError("Access token not available 1")
                root = re.search(r"\{\s*(\w+)", ask["query"])[1]
                with fake.lock:
                    answer = {"data": {root: fake.call(root, ask["variables"], user)}}
            except (ValueError, KeyError, StopIteration) as exc:
                answer = {"errors": [{"message": str(exc)}], "data": None}
            self.reply(200, json.dumps(answer).encode(), "application/json")

    return Handler


def serve(port: int = 0) -> tuple[ThreadingHTTPServer, Fake]:
    fake = Fake()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(fake))
    server.daemon_threads = True
    return server, fake


if __name__ == "__main__":
    srv, _ = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8767)
    print(f"Fake DWF on http://127.0.0.1:{srv.server_port}", flush=True)
    srv.serve_forever()
