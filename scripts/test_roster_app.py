"""Roster app tests, run against the local fake DWF. Every name is invented; nothing leaves this computer."""
import contextlib
import http.client
import io
import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from apps.roster import dwf, fake_dwf, rules, server  # noqa: E402

EMPTY, FILLED = "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"


def start(srv):
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    return srv


class Browser:
    def __init__(self, port):
        self.port, self.cookie = port, ""

    def call(self, method, path, body=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        head = {"Cookie": self.cookie} if self.cookie else {}
        if body is not None:
            head["Content-Type"] = "application/json"
        head.update({k.replace("_", "-"): v for k, v in headers.items()})
        conn.request(method, path, json.dumps(body) if body is not None else None, head)
        r = conn.getresponse()
        raw = r.read()
        self.headers = r.headers
        if r.headers.get("Set-Cookie"):
            self.cookie = r.headers["Set-Cookie"].split(";")[0]
        conn.close()
        return r.status, json.loads(raw) if "json" in r.headers.get("Content-Type", "") else raw

    def login(self, user="emil", password=fake_dwf.PASSWORD):
        return self.call("POST", "/api/login", {"username": user, "password": password})

    def state(self):
        return self.call("GET", "/api/state")[1]


class AppTest(unittest.TestCase):
    writers = "*"

    def setUp(self):
        fake_srv, self.fake = fake_dwf.serve()
        self.addCleanup(fake_srv.server_close)
        self.addCleanup(fake_srv.shutdown)
        start(fake_srv)
        url = f"http://127.0.0.1:{fake_srv.server_port}"
        self.app = server.App(url, url, writers=self.writers)
        srv = start(ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(self.app)))
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.b = Browser(srv.server_port)
        self.log = io.StringIO()
        redirect = contextlib.redirect_stderr(self.log)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def entry(self, mid=FILLED):
        return next(m for m in self.b.state()["matches"] if m["id"] == mid)

    @staticmethod
    def draft(team):
        coach = next((o["person"] for o in team["officials"] if o["role"] == "COACH" and o["active"]), None)
        return {"coach": coach, "players": [{k: p[k] for k in ("person", "number", "captain", "libero")}
                                            for p in team["players"] if p["playing"]]}

    def save(self, m, draft, defaults_rev=None):
        return self.b.call("POST", f"/api/matches/{m['id']}",
                           {"draft": draft, "rev": m["team"]["rev"], "filled": m["filled"],
                            "defaultsRev": defaults_rev or self.b.state()["defaults"]["team"]["rev"]})

    @staticmethod
    def player(draft, name):
        return next(p for p in draft["players"] if p["person"] == f"P-{name}")


