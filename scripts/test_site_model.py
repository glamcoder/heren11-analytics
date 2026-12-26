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


class ProfileTest(unittest.TestCase):
    def test_a_row_is_one_player(self):
        players = profile(PROFILE)
        self.assertEqual([p["numbers"] for p in players], [[36], [45, 54], [200], [241], [262]])
        self.assertEqual([p["role"] for p in players], ["middle", "opposite", "libero", "outside", "opposite"])
        self.assertEqual([p["captain"] for p in players], [False] * 4 + [True])
        index = sm.player_index(players)
        self.assertEqual(index[45], index[54])

    def test_unreadable_or_repeated_shirts_fail(self):
        for row, message in (("| 45/54 | diagonal |", "cannot read"), ("| 36 | setter |", "listed twice")):
            with self.subTest(row=row), self.assertRaisesRegex(sm.SiteModelError, message):
                profile(PROFILE.replace("| 200 |", row + "\n| 200 |"))

    def test_unknown_role_is_shown_as_unlisted(self):
        self.assertEqual(profile(PROFILE.replace("mid blocker", "joker"))[0]["role"], "unlisted")

    def test_two_shirts_of_one_player_in_one_match_fail(self):
        index = sm.player_index(profile(PROFILE))
        sm.check_one_shirt([36, 45, 102], index, "match 1")
        with self.assertRaisesRegex(sm.SiteModelError, "match 1: shirts 45 and 54"):
            sm.check_one_shirt([54, 36, 45], index, "match 1")


class LinkTest(unittest.TestCase):
    WEEK, MATCH = "/reports/2026-27/2026-W52/report.html", "/matches/2026-27/2017564/report.html"

    def test_old_links_get_new_urls(self):
        for href, page, expected in (
                ("../../../matches/2026-27/2017479/report.html#set2", self.WEEK, "/matches/2017479/#set2"),
                ("../2017479/report.html", self.MATCH, "/matches/2017479/"),
                ("../2026-W51/report.html?lang=ru#league", self.WEEK, "/weeks/2026-w51/?lang=ru#league"),
                ("../../../studio.html", self.WEEK, "/"),
                ("/matches/2017479/#coaching", self.WEEK, "/matches/2017479/#coaching"),
                ("/weeks/2026-w51/", self.MATCH, "/weeks/2026-w51/"), ("/train/", self.WEEK, "/train/"),
                ("#next-match", self.WEEK, "#next-match"),
                ("https://api.nevobo.nl/x", self.WEEK, "https://api.nevobo.nl/x")):
            with self.subTest(href=href):
                self.assertEqual(sm.new_href(href, page), expected)

    def test_unknown_relative_link_fails(self):
        with self.assertRaisesRegex(sm.SiteModelError, "no page"):
            sm.new_href("../notes.html", self.WEEK)

    def test_links_are_translated_in_fields_and_inline_text(self):
        block = {"href": "../2017479/report.html", "text": {"en": "See [the review](../2017479/report.html) and `code`"}}
        self.assertEqual(sm.translate_links(block, self.MATCH), {
            "href": "/matches/2017479/", "text": {"en": "See [the review](/matches/2017479/) and `code`"}})


class SkillTest(unittest.TestCase):
    def skill(self, **rates):
        return {"observed_attempts": 24, "eligible_attempts": 20, "outcomes": {"positive": 14, "difficult": 5, "error": 2},
                "rates": {k: {"numerator": v, "denominator": 20} for k, v in rates.items()}}

    def test_counts_use_eligible_actions_not_outcome_totals(self):
        view = sm.skill_view(self.skill(positive=14, difficult=5, error=1), "reception", True)
        self.assertEqual([view[k] for k in ("observed", "rated", "good", "play", "bad")], [24, 20, 14, 5, 1])

    def test_inconsistent_counts_fail(self):
        with self.assertRaisesRegex(sm.SiteModelError, "do not add up"):
            sm.skill_view(self.skill(positive=14, difficult=5, error=2), "reception", True)

    def test_only_aces_are_good_serves(self):
        rates = {k: {"numerator": n, "denominator": 10} for k, n in (("ace", 1), ("in_play", 7), ("error", 2))}
        view = sm.skill_view({"observed_attempts": 10, "eligible_attempts": 10, "rates": rates}, "serve", True)
        self.assertEqual([view[k] for k in ("good", "play", "bad")], [1, 7, 2])

    def test_eligible_block_contacts_are_observed_only(self):
        rates = {k: {"numerator": int(k == "touch"), "denominator": 1} for k in ("point", "touch", "error", "no_touch")}
        view = sm.skill_view({"observed_attempts": 3, "eligible_attempts": 1, "rates": rates}, "block", True)
        self.assertEqual(view, {"observed": 3, "rated": 0, "good": 0, "play": 0, "bad": 0, "outcomes": {}})

    def test_no_rates_without_permission(self):
        view = sm.skill_view(self.skill(positive=14, difficult=5, error=1), "reception", False)
        self.assertEqual([view["observed"], view["rated"], view["good"]], [24, 0, 0])


