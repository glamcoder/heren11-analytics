import copy
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import tag_compile as tc
import team_sheet as ts

REPO = Path(__file__).resolve().parent.parent


def entry(**kw):
    e = {"zones": [1, 2, 3, 4, 5, 6], "setter": 1, "libero": 9, "libero_for": [3, 6],
         "first_server": "us", "camera_corner": "left", "substitutions": []}
    return {**e, **kw}


def sheet(**sets):
    return {"schema_version": "1.0", "season": "2026-27", "match_id": "123", "source": "team",
            "confirmed_on": "2026-12-22", "kit": {"us": "black", "libero": "green", "them": None},
            "sets": {k[1:]: v for k, v in sets.items()} or {"1": entry()}}


def rows(points, first="us", start=(0, 0), set_no="1"):
    out, score, serving = [], list(start), first
    for w in points:
        before = list(score)
        score[w == "t"] += 1
        winner = "them" if w == "t" else "us"
        out.append({"set": set_no, "rally": str(sum(score)), "serving": serving, "winner": winner, "video_id": "part1",
                    "score_us_before": str(before[0]), "score_them_before": str(before[1]),
                    "score_us_after": str(score[0]), "score_them_after": str(score[1]),
                    "t_serve": "", "t_score_change": str(100.0 + 20 * sum(score))})
        serving = winner
    return out


class ValidateTest(unittest.TestCase):
    def test_accepts(self):
        ts.validate(sheet(), "123")
        ts.validate(sheet(s1=entry(libero=None, libero_for=[])), "123")

    def test_rejects(self):
        for bad in (entry(zones=[1, 2, 3, 4, 5, 5]), entry(setter=8), entry(libero=1), entry(first_server="unknown"),
                    entry(camera_corner="roof"), entry(libero_for=[7]), entry(libero=None),
                    entry(substitutions=[{"out": 8, "in": 7, "at_score": [1, 1]}]),
                    entry(substitutions=[{"out": 1, "in": 2, "at_score": [1, 1]}]),
                    entry(substitutions=[{"out": 1, "in": 9, "at_score": [1, 1]}]),
                    entry(substitutions=[{"out": 1, "in": 7, "at_score": [5, 5]}, {"out": 7, "in": 1, "at_score": [4, 6]}]),
                    {**entry(), "note": "text"}):
            with self.assertRaises(ts.SheetError, msg=bad):
                ts.validate(sheet(s1=bad), "123")

    def test_no_free_text_can_reach_the_public_file(self):
        for kit in ("Jan de Vries", "black, worn by Jan", "a" * 31, "#7"):
            doc = sheet()
            doc["kit"]["us"] = kit
            with self.assertRaises(ts.SheetError):
                ts.validate(doc)

    def test_roster(self):
        roster = {"numbers": [1, 2, 3, 4, 5, 6, 9], "liberos": [9]}
        ts.validate(sheet(), "123", roster)
        with self.assertRaisesRegex(ts.SheetError, "not on the DWF"):
            ts.validate(sheet(s1=entry(zones=[1, 2, 3, 4, 5, 8], libero_for=[3])), "123", roster)

    def test_returning_player(self):
        ts.validate(sheet(s1=entry(substitutions=[{"out": 4, "in": 7, "at_score": [3, 2]}, {"out": 7, "in": 4, "at_score": [9, 9]}])))


class StatesTest(unittest.TestCase):
    def test_rotates_only_when_we_win_on_their_serve(self):
        st = ts.states(entry(), rows("uttuu"))
        self.assertEqual([st[n]["server"] for n in range(1, 6)], [1, 1, None, None, 2])
        self.assertEqual([st[n]["rotation"] for n in range(1, 6)], ["R1", "R1", "R1", "R1", "R2"])

    def test_passing_line_and_libero(self):
        # Setter 1, outsides 2 and 5, middles 3 and 6, opposite 4 (service order from the setter).
        st = ts.states(entry(), rows("tt"))
        self.assertEqual(st[2]["passing_left_to_right"], [5, 9, 2])
        self.assertEqual(st[2]["libero_for"], 6)
        self.assertIsNone(st[1]["passing_left_to_right"])

    def test_serving_middle_is_not_replaced(self):
        st = ts.states(entry(zones=[6, 1, 2, 3, 4, 5]), rows("t"))
        self.assertEqual((st[1]["server"], st[1]["libero_for"]), (6, None))

    def test_non_standard_order_gives_no_roles(self):
        st = ts.states(entry(libero_for=[2, 5]), rows("tt"))
        self.assertIsNone(st[2]["roles"])
        self.assertIsNone(st[2]["passing_left_to_right"])

    def test_substitution_from_its_score(self):
        st = ts.states(entry(substitutions=[{"out": 1, "in": 7, "at_score": [1, 0]}]), rows("uuttu"))
        self.assertEqual([st[n]["server"] for n in (1, 2, 3)], [1, 7, 7])
        self.assertEqual(st[2]["rotation"], "R1")  # the setter's place, whoever stands there

    def test_unknown_substitution_time_blanks_the_slot(self):
        st = ts.states(entry(substitutions=[{"out": 1, "in": 7, "at_score": None}]), rows("uu"))
        self.assertIsNone(st[1]["server"])
        self.assertEqual(st[1]["zones"], [None, 2, 3, 4, 5, 6])

    def test_stops_at_a_gap(self):
        self.assertEqual(sorted(ts.states(entry(), rows("ut") + rows("tt", "them", (3, 1)))), [1, 2])

    def test_first_server_conflict(self):
        with self.assertRaisesRegex(ts.SheetError, "served first"):
            ts.states(entry(first_server="them"), rows("u"))