class SignInTest(AppTest):
    def test_auth_session_rate_limit_and_no_pii_logs(self):
        for method, path, body in (("GET", "/api/state", None), ("POST", "/api/search", {"q": "Emil"}),
                                   ("POST", "/api/defaults", {}), ("POST", f"/api/matches/{FILLED}", {})):
            self.assertEqual(self.b.call(method, path, body)[0], 401, path)
        for user, pw in (("emil", "s3cret-typo"), ("gast", fake_dwf.PASSWORD), ("nieuw", fake_dwf.PASSWORD)):
            self.assertEqual(self.b.login(user, pw)[0], 403)
        self.assertEqual(self.b.cookie, "")

        # IPv6 /64 bucketing before per-username lockout.
        self.app.trust_cf = True
        for i in range(15):
            self.b.call("POST", "/api/login", {"username": f"u{i}", "password": "x"},
                        CF_Connecting_IP=f"2001:db8:1:1::{i + 1:x}")
        body = {"username": "emil", "password": fake_dwf.PASSWORD}
        self.assertEqual(self.b.call("POST", "/api/login", body, CF_Connecting_IP="2001:db8:1:1::ff")[0], 429)
        self.assertEqual(self.b.call("POST", "/api/login", body, CF_Connecting_IP="2001:db8:1:2::1")[0], 200)
        self.app.trust_cf = False

        self.assertEqual(self.b.login(" Emil ")[0], 200)
        self.assertIn("HttpOnly", self.b.headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", self.b.headers["Set-Cookie"])
        self.assertEqual(self.b.state()["user"], "Emil")
        self.b.call("POST", "/api/search", {"q": "Milan"})
        self.assertNotRegex(self.log.getvalue(), "(?i)s3cret|volley|emil|milan|bakker")
        client = next(iter(self.app._sessions.values())).client
        self.assertNotIn(fake_dwf.PASSWORD, repr(vars(client)))

        # Token renewal succeeds; ended SSO returns 401; logout invalidates cookie.
        self.fake.tokens.clear()
        self.assertEqual(len(self.b.state()["matches"]), 5)
        old = self.b.cookie
        self.b.call("POST", "/api/logout", {})
        self.b.cookie = old
        self.assertEqual(self.b.call("GET", "/api/state")[0], 401)

        # Duplicate person disambiguation refuses login; per-username lockout returns 429.
        self.fake.team["teamOfficials"].append({"role": "COACH", "isDefault": True, "person": {
            **self.fake.people["P-emil"], "id": "P-other"}})
        self.assertEqual(self.b.login()[0], 403)
        self.fake.team["teamOfficials"].pop()
        for _ in range(4):
            self.assertEqual(self.b.login(password="nope")[0], 403)
        self.assertEqual(self.b.login()[0], 429)


class RequestTest(AppTest):
    def test_csrf_csp_traversal_and_private_fields(self):
        for hdrs in ({"Origin": "https://evil.example"}, {"Sec_Fetch_Site": "cross-site"},
                     {"Sec_Fetch_Site": "same-site"}, {"Content_Type": "text/plain"}):
            self.assertEqual(self.b.call("POST", "/api/login", {"username": "emil", "password": "volley"}, **hdrs)[0], 403, hdrs)
        self.assertEqual(self.b.call("GET", "/")[0], 200)
        self.assertIn("default-src 'none'", self.b.headers["Content-Security-Policy"])
        for path in ("/static/../server.py", "/static/%2e%2e%2fserver.py", "/static/", "/server.py", "/static/x.js"):
            self.assertEqual(self.b.call("GET", path)[0], 404, path)

        self.b.login()
        s = self.b.state()
        self.assertEqual([m["filled"] for m in s["matches"]], [False, True, False, False, False])
        text = json.dumps([s, self.b.call("POST", "/api/search", {"q": "Milan"})[1]])
        self.assertNotRegex(text, "signed-|photo|birth|picture|hash")
        self.assertEqual(self.b.call("POST", "/api/login", {"username": "x" * 70000})[0], 413)
        m = self.entry()
        for draft in (None, {}, {"players": [1]}, {"players": [{"person": "P-emil", "number": 0}]},
                      {"players": [{"person": "P-emil", "number": True}]}):
            self.assertEqual(self.save(m, draft)[0], 422, draft)
        self.assertEqual(self.fake.writes, [])

        def fail_call(name, v, user):
            raise ValueError("bad value Gijs 1990-01-01")
        self.fake.call = fail_call
        status, r = self.b.call("GET", "/api/state")
        self.assertEqual(status, 502)
        self.assertNotIn("Gijs", json.dumps(r) + self.log.getvalue())


class ReadOnlyTest(AppTest):
    writers = ""

    def test_read_only_default_allowlist_and_client_guard(self):
        self.b.login()
        s = self.b.state()
        self.assertFalse(s["canSave"])
        m = s["matches"][1]
        self.assertEqual(self.save(m, self.draft(m["team"]))[0], 403)
        self.assertEqual(self.b.call("POST", "/api/defaults", {"draft": self.draft(s["defaults"]["team"]),
                                                             "rev": s["defaults"]["team"]["rev"]})[0], 403)
        for others in ({"P-DAAN"}, {"EMIL"}, {"1001"}, {""}):
            self.app.writers = others
            self.b.login()
            self.assertFalse(self.b.state()["canSave"], others)
        self.app.writers = {"P-EMIL"}
        self.b.login("EMIL")
        self.assertTrue(self.b.state()["canSave"])

        client = dwf.Client(self.app.dwf_url, self.app.login_url)
        client.login("emil", fake_dwf.PASSWORD)
        for name in dwf.MUTATIONS:
            with self.assertRaises(dwf.ReadOnly):
                client.mutate(name, {})
        with self.assertRaises(dwf.ReadOnly):
            client.query(dwf.MUTATIONS["preparation_loadDefaultTeam"])
        self.assertEqual(self.fake.writes, [])


class SaveTest(AppTest):
    def setUp(self):
        super().setUp()
        self.b.login()

    def test_diff_save_empty_fill_and_defaults(self):
        m = self.entry()
        self.assertEqual(self.save(m, self.draft(m["team"]))[1]["results"], [])
        self.assertEqual(self.fake.writes, [])

        d = self.draft(m["team"])
        d["players"].remove(self.player(d, "daan"))
        self.player(d, "guus")["libero"] = True
        self.player(d, "hugo")["number"] = 21
        self.player(d, "emil")["captain"], self.player(d, "alex")["captain"] = False, True
        status, r = self.save(m, d)
        self.assertEqual((status, r["issues"]), (200, []))
        self.assertEqual(self.draft(r["match"]["team"])["players"], sorted(d["players"], key=lambda p: p["person"]))
        self.assertEqual(self.fake.writes, ["preparation_removePlayer"] + ["preparation_modifyBackendPlayer"] * 4)

        self.fake.writes.clear()
        em = self.entry(EMPTY)
        de = self.draft(self.b.state()["defaults"]["team"])
        de["players"].remove(self.player(de, "bram"))
        status, re_ = self.save(em, de)
        self.assertEqual((status, re_["match"]["filled"], len(re_["match"]["team"]["players"])), (200, True, 11))
        self.assertEqual(self.fake.writes, ["preparation_loadDefaultTeam", "preparation_removePlayer"])

        self.b.call("POST", "/api/search", {"q": "Pim"})
        team = self.b.state()["defaults"]["team"]
        dd = self.draft(team)
        dd["players"] = [p for p in dd["players"] if p["person"] != "P-daan"]
        dd["players"].append({"person": "P-pim", "number": 31, "captain": False, "libero": True})
        dd["coach"] = "P-finn"
        status, r = self.b.call("POST", "/api/defaults", {"draft": dd, "rev": team["rev"]})
        self.assertEqual((status, self.draft(r["defaults"]["team"])["coach"]), (200, "P-finn"))
        self.assertEqual(self.b.call("POST", "/api/defaults", {"draft": dd, "rev": team["rev"]})[0], 409)

    def test_validation_conflicts_and_error_reporting(self):
        m = self.entry()
        for name, change in {
            "no captain": lambda d: self.player(d, "emil").update(captain=False),
            "two captains": lambda d: self.player(d, "alex").update(captain=True),
            "same number": lambda d: self.player(d, "alex").update(number=10),
            "no number": lambda d: self.player(d, "alex").update(number=None),
            "three liberos": lambda d: [p.update(libero=True) for p in d["players"][:3]],
            "too few": lambda d: d.update(players=[self.player(d, "emil")]),
        }.items():
            d = self.draft(m["team"]); change(d)
            self.assertEqual(self.save(m, d)[0], 422, name)
        d = self.draft(self.b.state()["defaults"]["team"]); d["players"][0]["person"] = "P-nobody"
        self.assertEqual(self.save(m, d)[0], 422)
        self.assertEqual(self.fake.writes, [])

        # Optimistic lock conflict & closed match guard.
        self.fake.ours(FILLED)["players"][0]["number"] = 99
        self.assertEqual(self.save(m, self.draft(m["team"]))[0], 409)
        self.fake.matches[FILLED]["scoresheets"] = [{"id": "s", "isDemo": False}]
        self.assertEqual(self.save(self.entry(), self.draft(self.entry()["team"]))[0], 409)
        self.fake.matches[FILLED]["scoresheets"] = []

        # Partial refusal reports failed step while applying sibling changes.
        self.fake.refuse = {"preparation_removePlayer"}
        m = self.entry(); d = self.draft(m["team"])
        d["players"].remove(self.player(d, "daan"))
        self.player(d, "guus")["libero"] = True
        status, r = self.save(m, d)
        self.assertEqual((status, {x["text"]: x["ok"] for x in r["results"]}),
                         (200, {"Daan not playing": False, "Guus: libero": True}))

        # Concurrent edit mid-save sets differs=True; outage mid-save returns 502.
        self.fake.refuse = set()
        m2 = self.entry(); d2 = self.draft(m2["team"]); self.player(d2, "hugo")["number"] = 22
        real = self.fake.call
        def concurrent_edit(name, v, user):
            if name == "preparation_modifyBackendPlayer":
                self.fake.ours(FILLED)["players"].pop(0)
            return real(name, v, user)
        self.fake.call = concurrent_edit
        self.assertTrue(self.save(m2, d2)[1]["differs"])

        def outage(name, v, user):
            if name == "preparation_removePlayer":
                self.fake.down = True
            return real(name, v, user)
        self.fake.call = outage
        m3 = self.entry(); d3 = self.draft(m3["team"]); d3["players"].pop(0)
        status, r3 = self.save(m3, d3)
        self.assertEqual(status, 502)
        self.assertIn("don't know", r3["error"])


class RulesTest(unittest.TestCase):
    def test_settings_redirect_ssrf_and_captain_rules(self):
        guard = dwf._Redirects({dwf.DWF_URL, dwf.LOGIN_URL})
        with self.assertRaises(dwf.Unreachable):
            guard.redirect_request(None, None, 302, "", {}, "https://evil.example/login")
        with self.assertRaises(dwf.Unreachable):
            guard.redirect_request(None, None, 302, "", {}, "http://dwf.nevobo.nl/login")

        for env, host in (({}, "0.0.0.0"), ({"ROSTER_ORIGIN": "http://dwf.example.org"}, "0.0.0.0"),
                          ({"ROSTER_DWF_URL": "https://evil.example"}, "127.0.0.1"),
                          ({"ROSTER_WRITERS": "someone@example.org"}, "127.0.0.1"),
                          ({"ROSTER_WRITERS": "ABC1D2E,emil"}, "127.0.0.1"),
                          ({"ROSTER_WRITERS": "247000"}, "127.0.0.1"),
                          ({"ROSTER_ALLOWED_USERS": "*"}, "127.0.0.1")):
            with self.subTest(env=env), self.assertRaises(SystemExit):
                server.app_from_env(env, host)
        app = server.app_from_env({"ROSTER_ORIGIN": "https://dwf.example.org"}, "0.0.0.0")
        self.assertEqual((app.writers, app.cookie, app.dwf_url), (set(), "__Host-roster", dwf.DWF_URL))

        p = lambda i, cap: {"id": i, "number": 1, "isLibero": False, "isCaptain": cap, "person": {"id": i, "first": i}}
        steps = rules.match_steps("m", {"id": "t", "players": [p("a", False), p("b", True)], "teamOfficials": []},
                                  {"players": [{"person": "a", "number": 1, "captain": True, "libero": False},
                                               {"person": "b", "number": 1, "captain": False, "libero": False}],
                                   "coach": None}, {})
        self.assertEqual([s["key"] for s in steps], ["p:b", "p:a"])
        guest = {"id": "x", "number": 3, "isLibero": False, "isCaptain": False,
                 "person": {"__typename": "CustomPerson", "id": "G", "first": "Gijs", "last": "Test", "birthDate": "d"}}
        g_steps = rules.match_steps("m", {"id": "t", "players": [guest], "teamOfficials": []},
                                    {"players": [{"person": "G", "number": 5, "captain": False, "libero": False}], "coach": None}, {})
        self.assertEqual((g_steps[0]["mutation"], g_steps[0]["variables"]["player"]["person"]["birthDate"]),
                         ("preparation_modifyCustomPlayer", "d"))
        me = {"userId": "z", "givenName": "Zoë", "familyName": "de Vries-Bos", "clubs": ["clk5c5a"]}
        team = {"players": [{"person": {"id": "1", "first": "Zoe", "last": "Bos de Vries"}}], "teamOfficials": []}
        self.assertTrue(server.relation_of(me, team))
        self.assertFalse(server.relation_of({**me, "familyName": "de Vries"}, team))
        self.assertFalse(server.relation_of({"clubs": ["CLK5C5A"]}, team))


if __name__ == "__main__":
    unittest.main()