class TrendTest(unittest.TestCase):
    def trend(self, *shares):
        rates = lambda n: {k: {"won": n, "attempts": 100} for k in ("sideout", "breakpoint", "recovery")}
        return sm.build_trend([(str(i), {"rates": rates(n)}) for i, n in enumerate(shares)])

    def test_direction_needs_both_rates_and_enough_matches(self):
        self.assertIsNone(self.trend(50, 60, 70))
        self.assertEqual(self.trend(50, 50, 55, 55)["direction"], "up")
        self.assertEqual(self.trend(55, 55, 50, 50)["direction"], "down")
        self.assertEqual(self.trend(50, 50, 51, 51)["direction"], "unclear")

    def test_first_and_last_matches_do_not_overlap(self):
        trend = self.trend(10, 20, 30, 40, 50, 60, 70)
        self.assertEqual((trend["first"]["match_ids"], trend["last"]["match_ids"]), (["0", "1", "2"], ["4", "5", "6"]))
        self.assertEqual(trend["first"]["sideout"], {"won": 60, "attempts": 300})


class TargetsTest(unittest.TestCase):
    def editorial(self, *rows, column="Target"):
        return {"blocks": [{"type": "drawer", "blocks": [{"type": "table", "columns": ["Metric", "Baseline", {"en": column, "ru": "Цель"}],
                                                          "rows": [[a, "x", b] for a, b in rows]}]}]}

    def test_known_rows_are_read(self):
        report = self.editorial(("Side-out", "≥55%"), ("Immediate recovery", "60%"), ("Break-point", "45%"),
                                ("Conceded run vs MOVE", "≤3"), ("First ten rallies", "4/4"), column="Training target")
        self.assertEqual(sm.report_targets(report), {"sideout": 55, "recovery": 60, "breakpoint": 45, "run": 3})

    def test_other_tables_and_unclear_values_are_ignored(self):
        self.assertEqual(sm.report_targets(self.editorial(("Side-out", "≥55%"), column="Result")), {})
        self.assertEqual(sm.report_targets(self.editorial(("Side-out", "better"), ("Side-out in R1", "50%"))), {})

    def test_an_older_report_is_used_and_named(self):
        weeks = [{"week": f"2026-W{n}", "slug": f"2026-w{n}", "editorial": e} for n, e in
                 ((51, self.editorial(("Side-out", "55%"))), (52, {}))]
        warnings = []
        self.assertEqual(sm.build_training(weeks, warnings)["week"], "2026-w51")
        self.assertIn("2026-W52", warnings[0])
        self.assertIsNone(sm.build_training([weeks[1]], []))


class WeekPlanTest(unittest.TestCase):
    def test_cards_are_sorted_by_accent(self):
        card = lambda accent=None: {"title": "t", "body": "b", **({"accent": accent} if accent else {})}
        grid = lambda *cards: {"type": "card_grid", "cards": list(cards)}
        plan = sm.week_plan({"next_match": {"blocks": [grid(card("warn"), card("good")), grid(card(), card())]}})
        self.assertEqual((len(plan["priorities"]), [c["accent"] for c in plan["outlook"]]), (2, ["warn", "good"]))
        self.assertEqual(sm.week_plan({}), {"priorities": [], "outlook": [], "simple": []})

    def test_a_short_plan_is_passed_on(self):
        plan = [{"action": {"en": "a", "ru": "a"}, "why": {"en": "w", "ru": "w"}}]
        self.assertEqual(sm.week_plan({"plan": plan})["simple"], plan)


def played_set(*points, score=(10, 25), rotation=None, expected=None):
    """A set from (serving, winner) pairs, in the form of site_model.set_view."""
    rallies, us, them = [], 0, 0
    for i, (serving, winner) in enumerate(points, 1):
        us, them = us + (winner == "us"), them + (winner == "them")
        rallies.append([i, us, them, serving, winner, rotation])

    def rate(side):
        rows = [w for s, w in points if s == side]
        return {"won": rows.count("us"), "attempts": len(rows)}
    return {"number": 1, "score": list(score), "logged": len(points), "expected": expected or len(points), "runs": [],
            "rallies": rallies, "rates": {"sideout": rate("them"), "breakpoint": rate("us")}}


