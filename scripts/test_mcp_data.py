"""The data behind the MCP server (apps/mcp): database, answers and the SQL guard. No SDK needed."""
import json
import shutil
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "apps/mcp"))
import queries  # noqa: E402
import store  # noqa: E402

JONAS, CROONENBURG = "2017651", "2017564"


class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        work = cls.folder / "work" / JONAS / "tagging"
        work.mkdir(parents=True)
        (work / "videos.json").write_text(json.dumps({"part1": {"youtube": "xqdA3kAk3IY", "offset": -247.0, "sets": {"1": {"offset": -760.0}}}}))
        cls.warnings = store.build(REPO, cls.folder / "a.db", cls.folder / "work")
        cls.data = queries.Analytics(cls.folder / "a.db", REPO, None, cls.warnings)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def refused(self, name, text, **arguments):
        with self.assertRaises(queries.Problem) as caught:
            getattr(self.data, name)(**arguments)
        self.assertIn(text, str(caught.exception))

    def test_database_agrees_with_the_published_products(self):
        for folder in sorted((REPO / "data").glob("*/matches/*")):
            if not (folder / "statistics.json").is_file():
                continue
            doc = json.loads((folder / "statistics.json").read_text())
            rows = self.data.rows("SELECT * FROM rallies WHERE match_id = ?", [folder.name])
            if not rows:  # held back: then it must be reported
                self.assertTrue(any(folder.name in w for w in self.warnings), folder.name)
                continue
            self.assertEqual(len(rows), doc["team"]["logged_rallies"])
            sideout = doc["team"]["sideout"]
            if sideout:
                stats = self.data.get_rally_stats(match_ids=[folder.name])["total"]
                self.assertEqual((stats["receive_won"], stats["receive_rallies"]), (sideout["won"], sideout["attempts"]), folder.name)

    def test_the_published_data_can_be_read(self):
        # A recording may wait for a check; unreadable is a mistake here or in the data.
        self.assertEqual([w for w in self.warnings if "can't be read" in w], [])

    def test_line_ups_are_six_people_and_match_the_site_counts(self):
        odd = self.data.rows("SELECT match_id, set_no, rally FROM on_court GROUP BY 1, 2, 3 HAVING count(DISTINCT zone) != 6 OR count(DISTINCT shirt) != count(*)")
        self.assertEqual(odd, [])
        site = {(r["match_id"], r["player"]): (r["n"], r["w"]) for r in self.data.rows(
            "SELECT match_id, player, sum(on_rallies) AS n, sum(on_won) AS w FROM player_sets GROUP BY 1, 2 HAVING n > 0")}
        mine = {(r["match_id"], r["player"]): (r["n"], r["w"]) for r in self.data.rows(
            "SELECT match_id, player, count(*) AS n, sum(won) AS w FROM on_court JOIN rallies USING (match_id, set_no, rally) "
            "WHERE player IS NOT NULL GROUP BY 1, 2")}
        # The site also counts sets with a substitution at an unknown score.
        unclear = {r["match_id"] for r in self.data.rows("SELECT match_id FROM substitutions WHERE us IS NULL")}
        mine, site = ({k: v for k, v in x.items() if k[0] not in unclear} for x in (mine, site))
        self.assertEqual(mine, site)

    def test_on_and_off_court_split_the_rallies(self):
        both, on, off = (self.data.get_rally_stats(**k)["total"] for k in ({"group_by": ["lineup"]}, {"on_court": [112]}, {"off_court": [112]}))
        self.assertEqual(on["rallies"] + off["rallies"], both["rallies"])
        self.assertEqual(on["won"] + off["won"], both["won"])
        # 45 and 54 are the same person.
        self.assertEqual(self.data.get_rally_stats(on_court=[45])["total"], self.data.get_rally_stats(on_court=[54])["total"])

    def test_a_player_with_two_shirts_is_one_group(self):
        known = {r["shirt"]: r["player"] for r in self.data.rows("SELECT * FROM shirts")}
        second = {s for s, p in known.items() if s != p}
        self.assertTrue(second)
        by_player = {g["player"]: g["rallies"] for g in self.data.get_rally_stats(group_by=["player"])["groups"]}
        self.assertEqual(by_player[45], self.data.get_rally_stats(on_court=[45])["total"]["rallies"])
        servers = [g["server"] for g in self.data.get_rally_stats(group_by=["server"])["groups"]]
        self.assertEqual(len(servers), len(set(servers)))
        sixes = [{int(s) for s in g["six"].split()} for g in self.data.get_rally_stats(group_by=["lineup"])["groups"]]
        self.assertFalse(second & (set(by_player) | set(servers) | set().union(*sixes)))
        self.assertEqual({len(s) for s in sixes}, {6})

    def test_every_grouping_adds_up(self):
        for name in queries.GROUPS:
            result = self.data.get_rally_stats(match_ids=[JONAS], group_by=[name])
            times = 6 if name == "player" else 1
            self.assertEqual(sum(g["rallies"] for g in result["groups"]), times * result["total"]["rallies"], name)
            self.assertEqual(sum(g["won"] for g in result["groups"]), times * result["total"]["won"], name)

    def test_rally_search_and_video_links(self):
        found = self.data.find_rallies(match_ids=[JONAS], sets=[1], limit=2)
        log = (REPO / f"data/2026-27/matches/{JONAS}/rallies.csv").read_text().splitlines()
        rows = [r for r in store.csv.DictReader(log) if r["set"] == "1"]
        self.assertEqual(found["found"], len(rows))
        start = int(float(rows[0]["t_serve"]) - store.VIDEO_LEAD - 760)
        self.assertEqual((found["rallies"][0]["video_url"], found["rallies"][0]["video_exact"]),
                         (f"https://www.youtube.com/watch?v=xqdA3kAk3IY&t={start}s", 1))
        # The second part has no alignment, so a link would open the wrong moment.
        self.assertEqual(self.data.rows("SELECT count(video_url) AS n FROM rallies WHERE match_id = ? AND set_no = 4", [JONAS])[0]["n"], 0)

    def test_simulation(self):
        now = {r["team"]: r["points"] for r in self.data.league["standings"]}
        match = self.data.rows("SELECT * FROM league_matches WHERE status = 'planned' AND ? IN (home, away) ORDER BY date LIMIT 1", [store.TEAM])
        if not match:  # the season is over: nothing can be assumed any more
            return self.refused("simulate_standings", "still to be played", results=[{"match_id": JONAS, "home_sets": 4, "away_sets": 0}])
        match = match[0]
        result = self.data.simulate_standings([{"match_id": match["match_id"], "home_sets": 3, "away_sets": 2}])
        points = {r["team"]: r["points"] for r in result["table"]}
        self.assertEqual({t: points[t] - now[t] for t in now if points[t] != now[t]}, {match["home"]: 3, match["away"]: 2})
        self.assertEqual(len(result["table"]), len(now))
        self.assertTrue(all(m["date"] <= match["date"] for m in result["not_counted_until_then"]))
        self.refused("simulate_standings", "4-0", results=[{"match_id": match["match_id"], "home_sets": 3, "away_sets": 0}])
        self.refused("simulate_standings", "twice", results=[{"match_id": match["match_id"], "home_sets": 4, "away_sets": 0}] * 2)
        self.refused("simulate_standings", "still to be played", results=[{"match_id": JONAS, "home_sets": 4, "away_sets": 0}])

    def test_standings(self):
        table = self.data.get_standings()["table"]
        self.assertEqual([r["position"] for r in table], list(range(1, len(table) + 1)))
        early = self.data.get_standings(as_of="2026-10-31")["table"]
        self.assertLess(sum(r["played"] for r in early), sum(r["played"] for r in table))
        self.refused("get_standings", "2026-12-18", as_of="yesterday")

    def test_line_up_at_a_score(self):
        start = self.data.get_lineup(CROONENBURG, 1)
        self.assertEqual((start["score"], start["rotation"], start["our_server"], start["libero_on_court"]), ("0-0", "R1", 243, 200))
        self.assertEqual(sorted(start["on_court_by_zone"]), list("123456"))
        self.refused("get_lineup", "no rally that started at 40-0", match_id=CROONENBURG, set_no=1, score_us=40, score_them=0)

    def test_unclear_requests_are_explained(self):
        self.refused("get_team", "several teams", team="de where")
        self.refused("get_rally_stats", "no HS11 player wears #999", on_court=[999])
        self.refused("get_rally_stats", "has no rally data", match_ids=["2010565"])
        self.refused("get_rally_stats", "group_by", group_by=["moon"])
        self.refused("find_rallies", "needs contact_skill", contact_result="kill")
        self.refused("get_match", "list_matches", match_id="1")

    def test_a_selection_without_rallies_is_an_answer(self):
        for filters in ({"min_score": 90}, {"on_court": [112], "off_court": [112]}, {"match_ids": [JONAS], "sets": [5]}):
            for group in (None, ["rotation"], ["player"]):
                result = self.data.get_rally_stats(group_by=group, **filters)
                self.assertEqual((result["total"]["rallies"], result["total"]["won"], result["groups"]), (0, 0, []))
                self.assertIn("No logged rally", " ".join(result["notes"]))
        self.assertEqual(self.data.find_rallies(min_score=90)["rallies"], [])

    def test_reports(self):
        listed = self.data.search_reports()["reports"]
        self.assertEqual(len(listed), len(list((REPO / "reports/2026-27").glob("*/*.json"))))
        self.assertTrue(self.data.search_reports(query="приём", language="ru")["reports"])
        self.assertEqual(self.data.search_reports(query='"" OR (')["reports"][:1], self.data.search_reports(query="or")["reports"][:1])
        body = self.data.search_reports(report_id=f"match:{CROONENBURG}")["report"]["body"]
        self.assertIn("59/109", body)

    def test_no_opponent_players_and_no_private_fields(self):
        ours = Counter()
        for path in (REPO / "data").glob("*/matches/*/player-actions.json"):
            ours.update(a["side"] for r in json.loads(path.read_text())["rallies"] for a in r["actions"])
        self.assertGreater(ours["them"], 0)
        self.assertLessEqual(self.data.rows("SELECT count(*) AS n FROM contacts")[0]["n"], ours["us"])
        columns = {c for _, cols in store.SCHEMA.values() for c in cols}
        self.assertFalse(columns & {"name", "side", "aligned_by", "email", "note"})

    def test_sql_reads_only_the_described_tables(self):
        self.assertEqual(self.data.query_data("WITH a AS (SELECT count(*) AS n FROM rallies) SELECT n > 0 FROM a")["rows"], [[1]])
        for sql in ("DELETE FROM rallies", "SELECT * FROM sqlite_master", "SELECT * FROM pragma_database_list", "PRAGMA table_info(rallies)",
                    "ATTACH '/etc/passwd' AS x", "CREATE TABLE x (a)", "SELECT * FROM reports_fts_data", "SELECT zeroblob(9)",
                    "SELECT 1; SELECT 2", "SELECT load_extension('x')", ""):
            with self.subTest(sql), self.assertRaises(queries.Problem):
                self.data.query_data(sql)
        try:  # Over the length limit, newer SQLite raises and older SQLite gives NULL. Neither builds the string.
            self.assertEqual(self.data.query_data("SELECT printf('%.*c', 900000000, 'x')")["rows"], [[None]])
        except queries.Problem as problem:
            self.assertIn("too big", str(problem))
        self.refused("query_data", "longer than", sql="WITH RECURSIVE a(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM a) SELECT count(*) FROM a")
        # One slow function call can't be interrupted inside SQLite.
        slow = "SELECT sum(instr(printf('%.*c', 190000, 'a'), printf('%.*c', 90000, 'a') || rally)) FROM rallies"
        started = time.monotonic()
        self.refused("query_data", "longer than", sql=slow)
        self.assertLess(time.monotonic() - started, queries.SQL_SECONDS + 3)
        wide = self.data.query_data("SELECT " + ", ".join(["printf('%.*c', 190000, 'a')"] * 50) + " FROM rallies")
        self.assertEqual((wide["rows"], len(wide["notes"])), ([], 1))
        cut = self.data.query_data("SELECT * FROM contacts")
        self.assertEqual(len(cut["rows"]), queries.SQL_ROWS)
        self.assertTrue(cut["notes"])
        self.assertLess(len(json.dumps(self.data.query_data("SELECT body FROM reports"))), 2 * queries.SQL_CHARS * 6)
        for table, (_, cols) in store.SCHEMA.items():
            self.assertEqual(self.data.query_data(f"SELECT * FROM {table} LIMIT 1")["columns"], list(cols))