class TaggerTest(unittest.TestCase):
    subbed = entry(substitutions=[{"out": 4, "in": 7, "at_score": [2, 1]}])

    def test_events(self):
        ev = ts.tag_events(sheet(s1=self.subbed), rows("utuu"))
        self.assertEqual(ev["lineups"]["1"]["libero_for"], 6)
        self.assertEqual([s["before_rally"] for s in ev["subs"].values()], [4])
        for e in [*ev["lineups"].values(), *ev["subs"].values()]:
            tc.validate_event(e)

    def test_untimed_substitution_gives_no_events(self):
        untimed = entry(substitutions=[{"out": 4, "in": 7, "at_score": None}])
        self.assertEqual(ts.tag_events(sheet(s1=untimed), rows("u")), {"lineups": {}, "subs": {}})

    def test_a_person_wins_and_a_repeated_sub_counts_once(self):
        ev = ts.tag_events(sheet(s1=self.subbed), rows("utuu"))
        own = {"type": "sub", "id": "a", "set": 1, "before_rally": 4, "out": 4, "in": 7}
        self.assertEqual(list(tc.with_sheet(tc.replay([json.dumps(own)]), ev)["subs"]), ["a"])
        mine = dict(ev["lineups"]["1"], zones=[6, 5, 4, 3, 2, 1], source=None)
        state = tc.with_sheet(tc.replay([json.dumps(mine)]), ev)
        self.assertEqual((state["lineups"]["1"]["zones"][0], state["subs"]), (6, {}))

    def test_anchor_says_told_not_seen(self):
        rs = rows("u")
        a = tc.anchor_for(ts.tag_events(sheet(), rs)["lineups"]["1"], {1: rs[0]})
        self.assertEqual((a["start_rotation"]["label"], a["start_rotation"]["source"], a["start_rotation"]["evidence"]["basis"]),
                         ("R1", "derived", "verified_lineup"))