class LostSetTest(unittest.TestCase):
    USUAL = {"sideout": {"won": 50, "attempts": 100}, "breakpoint": {"won": 40, "attempts": 100}}
    LOST, WON = ("them", "them"), ("them", "us")

    def kinds(self, s, usual=USUAL):
        return [r["kind"] for r in sm.set_reasons(s, usual)["reasons"]]

    def run_of(self, length, start=0, side="them", bound=False):
        return {"side": side, "length": length, "lower_bound": bound, "from_rally": start + 1, "to_rally": start + length,
                "before": [0, start], "after": [0, start + length]}

    def test_receive_counts_from_three_points_below_usual(self):
        self.assertEqual(sm.set_reasons(played_set(*[self.LOST] * 8, *[self.WON] * 2), self.USUAL)["reasons"],
                         [{"kind": "receive", "won": 2, "attempts": 10, "usual": 5}])
        self.assertEqual(self.kinds(played_set(*[self.LOST] * 7, *[self.WON] * 3)), [])

    def test_only_the_larger_of_receive_and_serve_is_named(self):
        self.assertEqual(self.kinds(played_set(*[self.LOST] * 6, *[("us", "them")] * 12)), ["serve"])

    def test_the_longest_runs_are_named_in_playing_order(self):
        s = played_set(self.LOST, self.WON)
        s["runs"] = [self.run_of(5, 9), self.run_of(4, 20), self.run_of(5, 2), self.run_of(9, 0, side="us")]
        reason, = sm.set_reasons(s, None)["reasons"]
        self.assertEqual((reason["length"], [r["before"] for r in reason["runs"]]), (5, [[0, 2], [0, 9]]))
        s["runs"] = [self.run_of(3)]
        self.assertEqual(self.kinds(s), [])

    def test_rotation_needs_a_clear_and_unshared_deficit(self):
        self.assertEqual(self.kinds(played_set(*[self.LOST] * 4, rotation="R1")), ["rotation"])
        self.assertEqual(self.kinds(played_set(*[self.LOST] * 3, rotation="R1")), [])
        s = played_set(*[self.LOST] * 12)
        for row, name in zip(s["rallies"], ["R1", "R2", "R3"] * 4):
            row[5] = name
        self.assertIsNone(sm.rotation_reason(s["rallies"]))
        self.assertEqual([r["name"] for r in sm.rotation_reason([r for r in s["rallies"] if r[5] != "R3"])["rotations"]], ["R1", "R2"])

    def test_restricted_and_thinly_recorded_sets_name_runs_only(self):
        points = [self.LOST] * 10
        for s, usual, video in ((played_set(*points, rotation="R1"), None, "partial"),
                                (played_set(*points, rotation="R1", expected=20), self.USUAL, "partial"),
                                (played_set(), self.USUAL, "none")):
            with self.subTest(video=video):
                view = sm.set_reasons(s, usual)
                self.assertEqual((view["reasons"], view["video"]), ([], "partial" if s["logged"] else "none"))

    def test_first_to_eight_stops_at_a_gap(self):
        behind, ahead = played_set(*[self.LOST] * 8), played_set(*[self.WON] * 8, score=(25, 20))
        gap = played_set(*[self.LOST] * 8)
        del gap["rallies"][3]
        self.assertEqual(sm.first_to([behind, ahead, gap]), {"us": {"won": 1, "attempts": 1}, "them": {"won": 0, "attempts": 1}})

    def test_points_are_split_by_score_and_result(self):
        view = sm.points_by_result([played_set(*[self.LOST] * 17, self.WON), played_set(self.WON, score=(25, 20))])
        self.assertEqual(view["lost"], {"opening": {"won": 0, "attempts": 8}, "middle": {"won": 0, "attempts": 8},
                                        "closing": {"won": 1, "attempts": 2}})
        self.assertEqual(view["won"]["opening"], {"won": 1, "attempts": 1})


class SetFlowTest(unittest.TestCase):
    RAW = {"official_score": [3, 2], "score_timeline": [
        {"before": [0, 0], "after": [1, 0]}, {"before": [2, 1], "after": [2, 2]}]}

    def test_unlogged_rallies_are_never_joined(self):
        flow = sm.set_flow(self.RAW, None)
        self.assertEqual(flow["segments"], [[[0, 0], [1, 0]], [[2, 1], [2, 2]]])
        self.assertEqual(flow["unlogged"], [{"from": [1, 0], "to": [2, 1], "board": []},
                                            {"from": [2, 2], "to": [3, 2], "board": []}])

    def test_scoreboard_fills_only_unlogged_stretches(self):
        events = [{"after": a} for a in ([1, 0], [1, 1], [2, 1], [2, 2], [3, 2])]
        flow = sm.set_flow(self.RAW, {"timeline": events})
        self.assertEqual([g["board"] for g in flow["unlogged"]], [[[[1, 0], [1, 1], [2, 1]]], [[[2, 2], [3, 2]]]])

    def test_a_different_scoreboard_ending_is_kept(self):
        flow = sm.set_flow(self.RAW, {"timeline": [{"after": a} for a in ([2, 2], [2, 3], [2, 4])]})
        self.assertEqual(flow["unlogged"][-1], {"from": [2, 2], "to": [3, 2], "board": [[[2, 2], [2, 3], [2, 4]]]})

    def test_corrections_cut_the_scoreboard_line(self):
        self.assertEqual(sm.board_paths([[24, 20], [24, 19], [25, 19], [25, 21]]), [[[24, 20]], [[24, 19], [25, 19]], [[25, 21]]])