def copy_data(root):
    for name in ("data", "reports"):
        shutil.copytree(REPO / name, root / name)
    shutil.copy(REPO / "team-profile.md", root)
    return root / f"data/2026-27/matches/{JONAS}"


class BrokenDataTest(unittest.TestCase):
    def build(self, change):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        change(root, copy_data(root))
        warnings = store.build(root, root / "a.db")
        return queries.Analytics(root / "a.db", root, None, warnings), warnings

    def test_one_broken_match_does_not_hide_the_others(self):
        def change(root, folder):
            (folder / "team-sheet.json").write_text("{broken")
            (root / "reports/2026-27/weeks/2026-W50.json").write_text("{}")
        data, warnings = self.build(change)
        self.assertTrue(any(JONAS in w for w in warnings))
        self.assertTrue(any("2026-W50" in w for w in warnings))
        counts = {r["match_id"]: r["n"] for r in data.rows("SELECT match_id, count(*) AS n FROM rallies GROUP BY 1")}
        self.assertNotIn(JONAS, counts)
        self.assertIn(CROONENBURG, counts)
        self.assertEqual(data.rows("SELECT has_rallies FROM matches WHERE match_id = ?", [JONAS])[0]["has_rallies"], 0)

    def test_a_recording_newer_than_its_statistics_waits(self):
        def change(_root, folder):
            path = folder / "manifest.json"
            path.write_text(json.dumps({**json.loads(path.read_text()), "changed": True}))
        data, warnings = self.build(change)
        self.assertTrue(any(JONAS in w and "not updated yet" in w for w in warnings))
        self.assertEqual(data.rows("SELECT count(*) AS n FROM rallies WHERE match_id = ?", [JONAS])[0]["n"], 0)
        self.assertGreater(data.rows("SELECT count(*) AS n FROM rallies")[0]["n"], 0)

    def test_a_substitution_without_a_score_leaves_the_line_up_unknown(self):
        def change(_root, folder):
            sheet = json.loads((folder / "team-sheet.json").read_text())
            self.assertTrue(sheet["sets"]["1"]["substitutions"])
            for sub in sheet["sets"]["1"]["substitutions"]:
                sub["at_score"] = None
            (folder / "team-sheet.json").write_text(json.dumps(sheet))
        data, _ = self.build(change)
        result = data.get_rally_stats(match_ids=[JONAS], sets=[1], group_by=["player"])
        self.assertEqual((result["total"]["rallies"], result["groups"]), (0, []))
        self.assertIn("line-up unknown in 50", " ".join(result["notes"]))
        self.assertEqual(data.get_rally_stats(match_ids=[JONAS], sets=[1])["total"]["rallies"], 50)

    def test_missing_player_counts_are_said(self):
        def change(_root, folder):
            path = folder / "player-actions.json"
            path.write_bytes(path.read_bytes() + b"\n")
        data, _ = self.build(change)
        result = data.get_player_stats(match_ids=[JONAS])
        self.assertEqual(result["players"], [])
        self.assertIn("player counts missing", " ".join(result["notes"]))
        self.assertIn("rotation unknown in 181", " ".join(data.get_rally_stats(match_ids=[JONAS], group_by=["rotation"])["notes"]))


if __name__ == "__main__":
    unittest.main()
