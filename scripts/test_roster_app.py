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
        self.port = srv.server_port
        self.b = Browser(self.port)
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
    def test_needs_a_session(self):
        for method, path, body in (("GET", "/api/state", None), ("POST", "/api/search", {"q": "Emil"}),
                                   ("POST", "/api/defaults", {}), ("POST", f"/api/matches/{FILLED}", {})):
            self.assertEqual(self.b.call(method, path, body)[0], 401, path)

    def test_team_member_signs_in_and_out(self):
        self.assertEqual(self.b.login(" Emil ")[0], 200)
        self.assertIn("HttpOnly", self.b.headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", self.b.headers["Set-Cookie"])
        old = self.b.cookie
        self.assertEqual(self.b.state()["user"], "Emil")
        self.b.call("POST", "/api/logout", {})
        self.b.cookie = old
        self.assertEqual(self.b.call("GET", "/api/state")[0], 401)

    def test_wrong_password_and_strangers_are_refused(self):
        self.assertEqual(self.b.login(password="nope")[0], 403)
        self.assertEqual(self.b.login("gast")[0], 403)   # in the club, not on the team
        self.assertEqual(self.b.login("nieuw")[0], 403)  # same name, another club
        self.assertEqual(self.b.cookie, "")

    def test_extra_account_may_be_allowed(self):
        status, r = self.b.login("gast")
        self.assertEqual(status, 403)
        self.assertIn("DWF account number is 1002", r["error"])
        self.app.allowed = {"gast"}  # a username is not an id
        self.assertEqual(self.b.login("gast")[0], 403)
        self.app.allowed, self.app.writers = {"1002"}, {"P-EMIL", "1002"}
        self.assertEqual(self.b.login("gast")[0], 200)
        self.assertEqual((self.b.state()["relation"], self.b.state()["canSave"]), ("", False))

    def test_two_people_with_one_name_are_not_mixed_up(self):
        self.fake.team["teamOfficials"].append({"role": "COACH", "isDefault": True, "person": {
            **self.fake.people["P-emil"], "id": "P-other"}})
        self.assertEqual(self.b.login()[0], 403)

    def test_guessing_is_stopped_before_nevobo_sees_it(self):
        for _ in range(5):
            self.assertEqual(self.b.login(password="nope")[0], 403)
        self.assertEqual(self.b.login()[0], 429)  # even with the right password

    def test_one_ipv6_network_counts_as_one_client(self):
        self.app.trust_cf = True
        for i in range(15):
            self.b.call("POST", "/api/login", {"username": f"u{i}", "password": "x"},
                        CF_Connecting_IP=f"2001:db8:1:1::{i + 1:x}")
        body = {"username": "emil", "password": fake_dwf.PASSWORD}
        self.assertEqual(self.b.call("POST", "/api/login", body, CF_Connecting_IP="2001:db8:1:1::ff")[0], 429)
        self.assertEqual(self.b.call("POST", "/api/login", body, CF_Connecting_IP="2001:db8:1:2::1")[0], 200)

    def test_outage_does_not_count_as_a_wrong_password(self):
        self.fake.down = True
        for _ in range(6):
            self.assertEqual(self.b.login()[0], 502)
        self.fake.down = False
        self.assertEqual(self.b.login()[0], 200)

    def test_nothing_personal_in_logs_or_kept(self):
        self.b.login(password="s3cret-typo")
        self.b.login()
        self.b.call("POST", "/api/search", {"q": "Milan"})
        self.assertNotRegex(self.log.getvalue(), "(?i)s3cret|volley|emil|milan|bakker")
        client = next(iter(self.app._sessions.values())).client
        self.assertNotIn(fake_dwf.PASSWORD, repr(vars(client)))

    def test_expired_dwf_token_is_renewed_without_a_password(self):
        self.b.login()
        self.fake.tokens.clear()
        self.assertEqual(len(self.b.state()["matches"]), 5)

    def test_ended_nevobo_session_asks_to_sign_in(self):
        self.b.login()
        self.fake.tokens.clear()
        self.fake.sso.clear()
        self.assertEqual(self.b.call("GET", "/api/state")[0], 401)


class RequestTest(AppTest):
    def test_other_sites_cannot_post(self):
        for headers in ({"Origin": "https://evil.example"}, {"Sec_Fetch_Site": "cross-site"},
                        {"Sec_Fetch_Site": "same-site"}, {"Content_Type": "text/plain"}):
            self.assertEqual(self.b.call("POST", "/api/login", {"username": "emil", "password": "volley"},
                                         **headers)[0], 403, headers)

    def test_static_files_only(self):
        self.assertEqual(self.b.call("GET", "/")[0], 200)
        self.assertIn("default-src 'none'", self.b.headers["Content-Security-Policy"])
        self.assertEqual(self.b.call("GET", "/static/app.js")[0], 200)
        for path in ("/static/../server.py", "/static/%2e%2e%2fserver.py", "/static/", "/server.py", "/static/x.js"):
            self.assertEqual(self.b.call("GET", path)[0], 404, path)

    def test_page_has_no_inline_code_the_policy_would_block(self):
        page = (server.STATIC / "index.html").read_text(encoding="utf-8")
        self.assertNotRegex(page, r"<style|style=|<script(?! src)|\son\w+=")
        self.assertNotIn("style=", (server.STATIC / "app.js").read_text(encoding="utf-8"))

    def test_bad_bodies(self):
        self.b.login()
        m = self.entry()
        self.assertEqual(self.b.call("POST", "/api/login", {"username": "x" * 70000})[0], 413)
        for draft in (None, {}, {"players": [1]}, {"players": [{"person": "P-emil", "number": 0}]},
                      {"players": [{"person": "P-emil", "number": True}]}, {"players": [{"person": ["x"]}]}):
            self.assertEqual(self.save(m, draft)[0], 422, draft)
        self.assertEqual(self.fake.writes, [])

    def test_settings_are_checked(self):
        with self.assertRaises(SystemExit):
            server.app_from_env({}, "0.0.0.0")
        with self.assertRaises(SystemExit):
            server.app_from_env({"ROSTER_ORIGIN": "http://dwf.example.org"}, "0.0.0.0")
        with self.assertRaises(SystemExit):
            server.app_from_env({"ROSTER_DWF_URL": "https://evil.example"}, "127.0.0.1")
        for bad in ({"ROSTER_WRITERS": "someone@example.org"}, {"ROSTER_WRITERS": "ABC1D2E,emil"},
                    {"ROSTER_WRITERS": "247000"},
                    {"ROSTER_ALLOWED_USERS": "*"}):
            with self.assertRaises(SystemExit):
                server.app_from_env(bad, "127.0.0.1")
        self.assertEqual(server.app_from_env({"ROSTER_WRITERS": " abc1d2e, ABC1D23,"}, "127.0.0.1").writers,
                         {"ABC1D2E", "ABC1D23"})
        self.assertEqual(server.app_from_env({"ROSTER_WRITERS": "*"}, "127.0.0.1").writers, {"*"})
        app = server.app_from_env({"ROSTER_ORIGIN": "https://dwf.example.org"}, "0.0.0.0")
        self.assertEqual((app.writers, app.cookie, app.dwf_url), (set(), "__Host-roster", dwf.DWF_URL))


class ReadTest(AppTest):
    def test_state(self):
        self.b.login()
        s = self.b.state()
        self.assertEqual([m["filled"] for m in s["matches"]], [False, True, False, False, False])
        self.assertTrue(all(m["open"] for m in s["matches"]))
        self.assertEqual(len(s["defaults"]["team"]["players"]), 12)
        self.assertEqual(self.fake.writes, [])  # opening matches never fills them

    def test_private_fields_stay_on_the_server(self):
        self.b.login()
        text = json.dumps([self.b.state(), self.b.call("POST", "/api/search", {"q": "Milan"})[1]])
        self.assertNotRegex(text, "signed-|photo|birth|picture|hash")

    def test_started_match_is_closed(self):
        self.b.login()
        self.fake.matches[FILLED]["scoresheets"] = [{"id": "s", "isDemo": False}]
        m = self.entry()
        self.assertFalse(m["open"])
        self.assertEqual(self.save(m, self.draft(m["team"]))[0], 409)
        self.assertEqual(self.fake.writes, [])

    def test_search_needs_three_letters(self):
        self.b.login()
        self.assertEqual(self.b.call("POST", "/api/search", {"q": "Mi"})[0], 400)
        self.assertEqual(self.b.call("POST", "/api/search", {"q": "Milan"})[1]["people"][0]["first"], "Milan")


    def test_odd_matches_do_not_break_the_others(self):
        self.b.login()
        self.fake.matches[EMPTY]["isEditableIn"]["teams"][1] = None
        self.fake.matches[FILLED]["teams"].pop(1)
        ms = {m["id"]: m for m in self.b.state()["matches"]}
        self.assertEqual(len(ms), 5)
        self.assertFalse(ms[EMPTY]["open"])
        self.assertTrue(ms[FILLED]["broken"])
        self.assertEqual(sum(m["open"] for m in ms.values()), 3)

    def test_old_matches_are_left_out(self):
        self.b.login()
        self.fake.matches[EMPTY]["timestamp"] = "2020-01-01T19:00:00.000Z"
        self.assertNotIn(EMPTY, [m["id"] for m in self.b.state()["matches"]])

    def test_dwf_error_text_is_not_passed_on(self):
        self.b.login()

        def call(name, v, user):
            raise ValueError("bad value Gijs 1990-01-01")
        self.fake.call = call
        status, r = self.b.call("GET", "/api/state")
        self.assertEqual(status, 502)
        self.assertNotIn("Gijs", json.dumps(r) + self.log.getvalue())


class ReadOnlyTest(AppTest):
    writers = ""

    def test_nobody_can_save(self):
        self.b.login()
        s = self.b.state()
        self.assertFalse(s["canSave"])
        m = s["matches"][1]
        self.assertEqual(self.save(m, self.draft(m["team"]))[0], 403)
        self.assertEqual(self.b.call("POST", "/api/defaults", {"draft": self.draft(s["defaults"]["team"]),
                                                             "rev": s["defaults"]["team"]["rev"]})[0], 403)
        self.assertEqual(self.fake.writes, [])

    def test_the_client_itself_refuses(self):
        client = dwf.Client(self.app.dwf_url, self.app.login_url)
        client.login("emil", fake_dwf.PASSWORD)
        for name in dwf.MUTATIONS:
            with self.assertRaises(dwf.ReadOnly):
                client.mutate(name, {})
        with self.assertRaises(dwf.ReadOnly):
            client.query(dwf.MUTATIONS["preparation_loadDefaultTeam"])
        self.assertEqual(self.fake.writes, [])

    def test_one_writer_at_a_time(self):
        for others in ({"P-DAAN"}, {"EMIL"}, {"1001"}, {""}):
            self.app.writers = others
            self.b.login()
            self.assertFalse(self.b.state()["canSave"], others)
        self.assertEqual(self.b.state()["relation"], "P-emil")
        self.app.writers = {"P-EMIL"}
        self.b.login("EMIL")
        self.assertTrue(self.b.state()["canSave"])


class SaveTest(AppTest):
    def setUp(self):
        super().setUp()
        self.b.login()

    def test_only_the_changes_are_sent(self):
        m = self.entry()
        d = self.draft(m["team"])
        d["players"].remove(self.player(d, "daan"))
        self.player(d, "guus")["libero"] = True
        self.player(d, "hugo")["number"] = 21
        self.player(d, "emil")["captain"], self.player(d, "alex")["captain"] = False, True
        status, r = self.save(m, d)
        self.assertEqual(status, 200)
        self.assertTrue(all(x["ok"] for x in r["results"]))
        self.assertEqual(self.draft(r["match"]["team"])["players"], sorted(d["players"], key=lambda p: p["person"]))
        self.assertEqual(self.fake.writes, ["preparation_removePlayer"] + ["preparation_modifyBackendPlayer"] * 4)
        self.assertEqual(r["issues"], [])

    def test_no_changes_send_nothing(self):
        m = self.entry()
        self.assertEqual(self.save(m, self.draft(m["team"]))[1]["results"], [])
        self.assertEqual(self.fake.writes, [])

    def test_empty_match_is_filled_by_dwf_first(self):
        m = self.entry(EMPTY)
        d = self.draft(self.b.state()["defaults"]["team"])
        d["players"].remove(self.player(d, "bram"))
        status, r = self.save(m, d)
        self.assertEqual((status, r["match"]["filled"], len(r["match"]["team"]["players"])), (200, True, 11))
        self.assertEqual(self.fake.writes, ["preparation_loadDefaultTeam", "preparation_removePlayer"])

    def test_add_someone_from_search_and_change_coach(self):
        self.b.call("POST", "/api/search", {"q": "Milan", "match": FILLED})
        m = self.entry()
        d = self.draft(m["team"])
        d["players"] = [p for p in d["players"] if p["person"] != "P-daan"]
        d["players"].append({"person": "P-milan", "number": 30, "captain": False, "libero": False})
        d["coach"] = "P-finn"
        status, r = self.save(m, d)
        self.assertEqual(status, 200)
        self.assertTrue(all(x["ok"] for x in r["results"]), r["results"])
        self.assertEqual([o["person"] for o in r["match"]["team"]["officials"]], ["P-finn"])
        self.assertIn("P-milan", [p["person"] for p in r["match"]["team"]["players"]])

    def test_unknown_person_stops_before_anything_is_sent(self):
        for mid in (FILLED, EMPTY):
            m = self.entry(mid)
            d = self.draft(self.b.state()["defaults"]["team"])
            d["players"][0]["person"] = "P-nobody"
            status, r = self.save(m, d)
            self.assertEqual((status, r["unknown"]), (422, "P-nobody"))
        self.assertEqual(self.fake.writes, [])

    def test_refused_step_is_reported_and_the_rest_is_saved(self):
        self.fake.refuse = {"preparation_removePlayer"}
        m = self.entry()
        d = self.draft(m["team"])
        d["players"].remove(self.player(d, "daan"))
        self.player(d, "guus")["libero"] = True
        status, r = self.save(m, d)
        self.assertEqual(status, 200)
        self.assertEqual({x["text"]: x["ok"] for x in r["results"]}, {"Daan not playing": False, "Guus: libero": True})
        self.assertIn("P-daan", [p["person"] for p in r["match"]["team"]["players"]])

    def test_outage_during_a_save_is_not_called_saved(self):
        m = self.entry()
        d = self.draft(m["team"])
        d["players"].remove(self.player(d, "daan"))
        real = self.fake.call

        def call(name, v, user):
            if name == "preparation_removePlayer":
                self.fake.down = True
            return real(name, v, user)
        self.fake.call = call
        status, r = self.save(m, d)
        self.assertEqual(status, 502)
        self.assertIn("don't know", r["error"])

    def test_change_by_someone_else_is_not_overwritten(self):
        m = self.entry()
        self.fake.ours(FILLED)["players"][0]["number"] = 99
        status, r = self.save(m, self.draft(m["team"]))
        self.assertEqual(status, 409)
        self.assertIn(99, [p["number"] for p in r["match"]["team"]["players"]])
        self.assertEqual(self.fake.writes, [])

    def test_match_filled_in_dwf_meanwhile(self):
        m = self.entry(EMPTY)
        self.fake.load(EMPTY)
        self.assertEqual(self.save(m, self.draft(self.b.state()["defaults"]["team"]))[0], 409)
        self.assertEqual(self.fake.writes, [])

    def test_bad_squads_are_not_sent(self):
        m = self.entry()
        changes = {
            "no captain": lambda d: self.player(d, "emil").update(captain=False),
            "two captains": lambda d: self.player(d, "alex").update(captain=True),
            "same number": lambda d: self.player(d, "alex").update(number=10),
            "no number": lambda d: self.player(d, "alex").update(number=None),
            "three liberos": lambda d: [p.update(libero=True) for p in d["players"][:3]],
            "too few": lambda d: d.update(players=[self.player(d, "emil")]),
        }
        for name, change in changes.items():
            d = self.draft(m["team"])
            change(d)
            self.assertEqual(self.save(m, d)[0], 422, name)
        self.assertEqual(self.fake.writes, [])

    def test_expired_token_during_a_save(self):
        m = self.entry()
        d = self.draft(m["team"])
        self.player(d, "guus")["libero"] = True
        self.fake.tokens.clear()
        status, r = self.save(m, d)
        self.assertEqual((status, r["results"]), (200, [{"text": "Guus: libero", "ok": True}]))

    def test_defaults(self):
        self.b.call("POST", "/api/search", {"q": "Pim"})
        team = self.b.state()["defaults"]["team"]
        d = self.draft(team)
        d["players"] = [p for p in d["players"] if p["person"] != "P-daan"]
        d["players"].append({"person": "P-pim", "number": 31, "captain": False, "libero": True})
        d["coach"] = "P-finn"
        status, r = self.b.call("POST", "/api/defaults", {"draft": d, "rev": team["rev"]})
        self.assertEqual(status, 200, r)
        self.assertTrue(all(x["ok"] for x in r["results"]), r["results"])
        now = r["defaults"]["team"]
        self.assertFalse(next(p for p in now["players"] if p["person"] == "P-daan")["playing"])  # kept, not deleted
        self.assertEqual(self.draft(now)["coach"], "P-finn")
        self.assertFalse([w for w in self.fake.writes if "delete" in w or w.startswith("preparation_")])
        self.assertEqual(self.b.call("POST", "/api/defaults", {"draft": d, "rev": team["rev"]})[0], 409)


    def test_second_coach_is_left_alone_unless_the_coach_changes(self):
        self.fake.ours(FILLED)["teamOfficials"].append(
            {"id": "two", "role": "COACH", "person": fake_dwf.person("Pim", "Schouten")})
        self.fake.team["teamOfficials"].append(
            {"role": "COACH", "isDefault": True, "person": fake_dwf.person("Pim", "Schouten")})
        m = self.entry()
        d = self.draft(m["team"])
        self.player(d, "hugo")["number"] = 21
        self.assertEqual([x["text"] for x in self.save(m, d)[1]["results"]], ["Hugo: number 21"])
        team = self.b.state()["defaults"]["team"]
        d = self.draft(team)
        self.player(d, "hugo")["number"] = 21
        r = self.b.call("POST", "/api/defaults", {"draft": d, "rev": team["rev"]})[1]
        self.assertEqual([x["text"] for x in r["results"]], ["Hugo: number 21"])

    def test_old_coach_who_stays_is_reported(self):
        m = self.entry()
        team = self.b.state()["defaults"]["team"]
        self.fake.refuse = {"preparation_removeTeamOfficial"}
        d = self.draft(m["team"])
        d["coach"] = "P-finn"  # sorts before the old coach, so he is the one shown afterwards
        r = self.save(m, d)[1]
        self.assertEqual({x["text"]: x["ok"] for x in r["results"]}, {"Martin no longer coach": False, "Finn coach": True})
        real = self.fake.call

        def call(name, v, user):
            if v.get("isDefault") is False:
                return None
            return real(name, v, user)
        self.fake.call = call
        d = self.draft(team)
        d["coach"] = "P-finn"
        r = self.b.call("POST", "/api/defaults", {"draft": d, "rev": team["rev"]})[1]
        self.assertEqual({x["text"]: x["ok"] for x in r["results"]}, {"Martin no longer coach": False, "Finn coach": True})

    def test_filling_that_ends_unclear_says_so(self):
        m = self.entry(EMPTY)
        d = self.draft(self.b.state()["defaults"]["team"])
        real = self.fake.call

        def call(name, v, user):
            answer = real(name, v, user)
            self.fake.down = name == "preparation_loadDefaultTeam"
            return answer
        self.fake.call = call
        status, r = self.save(m, d)
        self.assertEqual(status, 502)
        self.assertIn("full default team", r["error"])

    def test_filling_that_worked_despite_an_error_goes_on(self):
        m = self.entry(EMPTY)
        d = self.draft(self.b.state()["defaults"]["team"])
        d["players"].remove(self.player(d, "bram"))
        real = self.fake.call

        def call(name, v, user):
            answer = real(name, v, user)
            if name == "preparation_loadDefaultTeam":
                raise ValueError("lost")
            return answer
        self.fake.call = call
        status, r = self.save(m, d)
        self.assertEqual((status, len(r["match"]["team"]["players"])), (200, 11))

    def test_refused_filling_saves_nothing(self):
        self.fake.refuse = {"preparation_loadDefaultTeam"}
        m = self.entry(EMPTY)
        self.assertEqual(self.save(m, self.draft(self.b.state()["defaults"]["team"]))[0], 502)
        self.assertFalse(self.entry(EMPTY)["filled"])

    def test_change_from_elsewhere_during_a_save_is_mentioned(self):
        m = self.entry()
        d = self.draft(m["team"])
        self.player(d, "guus")["libero"] = True
        real = self.fake.call

        def call(name, v, user):
            if name == "preparation_modifyBackendPlayer":
                self.fake.ours(FILLED)["players"].pop(0)
            return real(name, v, user)
        self.fake.call = call
        r = self.save(m, d)[1]
        self.assertTrue(r["differs"])
        self.assertTrue(r["results"][0]["ok"])

    def test_defaults_changed_since_an_empty_match_was_shown(self):
        m, rev = self.entry(EMPTY), self.b.state()["defaults"]["team"]["rev"]
        d = self.draft(self.b.state()["defaults"]["team"])
        self.fake.team["players"][0]["number"] = 50
        status, r = self.save(m, d, rev)
        self.assertEqual((status, "defaults" in r), (409, True))
        self.assertEqual(self.fake.writes, [])

    def test_leftover_roles_outside_the_defaults_are_not_touched(self):
        self.fake.team["players"][0].update(isDefault=False, isCaptain=True)
        team = self.b.state()["defaults"]["team"]
        d = self.draft(team)
        self.player(d, "hugo")["number"] = 21
        r = self.b.call("POST", "/api/defaults", {"draft": d, "rev": team["rev"]})[1]
        self.assertEqual([x["text"] for x in r["results"]], ["Hugo: number 21"])

    def test_roster_without_the_loaded_flag_is_not_replaced(self):
        self.fake.ours(FILLED)["teamLoaded"] = False
        m = self.entry()
        self.assertTrue(m["filled"])
        self.save(m, self.draft(m["team"]))
        self.assertEqual(self.fake.writes, [])


class RulesTest(unittest.TestCase):
    def test_squads(self):
        self.assertIn((12, 0), rules.SQUADS)
        self.assertIn((12, 2), rules.SQUADS)
        self.assertIn((5, 0), rules.SQUADS)
        self.assertNotIn((12, 1), rules.SQUADS)
        self.assertNotIn((13, 0), rules.SQUADS)

    def test_guest_without_membership_keeps_their_details(self):
        guest = {"id": "x", "number": 3, "isLibero": False, "isCaptain": False,
                 "person": {"__typename": "CustomPerson", "id": "G", "first": "Gijs", "last": "Test", "birthDate": "d"}}
        team = {"id": "t", "players": [guest], "teamOfficials": []}
        steps = rules.match_steps("m", team, {"players": [{"person": "G", "number": 5, "captain": False,
                                                           "libero": False}], "coach": None}, {})
        self.assertEqual(steps[0]["mutation"], "preparation_modifyCustomPlayer")
        self.assertEqual(steps[0]["variables"]["player"]["person"]["birthDate"], "d")

    def test_old_captain_steps_down_first(self):
        def p(i, cap):
            return {"id": i, "number": 1, "isLibero": False, "isCaptain": cap, "person": {"id": i, "first": i}}
        steps = rules.match_steps("m", {"id": "t", "players": [p("a", False), p("b", True)], "teamOfficials": []},
                                  {"players": [{"person": "a", "number": 1, "captain": True, "libero": False},
                                               {"person": "b", "number": 1, "captain": False, "libero": False}],
                                   "coach": None}, {})
        self.assertEqual([s["key"] for s in steps], ["p:b", "p:a"])

    def test_credentials_only_go_to_dwf_and_nevobo(self):
        guard = dwf._Redirects({dwf.DWF_URL, dwf.LOGIN_URL})
        with self.assertRaises(dwf.Unreachable):
            guard.redirect_request(None, None, 302, "", {}, "https://evil.example/login")
        with self.assertRaises(dwf.Unreachable):
            guard.redirect_request(None, None, 302, "", {}, "http://dwf.nevobo.nl/login")

    def test_accents_and_name_order(self):
        me = {"userId": "z", "givenName": "Zoë", "familyName": "de Vries-Bos", "clubs": ["clk5c5a"]}
        team = {"players": [{"person": {"id": "1", "first": "Zoe", "last": "Bos de Vries"}}], "teamOfficials": []}
        self.assertTrue(server.relation_of(me, team))
        self.assertFalse(server.relation_of({**me, "familyName": "de Vries"}, team))
        self.assertFalse(server.relation_of({"clubs": ["CLK5C5A"]}, team))


if __name__ == "__main__":
    unittest.main()