class PreviewTest(unittest.TestCase):
    def test_places_are_shared_on_equal_points(self):
        points = {"us": 20, "them": 19, "a": 25, "b": 22}
        self.assertEqual(sm.place_after(points, "us", {"us": 5}), [1, 2])
        self.assertEqual(sm.place_after(points, "us", {"us": 2, "them": 3}), [2, 4])
        self.assertEqual(sm.place_after(points, "us", {"them": 5}), [4, 4])


class OpponentNotesTest(unittest.TestCase):
    TEAMS = ["MOVE HS 3", "VVM'63 HS 1", "vc De Where HS 3", "vc De Where HS 4"]

    def notes(self, *titles):
        return sm.opponent_notes([{"type": "card_grid", "cards": [{"title": t} for t in titles]}], self.TEAMS)

    def test_full_names_and_single_team_clubs(self):
        notes = self.notes("VVM\u201963 · next direct rival", "vc De Where HS 4")
        self.assertEqual(set(notes), {"VVM'63 HS 1", "vc De Where HS 4"})
        self.assertEqual(set(self.notes("MOVE HS 3 & VVM'63 HS 1")), {"MOVE HS 3", "VVM'63 HS 1"})

    def test_unclear_titles_are_left_out(self):
        self.assertEqual(self.notes("vc De Where · two teams", "MOVE: uneven receive", "MOVE HS 31"), {})


