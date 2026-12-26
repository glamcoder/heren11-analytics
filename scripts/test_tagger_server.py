import http.client
import io
import json
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from email.message import Message
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps/tagger"))
import tagger_server as ts  # noqa: E402
from test_tagger_access import AUD, DOMAIN, EMAIL, checker, pass_for  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def headers(**kw):
    m = Message()
    for k, v in kw.items():
        m[k.replace("_", "-")] = v
    return m


class ServerTest(unittest.TestCase):
    def setUp(self):
        app = ts.Tagger(REPO, "2026-27", checker())
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), ts.make_handler(app))
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.auth = pass_for()

    def req(self, method, path, body=None, **hdrs):
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        h = {k.replace("_", "-"): v for k, v in hdrs.items()}
        with redirect_stderr(io.StringIO()):
            c.request(method, path, body=body, headers=h)
            r = c.getresponse()
            r.read()
        c.close()
        return r

    def test_access_headers_csrf_and_startup_guards(self):
        for path in ("/", "/static/tagger.js", "/api/config", "/api/matches", "/video/2017474/part1"):
            r = self.req("GET", path)
            self.assertEqual(r.status, 401, path)
            self.assertIsNone(r.getheader("WWW-Authenticate"))
            self.assertEqual(self.req("GET", path, Cf_Access_Jwt_Assertion="a.b.c").status, 401, path)
        self.assertEqual(self.req("POST", "/api/match/2017474/event", "{}", Content_Type="application/json").status, 401)

        r = self.req("GET", "/", Cf_Access_Jwt_Assertion=self.auth)
        self.assertEqual((r.status, r.getheader("X-Frame-Options")), (200, "DENY"))
        self.assertIn("frame-ancestors 'none'", r.getheader("Content-Security-Policy"))

        j = "application/json"
        self.assertTrue(ts.same_origin(headers(Content_Type=j)))
        self.assertFalse(ts.same_origin(headers(Content_Type=j, Sec_Fetch_Site="cross-site")))
        self.assertFalse(ts.same_origin(headers(Content_Type=j, Sec_Fetch_Site="same-site")))
        self.assertTrue(ts.same_origin(headers(Content_Type=j, Host="tagger:8765", Origin="https://t.example"), ("https://t.example",)))
        self.assertEqual(self.req("POST", "/api/match/123456/nothing", "{}", Cf_Access_Jwt_Assertion=self.auth, Content_Type="text/plain").status, 403)
        self.assertEqual(self.req("POST", "/api/match/123456/nothing", "{}", Cf_Access_Jwt_Assertion=self.auth,
                                  Content_Type=j, Origin="https://evil.example").status, 403)
        self.assertEqual(self.req("POST", "/api/match/123456/nothing", "{}", Cf_Access_Jwt_Assertion=self.auth,
                                  Content_Type=j, Origin=f"http://127.0.0.1:{self.httpd.server_address[1]}").status, 404)

        for env in ({}, {"TAGGER_ACCESS_DOMAIN": DOMAIN}, {"TAGGER_ACCESS_AUD": AUD},
                    {"TAGGER_ACCESS_DOMAIN": DOMAIN, "TAGGER_ACCESS_AUD": "short"},
                    {"TAGGER_ACCESS_DOMAIN": "evil.example", "TAGGER_ACCESS_AUD": AUD},
                    {"TAGGER_USER": "hs11", "TAGGER_PASSWORD": "the old shared login"}):
            with redirect_stderr(io.StringIO()):
                self.assertEqual(ts.main(["--host", "0.0.0.0", "--port", "0"], env), 2, env)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(ts.main(["--port", "0"], {"GITHUB_TOKEN": "github_pat_x"}), 2)
        self.assertTrue(ts.is_loopback("127.0.0.1") and ts.is_loopback("::1") and ts.is_loopback("localhost"))
        self.assertFalse(ts.is_loopback("0.0.0.0") or ts.is_loopback("tagger"))


