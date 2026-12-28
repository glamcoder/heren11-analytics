"""Rules of the website view model. Integration cases run on a private copy of this repository."""
import copy
import datetime as dt
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import site_model as sm

REPO = Path(__file__).resolve().parent.parent
NOW = dt.datetime(2026, 12, 21, 12, tzinfo=sm.ZONE)
PROFILE = """# Team
## Shirt numbers and positions
| # | Position / role |
|---|---|
| 36 | mid blocker |
| 45, 54 | diagonal (same person) |
| 200 | libero shirt number |
| 241 | outside hitter; may also wear the libero shirt |
| 262 | diagonal; team captain |

Other text | with a pipe |
"""


def profile(text):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "team-profile.md"
        path.write_text(text, encoding="utf-8")
        return sm.parse_profile(path)


def played_set(*points, score=(10, 25), rotation=None, expected=None):
    rallies, us, them = [], 0, 0
    for i, (serving, winner) in enumerate(points, 1):
        us, them = us + (winner == "us"), them + (winner == "them")
        rallies.append([i, us, them, serving, winner, rotation])

    def rate(side):
        rows = [w for s, w in points if s == side]
        return {"won": rows.count("us"), "attempts": len(rows)}
    return {"number": 1, "score": list(score), "logged": len(points), "expected": expected or len(points), "runs": [],
            "rallies": rallies, "rates": {"sideout": rate("them"), "breakpoint": rate("us")}}


class UnitTest(unittest.TestCase):
    def test_profile_links_and_skill_rules(self):
        players = profile(PROFILE)
        self.assertEqual([p["numbers"] for p in players], [[36], [45, 54], [200], [241], [262]])
        self.assertEqual([p["role"] for p in players], ["middle", "opposite", "libero", "outside", "opposite"])
        index = sm.player_index(players)
        self.assertEqual(index[45], index[54])
        sm.check_one_shirt([36, 45, 102], index, "match 1")
        with self.assertRaisesRegex(sm.SiteModelError, "match 1: shirts 45 and 54"):
            sm.check_one_shirt([54, 36, 45], index, "match 1")
        for row, message in (("| 45/54 | diagonal |", "cannot read"), ("| 36 | setter |", "listed twice")):
            with self.subTest(row=row), self.assertRaisesRegex(sm.SiteModelError, message):
                profile(PROFILE.replace("| 200 |", row + "\n| 200 |"))

        week, match = "/reports/2026-27/2026-W52/report.html", "/matches/2026-27/2017564/report.html"
        for href, page, expected in (
                ("../../../matches/2026-27/2017479/report.html#set2", week, "/matches/2017479/#set2"),
                ("../2017479/report.html", match, "/matches/2017479/"),
                ("../2026-W51/report.html?lang=ru#league", week, "/weeks/2026-w51/?lang=ru#league"),
                ("../../../studio.html", week, "/"),
                ("#next-match", week, "#next-match"),
                ("https://api.nevobo.nl/x", week, "https://api.nevobo.nl/x")):
            self.assertEqual(sm.new_href(href, page), expected)
        with self.assertRaisesRegex(sm.SiteModelError, "no page"):
            sm.new_href("../notes.html", week)

        mk = lambda **rates: {"observed_attempts": 24, "eligible_attempts": 20, "outcomes": {"positive": 14, "difficult": 5, "error": 2},
                              "rates": {k: {"numerator": v, "denominator": 20} for k, v in rates.items()}}
        view = sm.skill_view(mk(positive=14, difficult=5, error=1), "reception", True)
        self.assertEqual([view[k] for k in ("observed", "rated", "good", "play", "bad")], [24, 20, 14, 5, 1])
        with self.assertRaisesRegex(sm.SiteModelError, "do not add up"):
            sm.skill_view(mk(positive=14, difficult=5, error=2), "reception", True)
        restricted = sm.skill_view(mk(positive=14, difficult=5, error=1), "reception", False)
        self.assertEqual([restricted["observed"], restricted["rated"], restricted["good"]], [24, 0, 0])

    def test_set_flow_gaps_and_restricted_runs_only(self):
        raw = {"official_score": [3, 2], "score_timeline": [{"before": [0, 0], "after": [1, 0]}, {"before": [2, 1], "after": [2, 2]}]}
        flow = sm.set_flow(raw, None)
        self.assertEqual(flow["segments"], [[[0, 0], [1, 0]], [[2, 1], [2, 2]]])
        self.assertEqual(flow["unlogged"], [{"from": [1, 0], "to": [2, 1], "board": []}, {"from": [2, 2], "to": [3, 2], "board": []}])
        filled = sm.set_flow(raw, {"timeline": [{"after": a} for a in ([1, 0], [1, 1], [2, 1], [2, 2], [3, 2])]})
        self.assertEqual([g["board"] for g in filled["unlogged"]], [[[[1, 0], [1, 1], [2, 1]]], [[[2, 2], [3, 2]]]])
        conflict = sm.set_flow(raw, {"timeline": [{"after": a} for a in ([2, 2], [2, 3], [2, 4])]})
        self.assertEqual(conflict["unlogged"][-1], {"from": [2, 2], "to": [3, 2], "board": [[[2, 2], [2, 3], [2, 4]]]})
        self.assertEqual(sm.board_paths([[24, 20], [24, 19], [25, 19], [25, 21]]), [[[24, 20]], [[24, 19], [25, 19]], [[25, 21]]])

        usual = {"sideout": {"won": 50, "attempts": 100}, "breakpoint": {"won": 40, "attempts": 100}}
        points = [("them", "them")] * 10
        for s, u, video in ((played_set(*points, rotation="R1"), None, "partial"),
                            (played_set(*points, rotation="R1", expected=20), usual, "partial"),
                            (played_set(), usual, "none")):
            view = sm.set_reasons(s, u)
            self.assertEqual((view["reasons"], view["video"]), ([], video))


class RepositoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name) / "repo"
        subprocess.run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(REPO), str(cls.root)], check=True)
        for name in ("data", "reports"):
            shutil.copytree(REPO / name, cls.root / name)
        for name in ("team-profile.md", "docs/hs11-rotation-reference.md"):
            (cls.root / name).parent.mkdir(exist_ok=True)
            shutil.copy(REPO / name, cls.root / name)
        cls.model = sm.build_model(cls.root, NOW)
        cls.by_id = {m["id"]: m for m in cls.model["matches"]}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def edit(self, name, change):
        path = self.root / name
        raw = path.read_bytes()
        self.addCleanup(path.write_bytes, raw)
        doc = json.loads(raw)
        change(doc)
        path.write_text(json.dumps(doc), encoding="utf-8")

    def edit_rows(self, mid, change):
        def edit(doc):
            for name in ("results", "hs11_results", "fixtures", "hs11_fixtures"):
                doc[name] = [r for r in (change(dict(r)) if sm.match_id_of(r) == mid else r for r in doc[name]) if r]
        self.edit("data/normalized.json", edit)
        model = self.build()
        return model, next((m for m in model["matches"] if m["id"] == mid), None)

    def build(self, now=NOW):
        return sm.build_model(self.root, now)

    def add_fixture(self):
        row = {"home": "MOVE HS 3", "away": sm.TEAM, "date": "2026-12-24T20:00:00+01:00", "status": "gepland",
               "url": "https://api.nevobo.nl/permalink/wedstrijd/9999999", "venue": "Hall"}
        self.edit("data/normalized.json", lambda doc: [doc[k].insert(0, row) for k in ("fixtures", "hs11_fixtures")])
        return row

    def test_public_model_restricted_match_and_validation(self):
        model = copy.deepcopy(self.model)
        model["season_analysis"]["rates"]["sideout"]["won"] = float("nan")
        with self.assertRaisesRegex(sm.SiteModelError, "season_analysis.rates.sideout.won: not a finite"):
            sm.validate_model(model)
        model = copy.deepcopy(self.model)
        model["weeks"].append(model["weeks"][0])
        with self.assertRaisesRegex(sm.SiteModelError, "Duplicate week"):
            sm.validate_model(model)

        public = sm.public_model(self.model)
        self.assertEqual(set(public), {"schema_version", "team", "season", "data_as_of", "league", "matches"})
        self.assertEqual(set(public["league"]), {"standings"})
        self.assertEqual({k for r in public["league"]["standings"] for k in r}, set(sm.PUBLIC_TEAM))
        self.assertEqual({k for m in public["matches"] for k in m}, {*sm.PUBLIC_MATCH, "state"})
        self.assertEqual({m["video"] for m in public["matches"] if m["state"] == "upcoming"}, {None})
        with self.assertRaisesRegex(sm.SiteModelError, "youtube_url must look like"):
            self.edit("data/2026-27/matches/2017479/manifest.json", lambda doc: doc.update(youtube_url="https://example.test/x"))
            self.build()
        self.doCleanups()
        model = copy.deepcopy(self.model)
        model["matches"][0]["withdrawn"], model["matches"][1]["season"] = True, "2025-26"
        self.assertEqual([m["id"] for m in sm.public_model(model)["matches"]], [m["id"] for m in model["matches"][2:]])

        # Current reviews can all be rate-eligible. Exercise a restricted edition explicitly.
        def restrict(doc):
            doc["metrics"]["analytical_eligibility"]["season_rate_aggregation"] = False
            doc["metrics"]["player_analysis"]["rotations"]["eligibility"]["rates_allowed"] = False
            doc["editorial"] = json.loads((REPO / "scripts/fixtures/match-editorial-2017564.json").read_text())
        self.edit("reports/2026-27/matches/2017335.json", restrict)
        restricted = self.build()
        match = next(m for m in restricted["matches"] if m["id"] == "2017335")
        self.assertEqual((match["state"], match["stats"]), ("restricted", None))
        bad_stats = copy.deepcopy(restricted)
        next(m for m in bad_stats["matches"] if m["id"] == "2017335")["stats"] = self.by_id["2017335"]["stats"]
        with self.assertRaisesRegex(sm.SiteModelError, "2017335: stats must not"):
            sm.validate_model(bad_stats)
        for part in [match["analysis"], *match["analysis"]["sets"]]:
            self.assertFalse(set(part) & set(sm.RATE_FIELDS))
        self.assertEqual({r["kind"] for s in match["lost_sets"] for r in s["reasons"]}, {"run"})
        bad_rates = copy.deepcopy(restricted)
        next(m for m in bad_rates["matches"] if m["id"] == "2017335")["analysis"]["sets"][0]["rates"] = {}
        with self.assertRaisesRegex(sm.SiteModelError, "2017335: rates must not"):
            sm.validate_model(bad_rates)
        bad_reason = copy.deepcopy(restricted)
        next(m for m in bad_reason["matches"] if m["id"] == "2017335")["lost_sets"][0]["reasons"] = [{"kind": "receive"}]
        with self.assertRaisesRegex(sm.SiteModelError, "2017335: a restricted match may only name runs"):
            sm.validate_model(bad_reason)

    def test_review_immutability_pinned_provenance_and_roster_privacy(self):
        before479, before564 = self.by_id["2017479"], self.by_id["2017564"]
        self.edit("data/2026-27/matches/2017479/statistics.json", lambda doc: doc["team"]["sideout"].__setitem__("won", doc["team"]["sideout"]["won"] - 1))
        self.edit("data/2026-27/matches/2017564/statistics.json", lambda doc: doc["team"]["observed_set_scores"].__setitem__(0, [31, 33]))
        self.edit("data/2026-27/matches/2017479/player-actions.json", lambda doc: doc.update(note="changed"))
        model = self.build()
        after479 = next(m for m in model["matches"] if m["id"] == "2017479")
        after564 = next(m for m in model["matches"] if m["id"] == "2017564")
        self.assertEqual((after479["newer_data"], after479["analysis"]), (True, before479["analysis"]))
        self.assertEqual((after564["sets"], after564["season_sets"][0]), (before564["sets"], [31, 33]))
        self.assertNotIn("2017479", model["season_analysis"]["tagged_match_ids"])
        # Contacts that are not behind the published statistics leave the season counts; the review keeps its own.
        self.assertEqual(after479["stats"], before479["stats"])
        self.assertNotIn("2017479", [m["id"] for m in model["stats"]["matches"]])

        match = self.by_id["2017474"]
        listed = match["analysis"]["players"]["list"]
        self.assertNotIn(102, [p["number"] for p in listed])
        self.assertEqual(match["analysis"]["players"]["rated_actions"], sum(p["rated"] for p in listed))
        def add_dup(doc):
            players = doc["hs11"]["players"]
            players.append({**next(p for p in players if p["number"] == 54), "number": 45})
            doc["hs11"]["numbers"] = sorted(p["number"] for p in players if p["number"] is not None)
        self.edit("data/2026-27/matches/2017479/roster.json", add_dup)
        with self.assertRaisesRegex(sm.SiteModelError, "match 2017479: shirts 45 and 54"):
            self.build()

        with self.assertRaisesRegex(sm.SiteModelError, "full git history"):
            sm.pinned_file(self.root, "0" * 40, "team-profile.md")
        bundle = self.root / "data/authoring/2026-27/2026-W40.json"
        shutil.copy(next(bundle.parent.glob("*.json")), bundle)
        self.addCleanup(bundle.unlink)
        self.edit("reports/2026-27/weeks/2026-W40.json", lambda doc: doc["editorial"]["overview_blocks"].append(
            {"type": "widget", "widget": "scorecard_fallback"}))
        with self.assertRaisesRegex(sm.SiteModelError, "2026-W40, widget scorecard_fallback: no authoring bundle"):
            self.build()

    def test_clock_corrections_withdrawn_and_malformed_feeds(self):
        fixture = {"id": "9999999", "date": self.add_fixture()["date"]}
        start = dt.datetime.fromisoformat(fixture["date"])
        before, after = self.build(start - dt.timedelta(hours=1)), self.build(start + dt.timedelta(hours=1))
        self.assertEqual((before["home"]["match_week"], before["home"]["next_match_id"]), (True, fixture["id"]))
        self.assertEqual({m["id"]: m["state"] for m in after["matches"]}[fixture["id"]], "awaiting_result")

        model, match = self.edit_rows("2017479", lambda r: {**r, "home_sets": 2, "away_sets": 3})
        self.assertEqual((match["result"], match["result_corrected"]), ([2, 3], True))
        self.assertNotIn("2017479", model["season_analysis"]["rated_match_ids"])

        annul = lambda r: {**{k: v for k, v in r.items() if k not in ("home_sets", "away_sets")}, "status": "uitgesteld"}
        model, match = self.edit_rows("2017479", annul)
        self.assertTrue(match["withdrawn"])
        self.assertNotIn("2017479", model["season_analysis"]["records"]["all"]["match_ids"])

        before_len = len(self.build()["matches"])
        def add_bad(doc):
            row = {"title": "?", "description": "", "status": "gepland", "date": "2027-02-02T20:00:00+01:00"}
            for name in ("fixtures", "hs11_fixtures"):
                doc[name] += [{**row, "url": "https://example.test/9999998"}, {**row, "url": None}]
        self.edit("data/normalized.json", add_bad)
        self.assertEqual(len(self.build()["matches"]), before_len)


if __name__ == "__main__":
    unittest.main()
