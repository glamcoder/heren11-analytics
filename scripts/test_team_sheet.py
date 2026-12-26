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


class SeenRotation(unittest.TestCase):
    def test_a_rotation_seen_on_video_wins_from_there_on(self):
        log = rows("tuut")  # we serve and lose, win their serve, win ours, lose
        plain, seen = ts.states(entry(), log), ts.states(entry(), log, {3: "R3"})
        self.assertEqual([plain[n]["rotation"] for n in (1, 2, 3, 4)], ["R1", "R1", "R2", "R2"])
        self.assertEqual([seen[n]["rotation"] for n in (1, 2, 3, 4)], ["R1", "R1", "R3", "R3"])
        self.assertEqual((plain[3]["server"], seen[3]["server"]), (2, 3))

    def test_only_observed_checkpoints_count(self):
        points = [{"rally": 3, "label": "R3", "source": "observed"}, {"rally": 5, "label": "R1", "source": "derived"}]
        self.assertEqual(ts.seen_rotations({"sets": {"1": {"checkpoints": points}, "2": {}}}), {"1": {3: "R3"}, "2": {}})


class ValidateTest(unittest.TestCase):
    def test_privacy_and_schema_validation(self):
        ts.validate(sheet(), "123")
        ts.validate(sheet(s1=entry(libero=None, libero_for=[])), "123")
        ts.validate(sheet(s1=entry(substitutions=[{"out": 4, "in": 7, "at_score": [3, 2]}, {"out": 7, "in": 4, "at_score": [9, 9]}])))
        for bad in (entry(zones=[1, 2, 3, 4, 5, 5]), entry(setter=8), entry(libero=1), entry(first_server="unknown"),
                    entry(libero_for=[7]), entry(libero=None),
                    entry(substitutions=[{"out": 1, "in": 9, "at_score": [1, 1]}]),
                    entry(substitutions=[{"out": 1, "in": 7, "at_score": [5, 5]}, {"out": 7, "in": 1, "at_score": [4, 6]}]),
                    {**entry(), "note": "text"}):
            with self.subTest(bad=bad), self.assertRaises(ts.SheetError):
                ts.validate(sheet(s1=bad), "123")
        roster = {"numbers": [1, 2, 3, 4, 5, 6, 9], "liberos": [9]}
        ts.validate(sheet(), "123", roster)
        with self.assertRaisesRegex(ts.SheetError, "not on the DWF"):
            ts.validate(sheet(s1=entry(zones=[1, 2, 3, 4, 5, 8], libero_for=[3])), "123", roster)
        for kit in ("Jan de Vries", "black, worn by Jan", "a" * 31, "#7"):
            doc = sheet(); doc["kit"]["us"] = kit
            with self.assertRaises(ts.SheetError):
                ts.validate(doc)


class StatesTest(unittest.TestCase):
    def test_rotation_libero_and_substitutions(self):
        st = ts.states(entry(), rows("uttuu"))
        self.assertEqual([st[n]["server"] for n in range(1, 6)], [1, 1, None, None, 2])
        self.assertEqual([st[n]["rotation"] for n in range(1, 6)], ["R1", "R1", "R1", "R1", "R2"])
        st2 = ts.states(entry(), rows("tt"))
        self.assertEqual((st2[2]["passing_left_to_right"], st2[2]["libero_for"], st2[1]["passing_left_to_right"]), ([5, 9, 2], 6, None))
        srv_mid = ts.states(entry(zones=[6, 1, 2, 3, 4, 5]), rows("t"))
        self.assertEqual((srv_mid[1]["server"], srv_mid[1]["libero_for"]), (6, None))
        sub_st = ts.states(entry(substitutions=[{"out": 1, "in": 7, "at_score": [1, 0]}]), rows("uuttu"))
        self.assertEqual(([sub_st[n]["server"] for n in (1, 2, 3)], sub_st[2]["rotation"]), ([1, 7, 7], "R1"))
        untimed = ts.states(entry(substitutions=[{"out": 1, "in": 7, "at_score": None}]), rows("uu"))
        self.assertEqual((untimed[1]["server"], untimed[1]["zones"]), (None, [None, 2, 3, 4, 5, 6]))
        with self.assertRaisesRegex(ts.SheetError, "served first"):
            ts.states(entry(first_server="them"), rows("u"))

        ev = ts.tag_events(sheet(s1=entry(substitutions=[{"out": 4, "in": 7, "at_score": [2, 1]}])), rows("utuu"))
        self.assertEqual((ev["lineups"]["1"]["libero_for"], [s["before_rally"] for s in ev["subs"].values()]), (6, [4]))
        for e in [*ev["lineups"].values(), *ev["subs"].values()]:
            tc.validate_event(e)
        mine = dict(ev["lineups"]["1"], zones=[6, 5, 4, 3, 2, 1], source=None)
        self.assertEqual(tc.with_sheet(tc.replay([json.dumps(mine)]), ev)["lineups"]["1"]["zones"][0], 6)
        rs = rows("u")
        a = tc.anchor_for(ts.tag_events(sheet(), rs)["lineups"]["1"], {1: rs[0]})
        self.assertEqual((a["start_rotation"]["label"], a["start_rotation"]["evidence"]["basis"]), ("R1", "verified_lineup"))