class PublishEndpointTest(unittest.TestCase):
    class FakePublisher:
        def __init__(self):
            self.busy, self.started = False, []

        def status(self, match_id):
            return {"state": "running" if self.started else "idle"}

        def start(self, match_id, by):
            if self.busy:
                raise ts.tagger_publish.PublishError("busy")
            self.started.append((match_id, by))
            return {"state": "running"}

    def setUp(self):
        self.pub = self.FakePublisher()
        app = ts.Tagger(REPO, "2026-27", checker(), publisher=self.pub)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), ts.make_handler(app))
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.auth = pass_for()

    def call(self, method, path, body=None, **hdrs):
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        with redirect_stderr(io.StringIO()):
            c.request(method, path, body=body, headers={"Cf-Access-Jwt-Assertion": self.auth, **hdrs})
            r = c.getresponse()
            data = json.loads(r.read() or b"null")
        c.close()
        return r.status, data

    def test_publish_endpoint_author_and_tutorial_xss(self):
        for value, link in (("https://youtu.be/abcdefghijk?si=x", "https://youtu.be/abcdefghijk"),
                            ("javascript:alert(1)", None), ("", None)):
            self.assertEqual(ts.Tagger(REPO, "2026-27", tutorial=value).tutorial, link)
        self.assertIsNone(ts.youtube_id("https://www.youtube.com/watch?v=GFtkDHZ07lw<script>"))
        self.assertEqual(self.call("GET", "/api/config")[1]["user"], EMAIL)
        self.assertEqual(self.call("POST", "/api/match/2017474/publish", '{"by": "ZQ"}', **{"Content-Type": "application/json"})[0], 202)
        self.assertEqual(self.pub.started, [("2017474", EMAIL)])
        self.pub.busy = True
        self.assertEqual(self.call("POST", "/api/match/2017474/publish", "{}", **{"Content-Type": "application/json"})[0], 409)
        self.assertEqual(self.call("POST", "/api/match/2017474/publish", "{}", **{"Content-Type": "application/json", "Origin": "https://evil.example"})[0], 403)

        saved = []
        with mock.patch.object(ts.Tagger, "append", lambda app, match_id, event: saved.append(event)):
            self.call("POST", "/api/match/2017474/event", '{"type": "remove", "id": "a", "by": "someone@example.org"}',
                      **{"Content-Type": "application/json"})
        self.assertEqual(saved, [{"type": "remove", "id": "a", "by": EMAIL}])
        self.assertEqual(self.call("POST", "/api/match/2017474/event", "[]", **{"Content-Type": "application/json"})[0], 400)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SaveTrackerTest(unittest.TestCase):
    def test_overlapping_saves_clears_and_failures(self):
        src = (ts.STATIC / "tagger.js").read_text(encoding="utf-8")
        tracker = src[src.index("/* save-tracker:start */"):src.index("/* save-tracker:end */")]
        r = subprocess.run(["node", "-"], input=tracker + """
          (async () => {
            const res = {};
            let t = makeSaveTracker(); let a = t.begin("1:5", null), b = t.begin("1:5", "A");
            res.firstFailsSecondOk = [t.done("1:5", a, "A", false), t.done("1:5", b, "B", true)];
            t = makeSaveTracker(); a = t.begin("1:5", "orig"); b = t.begin("1:5", "A");
            res.bothFail = [t.done("1:5", a, "A", false), t.done("1:5", b, "B", false)];
            const wrong = [], ops = { save: (n) => [{ tag: "T" + n, cleared: null }, ["save", "T" + n]],
                                      clear: (n) => [{ tag: null, cleared: "C" + n }, ["clear", "C" + n]],
                                      undo: () => [{ tag: null, cleared: null }, ["undo"]] };
            let runs = 0;
            for (const start of [{ rallies: {}, cleared: {} }, { rallies: { k: "T0" }, cleared: {} }, { rallies: {}, cleared: { k: "C0" } }])
              for (const plan of ["save", "clear", "undo"].flatMap((a) => ["save", "clear", "undo"].flatMap((b) => ["save", "clear", "undo"].map((c) => [a, b, c]))))
                for (let ok = 0; ok < 8; ok++) {
                  const page = structuredClone(start), server = { tag: start.rallies.k ?? null, cleared: start.cleared.k ?? null };
                  let queue = Promise.resolve(), n = 0;
                  const send = (ev) => (queue = queue.then(() => {
                    if (!(ok >> n++ & 1)) return false;
                    if (ev[0] === "save") Object.assign(server, { tag: ev[1], cleared: null });
                    else if (ev[0] === "clear") Object.assign(server, { tag: null, cleared: ev[1] });
                    else Object.assign(server, { tag: null, cleared: null });
                    return true;
                  }));
                  const changer = makeChanger(() => page, makeSaveTracker(), send);
                  await Promise.all(plan.map((x, i) => changer.change("k", ...ops[x](i + 1))));
                  runs++;
                  if (JSON.stringify(changer.held("k")) !== JSON.stringify(server)) wrong.push([start, plan, ok]);
                }
            console.log(JSON.stringify({ res, runs, wrong: wrong.slice(0, 3) }));
          })();
        """, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["res"], {"firstFailsSecondOk": [None, None], "bothFail": [None, {"restore": "orig"}]})
        self.assertEqual((out["runs"], out["wrong"]), (648, []))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DetailsPageTest(unittest.TestCase):
    def run_js(self, body):
        src = (ts.STATIC / "tagger.js").read_text(encoding="utf-8")
        block = src[src.index("/* details:start */"):src.index("/* details:end */")]
        r = subprocess.run(["node", "-"], input=block + "console.log(JSON.stringify((() => {" + body + "})()))",
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_compiler_libero_and_positions_parity(self):
        zones = [1, 2, 3, 4, 5, 6]
        libero_cases = []
        for setter in zones:
            at = zones.index(setter)
            middles = [zones[(at + 2) % 6], zones[(at + 5) % 6]]
            entry = {"zones": zones, "setter": setter, "libero": 9, "libero_for": middles, "substitutions": []}
            for serving in ("us", "them"):
                row = {"set": 1, "rally": 1, "score_us_before": 0, "score_them_before": 0, "score_us_after": 1,
                       "score_them_after": 0, "serving": serving, "winner": "us"}
                sheet = ts.tag_compile.team_sheet.states({**entry, "first_server": serving}, [row])[1]["libero_for"]
                for named in (None, *middles):
                    libero_cases.append({"zones": zones, "setter": setter, "libero": 9, "libero_for": named,
                                         "serving": serving, "expected": sheet})
        lineups = [{"set": 1, "zones": zones, "setter": 2, "libero": 9, "libero_for": 4},
                   {"set": 2, "zones": [6, 1, 2, 3, 4, 5], "setter": 3, "libero": None, "libero_for": None}]
        subs = [{"set": 1, "before_rally": 4, "out": 5, "in": 7}]
        told = ({"1": "middle", "6": "setter", "7": "outside", "50": "setter"}, {"2": {"5": "setter"}, "4": {"1": "outside"}})

        out = self.run_js(f"""
          const words = {{SERVE_TYPES, RECEIVED, MISSES, ATTACK_TYPES, ATTACK_FROM, POSITIONS, SERVICE_ORDER}};
          const all = {{ serve: {{ type: "float", zone: 5, miss: "net" }}, received: "overpass", all_attacks: true,
                         end: {{ type: "spike", from: "left", miss: "out", undefended: true, dig: {{ player: 4 }} }},
                         attacks: [{{ side: "them", type: "tip", player: 9, dig: {{ player: 7 }} }}] }};
          const save = (outcome, winner, serving, extra = {{}}) =>
            detailsToSave({{ outcome, player: 7, details: {{ ...all, ...extra }} }}, {{ winner, serving }}, 36);
          const liberoGot = {json.dumps(libero_cases)}.map((c) => liberoReplaces(c.zones, coveredByLibero(c), c.serving));
          const posEmpty = positionsBySet({json.dumps(lineups)}, {json.dumps(subs)}, {{}}, {{}});
          const posTold = positionsBySet({json.dumps(lineups)}, {json.dumps(subs)}, {json.dumps(told[0])}, {json.dumps(told[1])});
          return {{ words, kill: save("kill", "us", "us"), serveError: save("serve_error", "them", "us"),
                    fault: save("net_fault", "us", "them", {{ attacks: [], all_attacks: false, serve: {{}} }}),
                    liberoGot, posEmpty, posTold }};
        """)
        for name, values in out["words"].items():
            self.assertEqual(tuple(values), getattr(ts.tag_compile.rally_details, name), name)
        for name in ("kill", "serveError"):
            self.assertEqual(ts.tag_compile.rally_details.clean(out[name]), (out[name], []))
        self.assertIsNone(out["fault"])
        self.assertEqual(out["liberoGot"], [c["expected"] for c in libero_cases])
        for key, (mw, ch) in (("posEmpty", ({}, {})), ("posTold", told)):
            self.assertEqual(out[key], ts.tag_compile.rally_details.positions_by_set(
                {str(x["set"]): x for x in lineups}, dict(enumerate(subs)), mw, ch))

    def test_rotation_solver_and_winner_corrections(self):
        rnd, fields = random.Random(5), ("winner", "score_us_before", "score_them_before", "score_us_after", "score_them_after", "serving")
        cases = []
        for _ in range(10):
            us = them = 0
            rows, serving = [], rnd.choice(["us", "them"])
            for rally in range(1, 21):
                winner = rnd.choice(["us", "them"])
                rows.append({"set": 1, "rally": rally, "winner": winner, "serving": serving if rnd.random() > .1 else "unknown", "outcome": "unknown",
                             "score_us_before": us, "score_them_before": them, "score_us_after": us + (winner == "us"), "score_them_after": them + (winner == "them")})
                us, them, serving = us + (winner == "us"), them + (winner == "them"), winner
            rows = [r for r in rows if rnd.random() > .1]
            ours, theirs = ([r for r in rows if r["winner"] == side] for side in ("us", "them"))
            winners = {f"1:{r['rally']}": {"winner": {"us": "them", "them": "us"}[r["winner"]]} for r in (rnd.choice(ours), rnd.choice(theirs))}
            cases.append((rows, winners))

        out = self.run_js(f"""
          let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, one = (list) => list[Math.floor(rnd() * list.length)];
          const wrong = []; let said = 0;
          for (let game = 0; game < 50; game++) {{
            const first = one(["us", "them"]), lineup = {{ zones: [1, 2, 3, 4, 5, 6], setter: 1, libero: 9, libero_for: 3, first_server: first }};
            const subs = [{{ out: 2, in: 7, before_rally: 12 }}], truth = {{}}, all = [];
            let zones = [1, 2, 3, 4, 5, 6], serving = first, us = 0, them = 0;
            for (let rally = 1; rally <= 40; rally++) {{
              if (rally === 12) zones = zones.map((p) => (p === 2 ? 7 : p));
              const winner = one(["us", "them"]), r = {{ set: 1, rally, winner, logged: serving, score_us_before: `${{us}}`, score_them_before: `${{them}}` }};
              truth[rally] = {{ zones: zones.join(), serving }};
              winner === "us" ? us++ : them++;
              Object.assign(r, {{ score_us_after: `${{us}}`, score_them_after: `${{them}}` }});
              if (winner === "us" && serving === "them") zones = zones.slice(1).concat(zones[0]);
              serving = winner; all.push(r);
            }}
            const from = 2 + Math.floor(rnd() * 30), size = game % 3 ? 1 + Math.floor(rnd() * 5) : 0;
            const rows = all.filter((r) => r.rally < from || r.rally >= from + size);
            rows.forEach((r) => {{ if (rnd() < 0.1) r.logged = "unknown"; }});
            rows.forEach((r, i) => {{ r.serving = servingOf(r, rows[i - 1], first); if (r.serving !== "unknown" && r.serving !== truth[r.rally].serving) wrong.push(["serving", game, r.rally]); }});
            const zone = 1 + Math.floor(rnd() * 6), pick = one(rows).rally, seen = {{ [pick]: {{ zone, player: Number(truth[pick].zones.split(",")[zone - 1]) }} }};
            const got = rotations(lineup, subs, rows, () => null, seen);
            if (!got[pick]) wrong.push(["noted", game, pick]);
            for (const r of rows) {{
              const x = got[r.rally];
              if (x) {{ said++; if (x.zones.join() !== truth[r.rally].zones || (x.server != null && x.server !== x.zones[0])) wrong.push(["zones", game, r.rally]); }}
            }}
          }}
          const lineup = {{ zones: [1, 2, 3, 4, 5, 6], setter: 1, libero: 9, libero_for: 3, first_server: "us" }};
          const row = (rally, winner, us, them, serving) => ({{ rally, winner, serving, score_us_before: us, score_them_before: them,
            score_us_after: us + (winner === "us"), score_them_after: them + (winner === "them") }});
          const rows = [row(1, "us", 0, 0, "us"), row(2, "them", 1, 0, "us"), row(8, "them", 4, 3, "them"), row(9, "us", 4, 4, "them"), row(10, "us", 5, 4, "us")];
          const show = (seen, subs = []) => Object.fromEntries(Object.entries(rotations(lineup, subs, rows, () => null, seen)).map(([k, x]) => [k, x.zones.join("")]));
          const winnerPage = {json.dumps(cases)}.map(([rows, winners]) => {{ const own = rows.map((r) => ({{ ...r, log: r }}));
            return [correctWinners(own, winners), own.map((r) => ({{ ...r, log: 0, serving: r.logged, logged: 0 }})), correctWinners(own, Object.fromEntries(Object.entries(winners).slice(0, 1)))]; }});
          return {{ wrong: wrong.slice(0, 5), said, later: show({{ 9: {{ zone: 4, player: 6 }} }}), gone: show({{ 9: {{ zone: 4, player: 8 }} }}), winnerPage }};
        """)
        self.assertEqual(out["wrong"], [])
        self.assertGreater(out["said"], 250)
        self.assertEqual(out["later"], {"1": "123456", "2": "123456", "8": "345612", "9": "345612", "10": "456123"})
        self.assertEqual(out["gone"], {"1": "123456", "2": "123456"})
        for (rows, winners), (off, got, half) in zip(cases, out["winnerPage"]):
            by_key = {(1, r["rally"]): {k: str(v) for k, v in r.items()} for r in rows}
            ts.tag_compile.correct_winners(winners, by_key, {})
            self.assertEqual([[str(r[f]) for f in fields] for r in got], [[r[f] for f in fields] for r in by_key.values()])
            self.assertEqual((off, half), ({}, {"1": -1}))


if __name__ == "__main__":
    unittest.main()