class RepositoryTest(unittest.TestCase):
    """Behaviour on real published data, checked by rule and not by season totals."""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name) / "repo"
        # Shared objects give access to every pinned source_revision.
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
        """Change one JSON input for this test only."""
        path = self.root / name
        raw = path.read_bytes()
        self.addCleanup(path.write_bytes, raw)
        doc = json.loads(raw)
        change(doc)
        path.write_text(json.dumps(doc), encoding="utf-8")

    def build(self, now=NOW):
        return sm.build_model(self.root, now)

    def add_fixture(self):
        """A league fixture three days after NOW, so the tests outlive the season calendar."""
        row = {"home": "MOVE HS 3", "away": sm.TEAM, "date": "2026-12-24T20:00:00+01:00", "status": "gepland",
               "url": "https://api.nevobo.nl/permalink/wedstrijd/9999999", "venue": "Hall"}

        def change(doc):
            for key in ("fixtures", "hs11_fixtures"):
                doc[key].insert(0, row)
        self.edit("data/normalized.json", change)
        return row

    def test_every_report_and_league_match_has_a_page(self):
        weeks = {p.stem.lower() for p in (REPO / "reports").glob("*/weeks/*.json")}
        self.assertEqual({w["slug"] for w in self.model["weeks"]}, weeks)
        reviews = {p.stem for p in (REPO / "reports").glob("*/matches/*.json")}
        self.assertEqual({m["id"] for m in self.model["matches"] if m["review"]}, reviews)
        self.assertNotIn("2010565", self.by_id)  # a friendly with a match form

    def test_results_from_nevobo_and_sets_from_observed_chronology(self):
        match = self.by_id["2017564"]
        self.assertEqual((match["result"], match["league_points"]), ([2, 3], 2))
        self.assertEqual(match["nevobo_sets"][0], [18, 25])
        self.assertEqual(match["sets"][0], [28, 30])

    def test_restricted_match_keeps_descriptive_rotations(self):
        context = self.by_id["2017335"]["analysis"]["rotation_context"]
        self.assertEqual((context["known"], context["rallies"]), (99, 177))
        self.assertEqual([(s["first_server"], s["start"]) for s in context["sets"][:2]], [("us", "R1"), ("them", "R6")])
        self.assertEqual({k for s in context["sets"] for k in s}, {"number", "first_server", "start", "checkpoints"})

    def test_scoreboard_conflict_of_a_published_review_stays_visible(self):
        # The edition of 2017564 before sets 3 and 4 were completed: 10 rallies, then only the scoreboard.
        revision = "ee800c30f44230dd1df45cadeeaab30de03656fd"
        raw = sm.pinned_file(self.root, revision, "reports/2026-27/matches/2017564.json")
        metrics = json.loads(raw)["metrics"]
        insights = sm.pinned_insights(self.root, metrics, revision)
        third = sm.analysis_view(metrics, insights, None, {}, "review 2017564")["sets"][2]
        self.assertEqual((third["score"], third["board_final"]), ([25, 18], [25, 19]))
        self.assertEqual(third["flow"]["unlogged"][-1]["board"][-1][-1], [25, 19])
        self.assertNotIn([25, 18], [p for path in third["flow"]["unlogged"][-1]["board"] for p in path])

    def test_restricted_match_has_no_rates_anywhere(self):
        match = self.by_id["2017335"]
        self.assertEqual(match["state"], "restricted")
        for part in [match["analysis"], *match["analysis"]["sets"]]:
            self.assertFalse(set(part) & set(sm.RATE_FIELDS))
        season = self.model["season_analysis"]
        for path in (REPO / "data/2026-27/matches").glob("*/statistics.json"):
            if not json.loads(path.read_text())["team"]["analytical_eligibility"]["season_rate_aggregation"]:
                for key in ("rated_match_ids", "rates_by_match", "rotations_by_match"):
                    self.assertNotIn(path.parent.name, season[key])
        self.assertIn("rates", self.by_id["2017479"]["analysis"])

    def test_a_restricted_match_with_rates_is_rejected(self):
        model = copy.deepcopy(self.model)
        next(m for m in model["matches"] if m["id"] == "2017335")["analysis"]["sets"][0]["rates"] = {}
        with self.assertRaisesRegex(sm.SiteModelError, "2017335: rates must not"):
            sm.validate_model(model)

    def test_a_restricted_match_names_only_runs_as_reasons(self):
        lost = self.by_id["2017335"]["lost_sets"]
        self.assertEqual({r["kind"] for s in lost for r in s["reasons"]}, {"run"})
        model = copy.deepcopy(self.model)
        next(m for m in model["matches"] if m["id"] == "2017335")["lost_sets"][0]["reasons"] = [{"kind": "receive"}]
        with self.assertRaisesRegex(sm.SiteModelError, "2017335: a restricted match may only name runs"):
            sm.validate_model(model)

    def test_every_lost_set_with_video_is_explained(self):
        for m in self.model["matches"]:
            lost = [s["number"] for s in (m["analysis"] or {"sets": []})["sets"] if s["score"][0] < s["score"][1]]
            self.assertEqual([s["number"] for s in m["lost_sets"]], lost)
            self.assertTrue(all(len(s["reasons"]) <= 3 for s in m["lost_sets"]))
        fourth = self.by_id["2017479"]["lost_sets"][-1]
        self.assertEqual([r["kind"] for r in fourth["reasons"]], ["receive", "run", "rotation"])
        self.assertEqual(fourth["reasons"][1]["runs"][0]["after"], [0, 9])

    def test_projection_extends_the_pace_of_each_team(self):
        league = self.model["league"]
        for row in league["standings"]:
            expected = row["points"] / row["played"] * league["matches_per_team"]
            self.assertAlmostEqual(league["projected"][row["team"]], expected, delta=0.06)

    def test_match_without_video_is_score_only(self):
        path = self.root / "data/2026-27/matches/2017424/statistics.json"
        raw = path.read_bytes()
        self.addCleanup(path.write_bytes, raw)
        path.unlink()
        reviewed = self.root / "reports/2026-27/matches/2017424.json"
        self.addCleanup(reviewed.write_bytes, reviewed.read_bytes())
        reviewed.unlink()
        match = next(m for m in self.build()["matches"] if m["id"] == "2017424")
        self.assertEqual((match["state"], match["analysis"], match["result"]), ("score_only", None, [3, 2]))

    def test_substitutes_are_left_out_of_lists_notes_and_counts(self):
        raw = json.loads((REPO / "reports/2026-27/matches/2017474.json").read_text())
        self.assertIn("102", raw["editorial"]["players"]["notes"])
        match = self.by_id["2017474"]
        listed = match["analysis"]["players"]["list"]
        self.assertNotIn(102, [p["number"] for p in listed])
        self.assertNotIn("102", match["review"]["editorial"]["players"]["notes"])
        self.assertEqual(match["analysis"]["players"]["rated_actions"], sum(p["rated"] for p in listed))

    def test_matches_without_a_form_are_not_counted_as_absence(self):
        path = self.root / "data/2026-27/matches/2017494/roster.json"
        raw = path.read_bytes()
        self.addCleanup(path.write_bytes, raw)
        path.unlink()
        season = self.build()["season_analysis"]
        self.assertIn("2017494", season["records"]["all"]["match_ids"])
        self.assertNotIn("2017494", season["form_match_ids"])

    def test_registered_players_without_actions_are_not_shown_as_observed(self):
        match = self.by_id["2017479"]
        silent = {p["number"] for p in match["analysis"]["players"]["list"] if not p["observed"]}
        self.assertTrue(silent)
        self.assertLessEqual(silent, {r["number"] for r in match["roster"]})

    def test_two_shirts_are_one_player_with_one_page(self):
        found = [p for p in self.model["players"] if 54 in [p["number"], *p["also"]]]
        self.assertEqual(len(found), 1)
        self.assertEqual({found[0]["number"], *found[0]["also"]}, {45, 54})
        self.assertEqual({a["number"] for a in found[0]["appearances"]}, {45, 54})

    def test_two_shirts_on_one_match_form_fail_the_build(self):
        def add(doc):
            players = doc["hs11"]["players"]
            players.append({**next(p for p in players if p["number"] == 54), "number": 45})
            doc["hs11"]["numbers"] = sorted(p["number"] for p in players if p["number"] is not None)
        self.edit("data/2026-27/matches/2017479/roster.json", add)
        with self.assertRaisesRegex(sm.SiteModelError, "match 2017479: shirts 45 and 54"):
            self.build()

    def test_published_review_stays_frozen(self):
        def change(doc):
            doc["team"]["sideout"]["won"] -= 1
        before = self.by_id["2017479"]
        self.edit("data/2026-27/matches/2017479/statistics.json", change)
        model = self.build()
        after = next(m for m in model["matches"] if m["id"] == "2017479")
        self.assertTrue(after["newer_data"])
        self.assertEqual(after["analysis"], before["analysis"])
        self.assertEqual(model["season_analysis"]["rates"]["sideout"]["won"],
                         self.model["season_analysis"]["rates"]["sideout"]["won"] - 1)

    def test_reviewed_match_keeps_its_own_set_scores(self):
        before = self.by_id["2017564"]
        self.edit("data/2026-27/matches/2017564/statistics.json",
                  lambda doc: doc["team"]["observed_set_scores"].__setitem__(0, [31, 33]))
        model = self.build()
        after = next(m for m in model["matches"] if m["id"] == "2017564")
        self.assertEqual(after["sets"], before["sets"])
        self.assertEqual(after["season_sets"][0], [31, 33])
        self.assertTrue(after["newer_data"])
        points = [m["season_analysis"]["records"]["all"]["points"] for m in (self.model, model)]
        self.assertEqual([b - a for a, b in zip(*points)], [31 - before["sets"][0][0], 33 - before["sets"][0][1]])

    def test_stale_player_statistics_are_withdrawn_from_season_pages(self):
        self.edit("data/2026-27/matches/2017479/player-actions.json", lambda doc: doc.update(note="changed"))
        model = self.build()
        self.assertTrue(any("2017479" in w for w in model["warnings"]))
        self.assertNotIn("2017479", model["season_analysis"]["tagged_match_ids"])
        self.assertFalse(any(a["rated"] for p in model["players"] for a in p["appearances"] if a["match_id"] == "2017479"))
        review = next(m for m in model["matches"] if m["id"] == "2017479")
        self.assertEqual(review["analysis"], self.by_id["2017479"]["analysis"])

    def test_missing_pinned_bundle_fails_instead_of_using_a_newer_one(self):
        # The W40 revision predates authoring bundles; a current bundle for that week must be ignored.
        bundle = self.root / "data/authoring/2026-27/2026-W40.json"
        shutil.copy(next(bundle.parent.glob("*.json")), bundle)
        self.addCleanup(bundle.unlink)
        self.edit("reports/2026-27/weeks/2026-W40.json", lambda doc: doc["editorial"]["overview_blocks"].append(
            {"type": "widget", "widget": "scorecard_fallback"}))
        with self.assertRaisesRegex(sm.SiteModelError, "2026-W40, widget scorecard_fallback: no authoring bundle"):
            self.build()

    def test_weekly_scoreboard_keeps_events_and_both_endings(self):
        week = next(w for w in self.model["weeks"] if w["week"] == "2026-W51")
        widget = next(b for b in sm.find_blocks(week["editorial"], "widget") if b["widget"] == "scorecard_fallback")
        third, fourth = widget["data"]["figures"]
        self.assertEqual((third["final"], third["reference"]), ([25, 19], [25, 18]))
        self.assertEqual((fourth["final"], fourth["reference"]), ([25, 21], [25, 20]))
        self.assertEqual([e[0] for e in third["events"]], list(range(1, 51)))
        self.assertEqual(sum(e[3] == "correction" for e in third["events"]), third["corrections"])

    def test_missing_source_revision_fails(self):
        with self.assertRaisesRegex(sm.SiteModelError, "full git history"):
            sm.pinned_file(self.root, "0" * 40, "team-profile.md")

    def test_unknown_widget_fails_with_its_name(self):
        ctx = {"metrics": {}, "week": "2027-W01", "rows": [], "next": None}
        with self.assertRaisesRegex(sm.SiteModelError, "2027-W01, widget sparkle: unknown widget"):
            sm.widget_data({"type": "widget", "widget": "sparkle"}, ctx)

    def test_every_weekly_widget_in_the_schema_has_data(self):
        import report_verify
        schema = (REPO / "schemas/weekly-editorial.schema.json").read_text()
        source = Path(sm.__file__).read_text()
        for name in report_verify.WEEKLY_WIDGETS:
            self.assertIn(f'"{name}"', schema)
            self.assertIn(f'"{name}"', source)

    def test_match_state_follows_the_clock(self):
        fixture = {"id": "9999999", "date": self.add_fixture()["date"]}
        start = dt.datetime.fromisoformat(fixture["date"])
        before, after = self.build(start - dt.timedelta(hours=1)), self.build(start + dt.timedelta(hours=1))
        self.assertTrue(before["home"]["match_week"])
        self.assertEqual(before["home"]["next_match_id"], fixture["id"])
        state = {m["id"]: m["state"] for m in after["matches"]}
        self.assertEqual(state[fixture["id"]], "awaiting_result")
        self.assertNotEqual(after["home"]["next_match_id"], fixture["id"])

    def test_new_fixture_result_and_player_need_no_code(self):
        row = self.add_fixture()

        def play(doc):
            result = {**row, "status": "gespeeld", "home_sets": 0, "away_sets": 4, "set_scores": [[20, 25]] * 4}
            for key in ("hs11_results", "results"):
                doc[key].append(result)
            for key in ("hs11_fixtures", "fixtures"):
                doc[key].remove(row)
        self.assertEqual(next(m for m in self.build()["matches"] if m["id"] == "9999999")["state"], "upcoming")
        self.edit("data/normalized.json", play)
        path = self.root / "team-profile.md"
        text = path.read_text()
        self.addCleanup(path.write_text, text)
        path.write_text(text.replace("| 277 | mid blocker |", "| 277 | mid blocker |\n| 999 | setter |"))
        model = self.build()
        match = next(m for m in model["matches"] if m["id"] == "9999999")
        self.assertEqual((match["state"], match["result"], match["league_points"]), ("score_only", [4, 0], 5))
        self.assertEqual(match["sets"][0], [25, 20])
        self.assertIn(999, [p["number"] for p in model["players"]])

    def test_reviews_of_an_earlier_season_keep_their_pages(self):
        review = {"metrics": json.loads((REPO / "reports/2026-27/matches/2017479.json").read_text())["metrics"],
                  "roster": None, "analysis": self.by_id["2017479"]["analysis"], "view": {}}
        match = sm.archived_match("2017479", review)
        self.assertEqual(set(match), set(self.by_id["2017479"]))
        self.assertEqual((match["result"], match["state"]), ([1, 3], "analysed"))

    def test_nevobo_correction_is_shown_and_never_blocks_the_site(self):
        def correct(doc):
            for row in doc["results"] + doc["hs11_results"]:
                if sm.match_id_of(row) == "2017479":
                    row["home_sets"], row["away_sets"] = 2, 3
        self.edit("data/normalized.json", correct)
        model = self.build()
        match = next(m for m in model["matches"] if m["id"] == "2017479")
        self.assertEqual((match["result"], match["league_points"], match["result_corrected"]), ([2, 3], 2, True))
        self.assertEqual(match["analysis"], self.by_id["2017479"]["analysis"])  # the review stays frozen
        self.assertNotIn("2017479", model["season_analysis"]["rated_match_ids"])
        self.assertEqual(sum("2017479" in w for w in model["warnings"]), 2)
        self.assertFalse(self.by_id["2017479"]["result_corrected"])

    def edit_rows(self, mid, change):
        def edit(doc):
            for name in ("results", "hs11_results", "fixtures", "hs11_fixtures"):
                doc[name] = [r for r in (change(dict(r)) if sm.match_id_of(r) == mid else r for r in doc[name]) if r]
        self.edit("data/normalized.json", edit)
        model = self.build()
        return model, next((m for m in model["matches"] if m["id"] == mid), None)

    def test_impossible_or_missing_result_waits_and_never_blocks_the_site(self):
        # Without a recording or a review, the only warning is about the result.
        for name in ("data/2026-27/matches/2017494/statistics.json", "reports/2026-27/matches/2017494.json"):
            path = self.root / name
            if path.is_file():
                self.addCleanup(path.write_bytes, path.read_bytes())
                path.unlink()
        for sets in ({"home_sets": 0, "away_sets": 3}, {"home_sets": None, "away_sets": None}):
            model, match = self.edit_rows("2017494", lambda r: {**r, **sets})
            self.assertEqual((match["result"], match["state"]), (None, "awaiting_result"))
            self.assertEqual(sum("2017494" in w for w in model["warnings"]), 1)

    def test_odd_result_of_two_other_teams_never_blocks_the_site(self):
        row = next(r for r in json.loads((self.root / "data/normalized.json").read_text())["results"]
                   if sm.TEAM not in (r["home"], r["away"]) and r["status"] == "gespeeld")
        mid = sm.match_id_of(row)
        model, _ = self.edit_rows(mid, lambda r: {**r, "home_sets": 0, "away_sets": 3})
        self.assertNotIn(mid, [r["id"] for r in model["league"]["results"]])

    def test_review_without_a_nevobo_result_keeps_its_page_outside_the_season(self):
        def annul(row):
            return {**{k: v for k, v in row.items() if k not in ("home_sets", "away_sets")}, "status": "uitgesteld"}
        for change in (annul, lambda row: None):
            model, match = self.edit_rows("2017479", change)
            self.assertTrue(match["withdrawn"])
            self.assertEqual(match["review"], self.by_id["2017479"]["review"])
            self.assertEqual(sum(m["id"] == "2017479" for m in model["matches"]), 1)
            self.assertNotIn("2017479", model["season_analysis"]["records"]["all"]["match_ids"])
            self.assertNotIn("2017479", model["season_analysis"]["rated_match_ids"])
        self.assertFalse(self.by_id["2017479"]["withdrawn"])

    def test_unreadable_nevobo_rows_are_left_out_with_a_warning(self):
        def add(doc):
            row = {"title": "?", "description": "", "status": "gepland", "date": "2027-02-02T20:00:00+01:00"}
            for name in ("fixtures", "hs11_fixtures"):
                doc[name] += [{**row, "url": "https://example.test/9999998"}, {**row, "url": None}]
        self.edit("data/normalized.json", add)
        model = self.build()
        self.assertEqual(len(model["matches"]), len(self.model["matches"]))
        self.assertEqual(len(model["warnings"]), len(self.model["warnings"]) + 2)

    def test_not_finite_numbers_and_duplicates_fail(self):
        model = copy.deepcopy(self.model)
        model["season_analysis"]["rates"]["sideout"]["won"] = float("nan")
        with self.assertRaisesRegex(sm.SiteModelError, "season_analysis.rates.sideout.won: not a finite"):
            sm.validate_model(model)
        model = copy.deepcopy(self.model)
        model["weeks"].append(model["weeks"][0])
        with self.assertRaisesRegex(sm.SiteModelError, "Duplicate week"):
            sm.validate_model(model)

    def test_public_model_holds_nevobo_facts_only(self):
        public = sm.public_model(self.model)
        self.assertEqual(set(public), {"schema_version", "team", "season", "data_as_of", "league", "matches"})
        self.assertEqual(set(public["league"]), {"standings"})
        self.assertEqual({k for r in public["league"]["standings"] for k in r}, set(sm.PUBLIC_TEAM))
        self.assertEqual({k for m in public["matches"] for k in m}, {*sm.PUBLIC_MATCH, "state"})
        self.assertLessEqual({m["state"] for m in public["matches"]}, {"played", "upcoming", "postponed", "awaiting_result"})
        rows = {sm.match_id_of(r): r for r in json.loads((REPO / "data/normalized.json").read_text())["hs11_results"]}
        for m in public["matches"]:
            if m["result"]:  # official set scores, also where the scoreboard differs
                sets = rows[m["id"]]["set_scores"]
                self.assertEqual(m["nevobo_sets"], sets if m["home"] else [s[::-1] for s in sets])

    def test_public_model_leaves_out_older_and_withdrawn_matches(self):
        model = copy.deepcopy(self.model)
        model["matches"][0]["withdrawn"], model["matches"][1]["season"] = True, "2025-26"
        self.assertEqual([m["id"] for m in sm.public_model(model)["matches"]], [m["id"] for m in model["matches"][2:]])

    def test_formations_come_from_the_rotation_reference(self):
        self.assertEqual(set(self.model["formations"]), set(sm.ROTATIONS))
        self.assertIn({"role": "OPP", "x": 20, "y": 14}, self.model["formations"]["R1"]["receive"])


if __name__ == "__main__":
    unittest.main()