class StoreTest(unittest.TestCase):
    mid = "2017474"
    answers = {"kit": {"us": "black/red"}, "sets": {"1": entry(
        zones=[63, 102, 117, 121, 54, 112], setter=102, libero=200, libero_for=[63, 121], first_server="them")}}
    T = "2026-12-27T10:0{}:00+00:00".format

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        rel = Path("data/2026-27/matches") / self.mid
        shutil.copytree(REPO / rel, self.root / rel)
        (self.root / rel / ts.NAME).unlink(missing_ok=True)
        self.folder = self.root / rel

    def enter(self, *events):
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
        (self.folder / ts.NAME).write_text(json.dumps(sheet), encoding="utf-8")
        published = json.loads((self.folder / tc.MARKS).read_text())
        (self.folder / tc.MARKS).write_text(json.dumps({**published, "sheets": marks}), encoding="utf-8")

    def without_marks(self):
        published = json.loads((self.folder / tc.MARKS).read_text())
        published.pop("sheets", None)
        (self.folder / tc.MARKS).write_text(json.dumps(published), encoding="utf-8")

    def test_stored_sheets_valid_and_tagger_compile(self):
        for path in REPO.glob(f"data/????-??/matches/*/{ts.NAME}"):
            with self.subTest(path.parent.name):
                roster = tc.load_roster(REPO, path.parents[2].name, path.parent.name)
                ts.load(path, path.parent.name, roster)

        ts.save(self.root, "2026-27", self.mid, copy.deepcopy(self.answers))
        self.assertEqual(ts.questions(self.root, "2026-27", self.mid)["sets_to_ask"], ["2", "3", "4", "5"])
        (self.folder / tc.MARKS).unlink()
        cand, report = tc.build_candidate(self.root, "2026-27", self.mid)
        self.assertEqual((report["lineups"], report["sheet_error"]), (1, None))
        anchors = json.loads((cand / "player-evidence/anchors.json").read_text())
        self.assertEqual(anchors["sets"]["1"]["start_rotation"]["label"], "R6")

        self.setUp()
        (self.folder / ts.NAME).unlink(missing_ok=True)
        self.without_marks()
        log = [self.six(self.T(1)), self.change(self.T(2))]
        doc, marks, report = self.enter(*log)
        self.assertEqual((marks, report["sheet_skipped"]), ({"1": self.T(2)}, []))
        self.assertNotIn("someone", json.dumps(doc))
        doc["sets"]["1"]["camera_corner"] = "left"
        doc["sets"]["1"]["substitutions"] = []
        self.keep(doc, marks)
        self.assertEqual(self.enter(*log)[0], doc)
        fewer = self.enter(*log, {"type": "remove", "id": "s1", "at": self.T(4)})[0]
        self.assertEqual(fewer["sets"]["1"]["substitutions"], [])
        log.append({"type": "remove", "id": "lineup:1", "at": self.T(5)})
        self.assertIsNone(self.enter(*log)[0])


if __name__ == "__main__":
    unittest.main()