class StoreTest(unittest.TestCase):
    """Questions, answers and compile on a copy of a published match."""
    mid = "2017474"
    answers = {"kit": {"us": "black/red"}, "sets": {"1": entry(
        zones=[63, 102, 117, 121, 54, 112], setter=102, libero=200, libero_for=[63, 121], first_server="them")}}

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        rel = Path("data/2026-27/matches") / self.mid
        shutil.copytree(REPO / rel, self.root / rel)
        (self.root / rel / ts.NAME).unlink(missing_ok=True)
        self.folder = self.root / rel

    def test_ask_store_ask_less(self):
        self.assertEqual(ts.questions(self.root, "2026-27", self.mid)["sets_to_ask"], ["1", "2", "3", "4", "5"])
        ts.save(self.root, "2026-27", self.mid, copy.deepcopy(self.answers))
        q = ts.questions(self.root, "2026-27", self.mid)
        self.assertEqual((q["sets_to_ask"], q["complete"]), (["2", "3", "4", "5"], False))
        self.assertEqual(ts.load(self.folder / ts.NAME)["kit"], {"us": "black/red", "libero": None, "them": None})

    def test_impossible_substitution_score(self):
        bad = copy.deepcopy(self.answers)
        bad["sets"]["1"]["substitutions"] = [{"out": 54, "in": 262, "at_score": [20, 0]}]
        with self.assertRaisesRegex(ts.SheetError, "never"):
            ts.save(self.root, "2026-27", self.mid, bad)
        self.assertFalse((self.folder / ts.NAME).exists())

    def test_sheet_agrees_with_the_servers_people_tagged(self):
        ts.save(self.root, "2026-27", self.mid, copy.deepcopy(self.answers))
        roster = tc.load_roster(self.root, "2026-27", self.mid)
        _, _, rs = ts._match(self.root, "2026-27", self.mid)
        st = ts.all_states(ts.load(self.folder / ts.NAME, self.mid, roster), rs)
        self.assertEqual(len(st), 47)
        self.assertEqual([st[f"1:{n}"]["server"] for n in (5, 6, 8, 9, 10, 11, 16)], [102, 102, 117, 117, 117, 117, 54])

    def test_compiles(self):
        ts.save(self.root, "2026-27", self.mid, copy.deepcopy(self.answers))
        (self.folder / tc.MARKS).write_text(json.dumps(
            {"rallies": {}, "lineups": {"1": "2026-12-20T10:00:00+00:00"}}))
        # A line-up a person entered was published for set 1: the sheet does not replace it.
        self.assertEqual(tc.build_candidate(self.root, "2026-27", self.mid)[1]["lineups"], 0)
        (self.folder / tc.MARKS).unlink()
        cand, report = tc.build_candidate(self.root, "2026-27", self.mid)
        self.assertEqual((report["lineups"], report["sheet_error"]), (1, None))
        anchors = json.loads((cand / "player-evidence/anchors.json").read_text())
        self.assertEqual(anchors["sets"]["1"]["start_rotation"]["label"], "R6")
        r = subprocess.run(["python3", str(REPO / ".agents/skills/volleyball-match-analysis/scripts/export_helper.py"),
                            "validate", str(cand)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(r.returncode, (0, 3), r.stderr)

    def test_broken_sheet_never_blocks_tags(self):
        (self.folder / ts.NAME).write_text("{}")
        _, report = tc.build_candidate(self.root, "2026-27", self.mid)
        self.assertIn("needs exactly", report["sheet_error"])

    # ---------------------------------------- what people enter in the tagger
    def enter(self, *events):
        """Compile these tagger events; returns (the candidate's sheet or None, its marks, the report)."""
        log = self.root / "recordings/work" / self.mid / "tagging/tags.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        cand, report = tc.build_candidate(self.root, "2026-27", self.mid)
        path = cand / ts.NAME
        return (json.loads(path.read_text()) if path.is_file() else None), json.loads((cand / tc.MARKS).read_text())["sheets"], report

    def six(self, at, **kw):
        return {"type": "lineup", "set": 1, "zones": [63, 102, 117, 121, 54, 112], "setter": 102, "libero": 200, "libero_for": 63,
                "first_server": "them", "video_id": "part1", "time": 672.24, "by": "someone@example.com", "at": at, **kw}

    def change(self, at, n=10, out=54, into=262, id="s1"):
        return {"type": "sub", "id": id, "set": 1, "before_rally": n, "out": out, "in": into, "by": "someone@example.com", "at": at}

    def keep(self, sheet, marks):
        """As if this candidate was merged."""
        (self.folder / ts.NAME).write_text(json.dumps(sheet), encoding="utf-8")
        published = json.loads((self.folder / tc.MARKS).read_text())
        (self.folder / tc.MARKS).write_text(json.dumps({**published, "sheets": marks}), encoding="utf-8")

    def without_marks(self):
        published = json.loads((self.folder / tc.MARKS).read_text())
        published.pop("sheets", None)
        (self.folder / tc.MARKS).write_text(json.dumps(published), encoding="utf-8")

    T = "2026-12-27T10:0{}:00+00:00".format

    def test_entered_six_and_substitution_reach_the_sheet(self):
        self.without_marks()
        _, _, rs = ts._match(self.root, "2026-27", self.mid)
        row = next(r for r in rs if (r["set"], r["rally"]) == ("1", "10"))
        doc, marks, report = self.enter(self.six(self.T(1)), self.change(self.T(2)))
        self.assertEqual(doc["sets"], {"1": entry(
            zones=[63, 102, 117, 121, 54, 112], setter=102, libero=200, libero_for=[63, 121], first_server="them", camera_corner=None,
            substitutions=[{"out": 54, "in": 262, "at_score": [int(row["score_us_before"]), int(row["score_them_before"])]}])})
        self.assertEqual((marks, report["sheet_skipped"]), ({"1": self.T(2)}, []))
        self.assertNotIn("someone", json.dumps(doc))

    def test_a_correction_stays_until_the_set_changes_in_the_tagger(self):
        self.without_marks()
        log = [self.six(self.T(1)), self.change(self.T(2))]
        doc, marks, _ = self.enter(*log)
        doc["sets"]["1"]["camera_corner"] = "left"
        doc["sets"]["1"]["substitutions"] = []
        self.keep(doc, marks)
        self.assertEqual(self.enter(*log)[0], doc)
        again = self.enter(*log, self.change(self.T(3), out=117, into=273, id="s2"))[0]["sets"]["1"]
        self.assertEqual(([x["in"] for x in again["substitutions"]], again["camera_corner"]), ([262, 273], "left"))

    def test_taking_back(self):
        self.without_marks()
        log = [self.six(self.T(1)), self.change(self.T(2)), self.six(self.T(3), set=2, zones=[102, 117, 121, 54, 112, 63], first_server="us")]
        doc, marks, _ = self.enter(*log)
        self.assertEqual(sorted(doc["sets"]), ["1", "2"])
        self.keep(doc, marks)
        fewer = self.enter(*log, {"type": "remove", "id": "s1", "at": self.T(4)})[0]
        self.assertEqual(fewer["sets"]["1"]["substitutions"], [])
        log.append({"type": "remove", "id": "lineup:1", "at": self.T(5)})
        self.assertEqual(sorted(self.enter(*log)[0]["sets"]), ["2"])
        # The page and the compile stop using the stored six at once, before it is sent.
        roster = tc.load_roster(self.root, "2026-27", self.mid)
        sheet, _ = tc.load_sheet(self.folder / ts.NAME, self.mid, roster, ts._match(self.root, "2026-27", self.mid)[2])
        left = tc.without_taken_back(sheet, tc.replay(map(json.dumps, log)), {"sheets": marks})
        self.assertEqual((sorted(left["lineups"]), left["subs"]), (["2"], {}))
        # One that the team gave, and never came from the tagger, stays.
        self.assertEqual(sorted(tc.without_taken_back(sheet, tc.replay(map(json.dumps, log)), {})["lineups"]), ["1", "2"])
        log.append({"type": "remove", "id": "lineup:2", "at": self.T(6)})
        self.assertIsNone(self.enter(*log)[0])

    def test_what_does_not_fit_is_reported_and_never_blocks(self):
        self.without_marks()
        doc, marks, report = self.enter(self.six(self.T(1)), self.change(self.T(2), out=273, into=262))
        self.assertEqual((doc, marks, len(report["sheet_skipped"])), (None, {}, 1))
        self.assertIn("#273 is not on court", report["sheet_skipped"][0])
        doc, marks, report = self.enter(self.change(self.T(2)))
        self.assertEqual((doc, marks, report["sheet_skipped"]), (None, {}, ["set 1: substitutions need a starting six"]))

    def test_a_substitution_added_to_a_six_the_team_gave(self):
        self.without_marks()
        ts.save(self.root, "2026-27", self.mid, copy.deepcopy(self.answers))
        doc, _, _ = self.enter(self.change(self.T(1)))
        self.assertEqual([x["in"] for x in doc["sets"]["1"]["substitutions"]], [262])
        self.assertEqual(doc["kit"]["us"], "black/red")

    def test_an_open_pull_request_keeps_its_sets(self):
        given = {"1": entry(), "2": entry()}
        side = lambda sheet, marks={}: {"rows": {}, "records": {}, "anchors": {}, "sheet": sheet, "kit": {},
                                        "marks": {"rallies": {}, "lineups": {}, "sheets": marks}}
        start = side({"1": entry()})
        self.assertEqual(tc.carry_over(start, side(given, {"2": self.T(1)}), start)["sheets"], {"2": {"id": self.T(1), "entry": entry()}})
        self.assertEqual(tc.carry_over(start, side({}), start)["sheets"], {"1": {"id": None, "entry": None}})
        # main changed the same set since: main wins
        moved = side({"1": entry(first_server="them")})
        self.assertEqual(tc.carry_over(start, side({"1": entry(setter=2)}, {"1": self.T(1)}), moved)["sheets"], {"1": {"id": self.T(1)}})


class StoredSheetsTest(unittest.TestCase):
    def test_every_stored_sheet_is_valid(self):
        for path in REPO.glob(f"data/????-??/matches/*/{ts.NAME}"):
            with self.subTest(path.parent.name):
                roster = tc.load_roster(REPO, path.parents[2].name, path.parent.name)
                ts.load(path, path.parent.name, roster)


if __name__ == "__main__":
    unittest.main()
