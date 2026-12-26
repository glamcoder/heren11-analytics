import http.client
import io
import json
import re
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


class YouTubeTest(unittest.TestCase):
    def test_ids_from_urls(self):
        for url in ("https://www.youtube.com/watch?v=GFtkDHZ07lw", "https://youtu.be/GFtkDHZ07lw?t=3",
                    "https://www.youtube.com/live/GFtkDHZ07lw", "https://m.youtube.com/watch?feature=x&v=GFtkDHZ07lw",
                    "https://www.youtube-nocookie.com/embed/GFtkDHZ07lw", "GFtkDHZ07lw"):
            self.assertEqual(ts.youtube_id(url), "GFtkDHZ07lw", url)
        for bad in (None, "", "https://evil.example/watch?v=GFtkDHZ07lw", "https://youtu.be/short",
                    "https://www.youtube.com/watch?v=GFtkDHZ07lw<script>"):
            self.assertIsNone(ts.youtube_id(bad), bad)

    def test_manifest_link_offered_to_every_part_unaligned(self):
        one = {"youtube_url": "https://youtu.be/GFtkDHZ07lw", "videos": [{"video_id": "part1"}]}
        two = {"youtube_url": "https://youtu.be/GFtkDHZ07lw", "videos": [{"video_id": "part1"}, {"video_id": "part2"}]}
        self.assertEqual(ts.find_youtube(one, {}), {"part1": {"id": "GFtkDHZ07lw", "offset": 0.0, "aligned": False, "sets": {}}})
        self.assertEqual(ts.find_youtube(two, {})["part2"], {"id": "GFtkDHZ07lw", "offset": 0.0, "aligned": False, "sets": {}})
        cfg = {"part1": {"youtube": "GFtkDHZ07lw"}, "part2": {"youtube": "GFtkDHZ07lw", "offset": 4430.5}}
        self.assertEqual(ts.find_youtube(two, cfg)["part2"], {"id": "GFtkDHZ07lw", "offset": 4430.5, "aligned": True, "sets": {}})
        self.assertFalse(ts.find_youtube(two, cfg)["part1"]["aligned"])

    def test_published_manifests_map_to_youtube(self):
        app = ts.Tagger(REPO, "2026-27")
        for m in app.matches():
            manifest = json.loads((REPO / "data/2026-27/matches" / m["match_id"] / "manifest.json").read_text())
            if "youtube_url" in manifest:  # not every match was uploaded
                self.assertEqual(m["youtube"], m["videos"], m["match_id"])

    def test_video_config_accepts_paths_and_objects(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "recordings/work/123456/tagging"
            p.mkdir(parents=True)
            (p / "videos.json").write_text(json.dumps({"part1": "a.mp4", "part2": {"youtube": "GFtkDHZ07lw"}}))
            self.assertEqual(ts.video_config(d, "123456"),
                             {"part1": {"file": "a.mp4"}, "part2": {"youtube": "GFtkDHZ07lw"}})


class OffsetTest(unittest.TestCase):
    """Saving a YouTube offset from the page writes videos.json and keeps other entries."""

    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        pub = d / "recordings/matches/2026-27/123456"
        pub.mkdir(parents=True)
        (pub / "manifest.json").write_text(json.dumps({
            "youtube_url": "https://youtu.be/GFtkDHZ07lw", "videos": [{"video_id": "part1", "duration_seconds": 100.0}]}))
        self.cfg = d / "recordings/work/123456/tagging/videos.json"
        self.app = ts.Tagger(d, "2026-27")

    def test_saves_offset_and_keeps_file_mapping(self):
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text(json.dumps({"part1": "match.mp4", "part9": {"file": "x.mp4"}}))
        res = self.app.set_youtube_offset("123456", {"video_id": "part1", "offset": -897.456, "by": "GM"})
        self.assertEqual(res["youtube"], {"id": "GFtkDHZ07lw", "offset": -897.46, "aligned": True, "sets": {}})
        saved = json.loads(self.cfg.read_text())
        self.assertEqual(saved["part1"], {"file": "match.mp4", "youtube": "GFtkDHZ07lw", "offset": -897.46, "aligned_by": "GM"})
        self.assertEqual(saved["part9"], {"file": "x.mp4"})

    def test_per_set_offsets_and_skips(self):
        app = self.app
        r = app.set_youtube_offset("123456", {"video_id": "part1", "set": 2, "offset": 40.0})
        # The first set offset also becomes the part's default.
        self.assertEqual((r["youtube"]["offset"], r["youtube"]["sets"]), (40.0, {"2": {"offset": 40.0}}))
        r = app.set_youtube_offset("123456", {"video_id": "part1", "set": 3, "offset": -600.0})
        self.assertEqual(r["youtube"]["offset"], 40.0)  # an existing part offset is kept
        r = app.set_youtube_offset("123456", {"video_id": "part1", "set": 4, "skip": True})
        self.assertEqual(r["youtube"]["sets"], {"2": {"offset": 40.0}, "3": {"offset": -600.0}, "4": {"skip": True}})
        r = app.set_youtube_offset("123456", {"video_id": "part1", "set": 3, "skip": False})
        self.assertEqual(r["youtube"]["sets"], {"2": {"offset": 40.0}, "4": {"skip": True}})
        # Hand-edited junk in videos.json is ignored, not trusted.
        saved = json.loads(self.cfg.read_text())
        saved["part1"]["sets"].update({"9": {"offset": 1}, "5": {"offset": "x"}, "x": 1})
        self.cfg.write_text(json.dumps(saved))
        self.assertEqual(set(ts.find_youtube({"videos": [{"video_id": "part1"}]}, ts.video_config(self.app.repo, "123456"))
                             ["part1"]["sets"]), {"2", "4"})

    def test_rejects_bad_input(self):
        for body in ({"video_id": "part1"}, {"video_id": "part1", "offset": "1"}, {"video_id": "part2", "offset": 1},
                     {"video_id": "part1", "offset": 1, "by": "a b"}, {"video_id": "part1", "skip": True},
                     {"video_id": "part1", "set": 6, "offset": 1}, {"video_id": "part1", "set": 1, "offset": 1, "skip": True},
                     {"video_id": "part1", "set": 1, "skip": "yes"}):
            with self.assertRaises(ts.tag_compile.TagError):
                self.app.set_youtube_offset("123456", body)
        self.assertFalse(self.cfg.exists())


class OriginTest(unittest.TestCase):
    def test_rules(self):
        j = "application/json"
        self.assertTrue(ts.same_origin(headers(Content_Type=j)))
        self.assertTrue(ts.same_origin(headers(Content_Type=j + "; charset=utf-8", Host="t.example",
                                               Origin="https://t.example", Sec_Fetch_Site="same-origin")))
        self.assertFalse(ts.same_origin(headers(Content_Type="text/plain")))
        self.assertFalse(ts.same_origin(headers(Content_Type=j, Sec_Fetch_Site="cross-site")))
        self.assertFalse(ts.same_origin(headers(Content_Type=j, Sec_Fetch_Site="same-site")))
        self.assertFalse(ts.same_origin(headers(Content_Type=j, Host="tagger:8765", Origin="https://evil.example")))
        self.assertTrue(ts.same_origin(headers(Content_Type=j, Host="tagger:8765", Origin="https://t.example"),
                                       ("https://t.example",)))


class ServerTest(unittest.TestCase):
    def setUp(self):
        app = ts.Tagger(REPO, "2026-27", checker())
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), ts.make_handler(app))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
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

    def test_only_through_cloudflare_access(self):
        for path in ("/", "/static/tagger.js", "/api/config", "/api/matches", "/video/2017474/part1"):
            r = self.req("GET", path)
            self.assertEqual(r.status, 401, path)
            self.assertIsNone(r.getheader("WWW-Authenticate"))
            self.assertEqual(self.req("GET", path, Cf_Access_Jwt_Assertion="a.b.c").status, 401, path)
        self.assertEqual(self.req("POST", "/api/match/2017474/event", "{}", Content_Type="application/json").status, 401)

    def test_page_with_pass_and_headers(self):
        r = self.req("GET", "/", Cf_Access_Jwt_Assertion=self.auth)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.getheader("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", r.getheader("Content-Security-Policy"))

    def test_post_guard_runs_before_any_write(self):
        bad = self.req("POST", "/api/match/123456/nothing", "{}", Cf_Access_Jwt_Assertion=self.auth, Content_Type="text/plain")
        self.assertEqual(bad.status, 403)
        evil = self.req("POST", "/api/match/123456/nothing", "{}", Cf_Access_Jwt_Assertion=self.auth,
                        Content_Type="application/json", Origin="https://evil.example")
        self.assertEqual(evil.status, 403)
        ok = self.req("POST", "/api/match/123456/nothing", "{}", Cf_Access_Jwt_Assertion=self.auth,
                      Content_Type="application/json", Origin=f"http://127.0.0.1:{self.httpd.server_address[1]}")
        self.assertEqual(ok.status, 404)  # passed the guard; unknown action, nothing written


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SaveTrackerTest(unittest.TestCase):
    """The page's optimistic-save bookkeeping (tagger.js), run in Node."""

    def run_js(self, body):
        src = (ts.STATIC / "tagger.js").read_text(encoding="utf-8")
        tracker = src[src.index("/* save-tracker:start */"):src.index("/* save-tracker:end */")]
        r = subprocess.run(["node", "-"], input=tracker + body, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_failed_save_never_erases_or_restores_another_edit(self):
        out = self.run_js("""
          const res = {};
          let t = makeSaveTracker();            // first fails, second succeeds: keep the second
          let a = t.begin("1:5", null), b = t.begin("1:5", "A");
          res.firstFailsSecondOk = [t.done("1:5", a, "A", false), t.done("1:5", b, "B", true)];
          t = makeSaveTracker();                // both fail: back to the original, not to A
          a = t.begin("1:5", "orig"); b = t.begin("1:5", "A");
          res.bothFail = [t.done("1:5", a, "A", false), t.done("1:5", b, "B", false)];
          t = makeSaveTracker();                // first ok, second fails: back to A
          a = t.begin("1:5", null); b = t.begin("1:5", "A");
          res.firstOkSecondFails = [t.done("1:5", a, "A", true), t.done("1:5", b, "B", false)];
          t = makeSaveTracker();                // other rallies are independent
          a = t.begin("1:5", null); b = t.begin("1:6", null);
          res.independent = [t.done("1:5", a, "A", false), t.done("1:6", b, "B", true)];
          t = makeSaveTracker();                // save A, then clear; both fail: back to untagged
          a = t.begin("1:5", null); b = t.begin("1:5", "A");
          res.saveThenClearFail = [t.done("1:5", a, "A", false), t.done("1:5", b, null, false)];
          console.log(JSON.stringify(res));
        """)
        self.assertEqual(out["firstFailsSecondOk"], [None, None])
        self.assertEqual(out["bothFail"], [None, {"restore": "orig"}])
        self.assertEqual(out["firstOkSecondFails"], [None, {"restore": "A"}])
        self.assertEqual(out["independent"], [{"restore": None}, None])
        self.assertEqual(out["saveThenClearFail"], [None, {"restore": None}])

    def test_a_clear_is_never_forgotten(self):
        """Clears, saves and undone clears that overlap, each accepted or refused: the page ends as the server does."""
        out = self.run_js("""
          (async () => {
            const wrong = [], ops = { save: (n) => [{ tag: "T" + n, cleared: null }, ["save", "T" + n]], clear: (n) => [{ tag: null, cleared: "C" + n }, ["clear", "C" + n]],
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
                  if (JSON.stringify(changer.held("k")) !== JSON.stringify(server)) wrong.push([start, plan, ok, page, server]);
                }
            console.log(JSON.stringify({ runs, wrong: wrong.slice(0, 3) }));
          })();
        """)
        self.assertEqual(out, {"runs": 648, "wrong": []})


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DetailsPageTest(unittest.TestCase):
    """Which optional fields the page offers and saves (tagger.js), run in Node."""

    def run_js(self, body):
        src = (ts.STATIC / "tagger.js").read_text(encoding="utf-8")
        block = src[src.index("/* details:start */"):src.index("/* details:end */")]
        r = subprocess.run(["node", "-"], input=block + "console.log(JSON.stringify((() => {" + body + "})()))",
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_same_words_as_the_compiler(self):
        words = self.run_js("return {SERVE_TYPES, RECEIVED, MISSES, ATTACK_TYPES, ATTACK_FROM, POSITIONS, SERVICE_ORDER}")
        for name, values in words.items():
            self.assertEqual(tuple(values), getattr(ts.tag_compile.rally_details, name), name)

    def test_only_what_fits_the_ending_is_saved(self):
        out = self.run_js("""
          const all = { serve: { type: "float", zone: 5, miss: "net" }, received: "overpass", all_attacks: true,
                        end: { type: "spike", from: "left", miss: "out", undefended: true, dig: { player: 4 } },
                        attacks: [{ side: "them", type: "tip", player: 9, dig: { player: 7 } }] };
          const save = (outcome, winner, serving, extra = {}) =>
            detailsToSave({ outcome, player: 7, details: { ...all, ...extra } }, { winner, serving }, 36);
          return { kill: save("kill", "us", "us"), theirs: save("kill", "them", "them"), serveError: save("serve_error", "them", "us"),
                   fault: save("net_fault", "us", "them", { attacks: [], all_attacks: false, serve: {} }),
                   dump: save("kill", "us", "them", { end: { type: "setter_dump" } }).end,
                   freeBall: save("kill", "us", "them", { end: { type: "free_ball", from: "back" } }).end,
                   secondTouch: save("kill", "us", "them", { end: { type: "free_ball", touches: 2 } }).end,
                   cleared: save("kill", "us", "them", { end: { setter: null } }).end };
        """)
        self.assertEqual(out["kill"], {
            "serve": {"type": "float", "zone": 5}, "received": "overpass", "all_attacks": True,
            "end": {"type": "spike", "from": "left", "touches": 3, "setter": 36},  # three touches and our setter by default
            "attacks": [{"side": "them", "type": "tip", "dig": {"player": 7}, "touches": 3}]})
        self.assertEqual(out["theirs"]["end"], {"type": "spike", "from": "left", "touches": 3, "dig": {"player": 4}, "undefended": True})
        self.assertNotIn("received", out["theirs"])
        self.assertEqual(out["serveError"], {"serve": {"type": "float", "miss": "net"}})
        self.assertIsNone(out["fault"])
        self.assertEqual(out["dump"], {"type": "setter_dump", "touches": 2})
        # Somebody set a free ball too, unless it went over earlier.
        self.assertEqual(out["freeBall"], {"type": "free_ball", "from": "back", "touches": 3, "setter": 36})
        self.assertEqual(out["secondTouch"], {"type": "free_ball", "touches": 2})
        self.assertEqual(out["cleared"], {"touches": 3})
        for name in ("kill", "theirs", "serveError"):  # everything the page saves is valid for the compiler
            self.assertEqual(ts.tag_compile.rally_details.clean(out[name]), (out[name], []))

    def test_the_last_attack_noted_is_the_one_that_ended_the_rally(self):
        out = self.run_js("""
          const ours = { side: "us", player: 7, type: "tip" }, theirs = { side: "them", type: "spike", dig: { player: 5 } };
          const both = foldLast([ours, theirs], "kill", "them"), kill = foldLast([theirs, ours], "kill", "us");
          return { both, kill, back: unfold(kill.attacks, "us", { ...kill.end, miss: "net" }, 9),
                   no: [foldLast([theirs], "kill", "us"), foldLast([ours], "net_fault", "us"), foldLast([], "kill", "us"),
                        foldLast([{ ...ours, cover: { player: 5 } }], "kill", "us"),               // blocked, and we kept it up
                        foldLast([{ side: "them", dig: { player: 5, grade: "controlled" } }], "kill", "them"),
                        foldLast([theirs], "block", "us"), foldLast([{ side: "them", block_touch: { player: 5 } }], "attack_error", "us")] };""")
        self.assertEqual(out["both"], {"side": "them", "end": {"type": "spike", "dig": {"player": 5}}, "player": None,
                                       "attacks": [{"side": "us", "player": 7, "type": "tip"}]})
        self.assertEqual((out["kill"]["player"], out["kill"]["end"]), (7, {"type": "tip"}))
        self.assertEqual(out["back"][1], {"side": "us", "player": 9, "type": "tip"})
        self.assertEqual(out["no"], [None] * 7)

    def test_the_rotation_never_says_something_wrong(self):
        """600 played sets, some with rallies missing from the log: what the page says about a rally is always true."""
        out = self.run_js("""
          let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, one = (list) => list[Math.floor(rnd() * list.length)];
          const wrong = []; let said = 0, silent = 0, afterGap = 0, afterName = 0, afterNote = 0;
          for (let game = 0; game < 600; game++) {
            const first = one(["us", "them"]), lineup = { zones: [1, 2, 3, 4, 5, 6], setter: 1, libero: 9, libero_for: 3, first_server: first };
            const subs = [{ out: 2, in: 7, before_rally: 12 }], truth = {}, all = [];
            let zones = [1, 2, 3, 4, 5, 6], serving = first, us = 0, them = 0;
            for (let rally = 1; rally <= 40; rally++) {
              if (rally === 12) zones = zones.map((p) => (p === 2 ? 7 : p));
              const winner = one(["us", "them"]), r = { set: 1, rally, winner, logged: serving, score_us_before: `${us}`, score_them_before: `${them}` };
              truth[rally] = { zones: zones.join(), serving };
              winner === "us" ? us++ : them++;
              Object.assign(r, { score_us_after: `${us}`, score_them_after: `${them}` });
              if (winner === "us" && serving === "them") zones = zones.slice(1).concat(zones[0]);
              serving = winner; all.push(r);
            }
            const from = 2 + Math.floor(rnd() * 30), size = game % 3 ? 1 + Math.floor(rnd() * 5) : 0;
            const rows = all.filter((r) => r.rally < from || r.rally >= from + size);
            rows.forEach((r) => { if (rnd() < 0.1) r.logged = "unknown"; });
            rows.forEach((r, i) => { r.serving = servingOf(r, rows[i - 1], first); if (r.serving !== "unknown" && r.serving !== truth[r.rally].serving) wrong.push(["serving", game, r.rally]); });
            const server = (r) => (truth[r.rally].serving === "us" ? Number(truth[r.rally].zones.split(",")[0]) : null);
            const zone = 1 + Math.floor(rnd() * 6), pick = one(rows).rally, seen = { [pick]: { zone, player: Number(truth[pick].zones.split(",")[zone - 1]) } };
            for (const [named, noted] of [[() => null, {}], [server, {}], [() => null, seen]]) {
              const got = rotations(lineup, subs, rows, named, noted);
              if (noted[pick]) { if (!got[pick]) wrong.push(["noted", game, pick]); afterNote += rows.filter((r) => got[r.rally] && !rotations(lineup, subs, rows, named)[r.rally]).length; }
              for (const r of rows) {
                const x = got[r.rally];
                if (!x) { silent++; if (!size) wrong.push(["silent", game, r.rally]); continue; }
                said++; if (size && r.rally > from) named(r) === null ? afterGap++ : afterName++;
                if (x.zones.join() !== truth[r.rally].zones || (x.server != null && x.server !== x.zones[0])) wrong.push(["zones", game, r.rally]);
              }
            }
          }
          return { wrong: wrong.slice(0, 5), said, silent, afterGap, afterName, afterNote };""")
        self.assertEqual(out["wrong"], [])
        for name in ("said", "silent", "afterGap", "afterName", "afterNote"):  # every case really came up
            self.assertGreater(out[name], 500, name)

    def test_one_player_in_a_zone_places_the_others(self):
        out = self.run_js("""
          const lineup = { zones: [1, 2, 3, 4, 5, 6], setter: 1, libero: 9, libero_for: 3, first_server: "us" };
          const row = (rally, winner, us, them, serving) => ({ rally, winner, serving, score_us_before: us, score_them_before: them,
            score_us_after: us + (winner === "us"), score_them_after: them + (winner === "them") });
          // Rallies 3-7 are missing (3-2), and the score leaves more than one answer.
          const rows = [row(1, "us", 0, 0, "us"), row(2, "them", 1, 0, "us"), row(8, "them", 4, 3, "them"), row(9, "us", 4, 4, "them"), row(10, "us", 5, 4, "us")];
          const show = (seen, subs = []) => Object.fromEntries(Object.entries(rotations(lineup, subs, rows, () => null, seen)).map(([k, x]) => [k, x.zones.join("")]));
          return { none: show({}), later: show({ 9: { zone: 4, player: 6 } }), sub: show({ 9: { zone: 4, player: 7 } }, [{ out: 6, in: 7, before_rally: 10 }, { out: 6, in: 7, before_rally: 9 }]),
                   gone: show({ 9: { zone: 4, player: 8 } }), back: show({ 9: { zone: null, player: null } }), over: show({ 2: { zone: 1, player: 2 } }),
                   middles: [middleInBack([1, 2, 3, 4, 5, 6], 1, "us"), middleInBack([1, 2, 3, 4, 5, 6], 5, "us"), middleInBack([1, 2, 3, 4, 5, 6], 5, "them"),
                             middleInBack([1, null, 3, 4, 5, null], 1, "us"), middleInBack([1, 2, 3, 4, 5, 6], null, "us")] };""")
        start = {"1": "123456", "2": "123456"}
        self.assertEqual(out["none"], start)
        self.assertEqual(out["later"], {**start, "8": "345612", "9": "345612", "10": "456123"})  # both ways from the player seen
        self.assertEqual(out["sub"], {**start, "8": "345612", "9": "345712", "10": "457123"})
        self.assertEqual((out["gone"], out["back"]), (start, start))
        self.assertEqual(out["over"], {"1": "123456", "2": "234561"})  # what somebody saw wins over the score
        # The middle in the back row, unless they serve first or are not chosen yet.
        self.assertEqual(out["middles"], [6, None, 1, None, None])

    def test_corrected_winners_as_the_compiler_has_them(self):
        import random
        rnd, fields = random.Random(5), ("winner", "score_us_before", "score_them_before", "score_us_after", "score_them_after", "serving")
        cases = []
        for _ in range(60):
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
        page = self.run_js(f"""return {json.dumps(cases)}.map(([rows, winners]) => {{ const own = rows.map((r) => ({{ ...r, log: r }}));
          return [correctWinners(own, winners), own.map((r) => ({{ ...r, log: 0, serving: r.logged, logged: 0 }})), correctWinners(own, Object.fromEntries(Object.entries(winners).slice(0, 1)))]; }})""")
        for (rows, winners), (off, got, half) in zip(cases, page):
            by_key = {(1, r["rally"]): {k: str(v) for k, v in r.items()} for r in rows}
            ts.tag_compile.correct_winners(winners, by_key, {})
            self.assertEqual([[str(r[f]) for f in fields] for r in got], [[r[f] for f in fields] for r in by_key.values()])
            self.assertEqual((off, half), ({}, {"1": -1}))

    def test_missing_rallies_the_score_explains(self):
        self.assertEqual(self.run_js("""return [sideOutsMissed("them", 0, 2, "them"), sideOutsMissed("them", 1, 1, "them"),
          sideOutsMissed("us", 1, 1, "us"), sideOutsMissed("them", 2, 0, "us"), sideOutsMissed("us", 2, 3, "them"),
          sideOutsMissed("us", -1, 2, "us")]"""), [0, 1, 1, 1, None, None])

    def test_a_draft_is_changed_only_by_what_somebody_entered(self):
        out = self.run_js("""return [
          essence({ outcome: null, unsure: false, details: {} }) === essence({ outcome: null, unsure: false, details: { serve: {}, end: {} } }),
          essence({ details: {} }) === essence({ details: { serve: { type: undefined }, received_dig: { player: 5 } } }),
          essence({ details: {} }) === essence({ details: { serve: { zone: 5 } } }),
          essence({ server: 5 }) === essence({ server: null }),
          essence({ details: { end: { type: "tip" } } }) === essence({ details: { end: { type: "tip", setter: null } } })]""")
        self.assertEqual(out, [True, True, False, False, False])

    def test_the_moment_of_an_attack(self):
        self.assertEqual(self.run_js("""const rows = [{ t: 12 }, {}, { t: 15.5 }];
          return [momentOf([], null, 11.236, 10, 30), momentOf(rows, {}, 16, 10, 30),
                  momentOf(rows, {}, 15, 10, 30), momentOf(rows, { t: 20 }, 21, 10, 30),   // seen again, or after the last attack
                  momentOf([], null, 30, 10, 30), momentOf([], null, 9, 10, 30), momentOf([], null, null, 10, 30)].map((x) => x ?? null)"""),
                         [11.24, 16, None, None, None, None, None])
        out = self.run_js("""return detailsToSave({ outcome: "kill", player: 7, details: { end: { t: 20 }, attacks: [{ side: "them", t: 12 }, { side: "us" }] } },
          { winner: "us", serving: "us" }, null)""")
        self.assertEqual((out["end"]["t"], out["attacks"][0]["t"], "t" in out["attacks"][1]), (20, 12, False))
        self.assertEqual(ts.tag_compile.rally_details.clean(out), (out, []))
        self.assertEqual(self.run_js("""const f = foldLast([{ side: "us", player: 7, t: 12 }], "kill", "us");
          return [f.end, unfold(f.attacks, "us", f.end, 7)]"""), [{"t": 12}, [{"side": "us", "player": 7, "t": 12}]])

    def test_moments_named_in_a_note(self):
        notes = ["Check 1045.5s.", "Lands around 1044-1045. Shirt 200 or #1045?", "See 17:25.5, not 99:99", "Nothing here at 300 s"]
        early = ["an HS11 player is on the floor at 0.0-1.5 while", "the libero (12) or 13, at 18-16, hits at 19.3 or 21 s"]
        self.assertEqual(self.run_js(f"return {json.dumps(early)}.map((x) => momentsIn(x, 0, 30))"), [
            ["an HS11 player is on the floor at ", 0, "-", 1.5, " while"], ["the libero (12) or 13, at 18-16, hits at ", 19.3, " or ", 21]])
        self.assertEqual(self.run_js(f"return {json.dumps(notes)}.map((x) => momentsIn(x, 1000, 1050))"), [
            ["Check ", 1045.5, "."], ["Lands around ", 1044, "-", 1045, ". Shirt 200 or #1045?"],
            ["See ", 1045.5, ", not 99:99"], ["Nothing here at 300 s"]])

    def test_when_every_detail_is_there(self):
        out = self.run_js("""
          const us = { winner: "us", serving: "us" }, them = { winner: "them", serving: "them" }, serve = { type: "float", zone: 5 };
          const full = { serve, received: "positive", all_attacks: true, end: { type: "spike", from: "left" },
                         attacks: [{ side: "them", type: "tip", from: "left", dig: { player: 5, grade: "controlled" } }] };
          const kill = (details, more) => missingDetails({ outcome: "kill", player: 7, server: 2, details: { ...full, ...details }, ...more }, us, "attack", 36);
          const lost = (end) => missingDetails({ outcome: "kill", reception: { player: 4, grade: "positive" }, details: { serve, all_attacks: true, end: { type: "tip", from: "left", ...end } } }, them, null, 36);
          return { full: kill({}), blockTouch: kill({ attacks: [{ side: "them", type: "tip", from: "left", block_touch: { player: 3 } }] }),
                   dump: kill({ end: { type: "setter_dump" } }), own: kill({}, { player: 36 }),
                   dugByNobody: kill({ attacks: [{ side: "them", type: "tip", from: "left", block_touch: { player: 3 }, dig: { grade: "controlled" } }] }), nothing: missingDetails({ details: {} }, us, null, 36),
                   open: kill({ serve: {}, received: "overpass", all_attacks: false, end: { setter: null }, attacks: [{ side: "them", type: "tip", from: "left", dig: { player: 5 } }, { side: "us" }] }, { player: null, server: null }),
                   lost: [lost({}), lost({ undefended: true }), lost({ dig: { player: 5 } })],
                   receiver: missingDetails({ outcome: "net_fault", details: { serve, all_attacks: true } }, them, null, 36),
                   serveError: [missingDetails({ outcome: "serve_error", server: 2, details: { serve: { type: "float", miss: "net" } } }, { winner: "them", serving: "us" }, "serve", 36),
                                missingDetails({ outcome: "serve_error", details: { serve } }, { winner: "them", serving: "us" }, "serve", 36)],
                   aced: [missingDetails({ outcome: "ace", player: 4, details: { serve } }, them, "reception_opt", 36), missingDetails({ outcome: "ace", details: { serve } }, them, "reception_opt", 36)],
                   unknown: missingDetails({ outcome: "net_fault", details: { all_attacks: true } }, { winner: "us", serving: "unknown" }, null, 36) };""")
        self.assertEqual([out[k] for k in ("full", "blockTouch", "dump", "unknown")], [[]] * 4)
        self.assertEqual(out["nothing"], ["outcome"])
        self.assertEqual((out["own"], out["dugByNobody"]), (["end.setter"], ["0.dig"]))  # nobody sets their own attack
        self.assertEqual(out["open"], ["player", "serve.type", "serve.zone", "server", "received_dig", "0.dig", "1.type", "1.from", "1.player",
                                       "end.type", "end.from", "end.setter", "all_attacks"])
        self.assertEqual(out["lost"], [["end.dig"], [], []])
        self.assertEqual(out["receiver"], ["reception"])
        self.assertEqual(out["serveError"], [[], ["player", "serve.miss"]])
        self.assertEqual(out["aced"], [[], ["player"]])

    def test_the_page_has_every_element_and_text_it_uses(self):
        js, html = ((ts.STATIC / f).read_text(encoding="utf-8") for f in ("tagger.js", "index.html"))
        ids = set(re.findall(r' id="([^"]+)"', html))
        self.assertEqual({x for x in re.findall(r"""\$\("#([A-Za-z]+)""", js) if x not in ids}, set())
        texts = js[js.index("const T = {"):js.index("\n};\n") + 4]
        r = subprocess.run(["node", "-"], input=texts + "console.log(JSON.stringify([Object.keys(T.en), Object.keys(T.ru)]))", capture_output=True, text=True, timeout=30)
        en, ru = json.loads(r.stdout)
        self.assertEqual(set(en), set(ru))
        used = set(re.findall(r'data-i18n(?:-title)?="([^"]+)"', html)) | set(re.findall(r'\bt\("(\w+)"[,)]', js))
        self.assertEqual(used - set(en), set())

    def test_a_ball_straight_back_to_us(self):
        out = self.run_js("""const x = (received) => detailsToSave({ outcome: "net_fault", details: { received, received_dig: { player: 5 } } },
          { winner: "us", serving: "us" }, 36); return [x("overpass"), x("positive")]""")
        self.assertEqual(out, [{"received": "overpass", "received_dig": {"player": 5}}, {"received": "positive"}])
        self.assertEqual(ts.tag_compile.rally_details.clean(out[0]), (out[0], []))

    def test_who_attacks_next_and_the_mirrored_side(self):
        self.assertEqual(self.run_js("""return [nextSide([], "us"), nextSide([], "us", "overpass"), nextSide([], "them"),
          nextSide([{ side: "us" }], "them"), nextSide([{ side: "us", cover: {} }], "them"),
          asSeen("them", "left"), asSeen("us", "left"), asSeen("them", "back"), zonesAsSeen("them")[0]]"""),
                         ["them", "us", "us", "them", "us", "right", "left", "back", 1])

    def test_the_libero_is_on_court_like_in_the_team_sheet(self):
        """Six rotations, serving and receiving: the page and team_sheet.states agree about who is replaced."""
        zones, swaps = [1, 2, 3, 4, 5, 6], 0
        for setter in zones:
            at = zones.index(setter)
            middles = [zones[(at + 2) % 6], zones[(at + 5) % 6]]
            entry = {"zones": zones, "setter": setter, "libero": 9, "libero_for": middles, "substitutions": []}
            for serving in ("us", "them"):
                row = {"set": 1, "rally": 1, "score_us_before": 0, "score_them_before": 0, "score_us_after": 1,
                       "score_them_after": 0, "serving": serving, "winner": "us"}
                sheet = ts.tag_compile.team_sheet.states({**entry, "first_server": serving}, [row])[1]["libero_for"]
                for named in (None, *middles):  # the line-up may name either middle, or nobody
                    lineup = json.dumps({"zones": zones, "setter": setter, "libero": 9, "libero_for": named})
                    page = self.run_js(f"const l = {lineup}; return liberoReplaces(l.zones, coveredByLibero(l), '{serving}')")
                    self.assertEqual(page, sheet, (setter, serving, named))
                swaps += sheet is not None
        self.assertGreaterEqual(swaps, 6)
        self.assertEqual(self.run_js("return coveredByLibero({ zones: [1, 2, 3, 4, 5, 6], setter: 1, libero: null })"), [])

    def test_positions_like_the_compiler(self):
        lineups = [{"set": 1, "zones": [1, 2, 3, 4, 5, 6], "setter": 2, "libero": 9, "libero_for": 4},
                   {"set": 2, "zones": [6, 1, 2, 3, 4, 5], "setter": 3, "libero": None, "libero_for": None}]
        subs = [{"set": 1, "before_rally": 4, "out": 5, "in": 7}]
        told = {"1": "middle", "6": "setter", "7": "outside", "50": "setter"}, {"2": {"5": "setter"}, "4": {"1": "outside"}}
        for match_wide, chosen in ({}, {}), told:
            page = self.run_js("return positionsBySet(" + ", ".join(map(json.dumps, (lineups, subs, match_wide, chosen))) + ")")
            self.assertEqual(page, ts.tag_compile.rally_details.positions_by_set(
                {str(x["set"]): x for x in lineups}, dict(enumerate(subs)), match_wide, chosen))
            self.assertEqual((page["1"]["9"], page["1"]["7"]), ("libero", "outside" if chosen else "opposite"))


class PublishEndpointTest(unittest.TestCase):
    """The page's publish endpoints, with a stand-in for the publish job."""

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
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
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

    def test_publish_flow(self):
        self.assertEqual(self.call("GET", "/api/config")[1]["publish"], True)
        self.assertEqual(self.call("GET", "/api/match/2017474/publish")[1], {"state": "idle"})
        status, _ = self.call("POST", "/api/match/2017474/publish", '{"by": "ZQ"}', **{"Content-Type": "application/json"})
        self.assertEqual(status, 202)
        self.assertEqual(self.pub.started, [("2017474", EMAIL)])
        self.pub.busy = True
        status, data = self.call("POST", "/api/match/2017474/publish", "{}", **{"Content-Type": "application/json"})
        self.assertEqual((status, data["error"]), (409, "busy"))
        # A cross-site request never reaches the job.
        status, _ = self.call("POST", "/api/match/2017474/publish", "{}",
                              **{"Content-Type": "application/json", "Origin": "https://evil.example"})
        self.assertEqual(status, 403)

    def test_tutorial_link_is_always_a_youtube_address(self):
        for value, link in (("https://youtu.be/abcdefghijk?si=x", "https://youtu.be/abcdefghijk"),
                            ("javascript:alert(1)", None), ("", None)):
            self.assertEqual(ts.Tagger(REPO, "2026-27", tutorial=value).tutorial, link)
        self.assertIsNone(self.call("GET", "/api/config")[1]["tutorial"])

    def test_the_server_names_the_author(self):
        self.assertEqual(self.call("GET", "/api/config")[1]["user"], EMAIL)
        saved = []
        with mock.patch.object(ts.Tagger, "append", lambda app, match_id, event: saved.append(event)):
            self.call("POST", "/api/match/2017474/event", '{"type": "remove", "id": "a", "by": "someone@example.org"}',
                      **{"Content-Type": "application/json"})
        self.assertEqual(saved, [{"type": "remove", "id": "a", "by": EMAIL}])
        self.assertEqual(self.call("POST", "/api/match/2017474/event", "[]", **{"Content-Type": "application/json"})[0], 400)

    def test_publishing_off_without_token(self):
        app = ts.Tagger(REPO, "2026-27")
        self.assertIsNone(app.publisher)


class AiPretagTest(unittest.TestCase):
    """AI pre-tags reach the page: per-rally state, per-match counts, a broken file never breaks the page."""

    class Data:
        def __init__(self, root):
            self.root = root

        def current(self):
            return self.root, {"source": "github"}

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.data = self.tmp / "data"
        mid = "2017474"
        rel = Path("data/2026-27/matches") / mid
        shutil.copytree(REPO / rel, self.data / rel)
        self.ai_file = self.data / rel / "ai-tags.jsonl"
        self.app = ts.Tagger(self.tmp / "app", "2026-27", updater=self.Data(self.data))
        self.shirt = self.app.match(mid)["roster"]["numbers"][0]

    def ai(self, rally, confidence):
        return {"type": "rally", "set": 1, "rally": rally, "outcome": "kill", "player": self.shirt, "server": None,
                "reception": None, "t_serve": None, "t_end": None, "source": "ai", "confidence": confidence,
                "doubts": [] if confidence == "high" else [{"field": "player", "note": "check the shirt"}]}

    def test_counts_and_state(self):
        self.ai_file.write_text("\n".join(json.dumps(self.ai(r, c)) for r, c in ((1, "high"), (2, "low"), (3, "low"))))
        work = self.tmp / "app/recordings/work/2017474/tagging"
        work.mkdir(parents=True)
        (work / "tags.jsonl").write_text(json.dumps({"type": "rally", "set": 1, "rally": 3, "outcome": "ace",
                                                     "player": None, "server": None, "reception": None,
                                                     "t_serve": None, "t_end": None, "unsure": False}) + "\n")
        m = self.app.matches()[0]
        self.assertEqual((m["has_ai"], m["ai_high"], m["ai_low"]), (True, 1, 1))  # rally 3 is a person's
        self.assertEqual(m["todo"], m["logged_rallies"] - 3)
        page = self.app.match("2017474")
        self.assertIsNone(page["ai_error"])
        self.assertEqual(sorted(page["ai"]["rallies"]), ["1:1", "1:2", "1:3"])

    def test_video_lengths_survive_a_restart(self):
        videos = self.tmp / "videos"
        videos.mkdir()
        manifest = json.loads((self.data / "data/2026-27/matches/2017474/manifest.json").read_text())
        for i, v in enumerate(manifest["videos"]):
            (videos / f"{i}.mp4").write_text(str(v["duration_seconds"]))
        read = []

        def ffprobe(cmd, **kw):
            read.append(cmd[-1])
            return mock.Mock(stdout=Path(cmd[-1]).read_text())

        with mock.patch.object(ts, "VIDEO_DIR", videos), mock.patch.object(ts.subprocess, "run", ffprobe):
            self.assertNotIn("videos_found", self.app.matches()[0])
            self.assertEqual(read, [])  # the list itself doesn't wait for the files
            expected = {"2017474": len(manifest["videos"])}
            self.assertEqual(self.app.video_files(), expected)
            self.assertEqual(len(read), len(manifest["videos"]))
            ts._durations.clear()  # a restart
            self.assertEqual(self.app.video_files(), expected)
            self.assertEqual(len(read), len(manifest["videos"]))
            (videos / "0.mp4").write_text("1.00")  # another file under the same name
            self.assertEqual(self.app.video_files(), {"2017474": expected["2017474"] - 1})

    def test_broken_file_is_reported_not_fatal(self):
        bad = dict(self.ai(1, "high"), player=999)  # not on the roster
        self.ai_file.write_text(json.dumps(bad) + "\n")
        page = self.app.match("2017474")
        self.assertIn("not on the DWF match roster", page["ai_error"])
        self.assertEqual(page["ai"], {"rallies": {}, "lineups": {}})


class StartupTest(unittest.TestCase):
    def run_main(self, argv, env):
        with redirect_stderr(io.StringIO()) as err:
            code = ts.main(argv, env)
        return code, err.getvalue()

    def test_refuses_public_bind_without_sign_in(self):
        code, err = self.run_main(["--host", "0.0.0.0", "--port", "0"], {})
        self.assertEqual(code, 2)
        self.assertIn("without a sign-in", err)

    def test_refuses_half_or_wrong_access_settings(self):
        for env in ({"TAGGER_ACCESS_DOMAIN": DOMAIN}, {"TAGGER_ACCESS_AUD": AUD},
                    {"TAGGER_ACCESS_DOMAIN": DOMAIN, "TAGGER_ACCESS_AUD": "short"},
                    {"TAGGER_ACCESS_DOMAIN": "evil.example", "TAGGER_ACCESS_AUD": AUD},
                    {"TAGGER_USER": "hs11", "TAGGER_PASSWORD": "the old shared login"}):
            self.assertEqual(self.run_main(["--host", "0.0.0.0", "--port", "0"], env)[0], 2, env)

    def test_publishing_needs_repo_folder_and_login(self):
        self.assertEqual(self.run_main(["--port", "0"], {"GITHUB_TOKEN": "github_pat_x"})[0], 2)
        self.assertEqual(self.run_main(["--port", "0"], {"GITHUB_TOKEN": "github_pat_x", "GITHUB_REPO": "o/r",
                                                         "TAGGER_PUBLISH_DIR": "/tmp/x"})[0], 2)

    def test_loopback_detection(self):
        self.assertTrue(ts.is_loopback("127.0.0.1") and ts.is_loopback("::1") and ts.is_loopback("localhost"))
        self.assertFalse(ts.is_loopback("0.0.0.0") or ts.is_loopback("tagger"))


if __name__ == "__main__":
    unittest.main()
