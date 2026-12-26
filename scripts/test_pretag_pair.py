import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".agents/skills/volleyball-match-analysis/scripts"))

import pretag_pair as pp  # noqa: E402
import score_log  # noqa: E402

ROSTER = {"numbers": [1, 2, 3, 4, 5, 6, 9], "liberos": [9]}
ROLES = {"setter": 1, "outside_1": 2, "middle_2": 3, "opposite": 4, "outside_2": 5, "middle_1": 6}
LINE_UP = {"zones": [6, 1, 2, 3, 4, 5], "rotation": "R6", "serving": "them", "server": None, "libero": 9, "libero_for": 6, "roles": ROLES, "passing_left_to_right": [5, 9, 2]}


def rally(**kw):
    return {"set": 1, "rally": 4, "video_id": "part1", "t_serve": None, "t_end": None, "t_score_change": 100.0,
            "serving": "them", "winner": "us", "line_up": LINE_UP, **kw}


def answer(model="m", side="near", **kw):
    a = {"id": "s1r04", "outcome": "kill", "outcome_sure": True, "t_serve": 5.0, "t_end": 11.0, "server_shirt": None,
         "reception": {"shirt": 9, "basis": "colour", "grade": "positive"},
         "decider": {"action": "attack", "shirt": 4, "basis": "digits"}, **kw}
    return {"model": model, "window": ["part1", 80.0, 101.5], "side": side, "answer": a}


class Merge(unittest.TestCase):
    def merged(self, answers, **kw):
        return pp.merge_rally(rally(), answers, ROSTER, **kw)

    def test_three_that_agree_are_green_only_when_asked(self):
        same = {x: answer(x) for x in ("opus", "sonnet", "neon")}
        self.assertEqual(self.merged(same, green=True)["confidence"], "high")
        ev = self.merged(same)
        self.assertEqual(ev["confidence"], "low")
        self.assertIn("All 3 models agree", ev["doubts"][0]["note"])

    def test_the_majority_wins_and_the_doubt_names_everyone(self):
        ev = self.merged({"opus": answer(outcome="attack_error", decider=None), "sonnet": answer(), "neon": answer()}, green=True)
        self.assertEqual((ev["outcome"], ev["player"], ev["confidence"]), ("kill", 4, "low"))
        self.assertIn("Opus: attack_error. Sonnet: kill. Neon: kill. Shown: Sonnet.", [d["note"] for d in ev["doubts"]])

    def test_a_reader_that_could_not_tell_keeps_the_rally_yellow(self):
        ev = self.merged({"opus": answer(), "sonnet": answer(), "neon": answer(outcome=None)}, green=True)
        self.assertEqual(ev["confidence"], "low")
        self.assertTrue(ev["doubts"])

    def test_a_winner_that_does_not_fit_the_picture(self):
        ev = self.merged({"opus": answer(winner_seen="them"), "sonnet": answer(winner_seen="us"), "neon": answer()}, green=True)
        self.assertEqual(ev["confidence"], "low")
        self.assertIn("Opus: it looks as if the opponent won", ev["doubts"][1]["note"])

    def test_nobody_read_the_number(self):
        guess = {"action": "attack", "shirt": 4, "basis": "position"}
        ev = self.merged({x: answer(decider=guess) for x in ("opus", "sonnet", "neon")}, green=True)
        self.assertEqual(ev["confidence"], "low")
        self.assertIn("none read the number", ev["doubts"][-1]["note"])

    def test_the_place_seen_by_the_clip_reader_confirms_the_player(self):
        guess = {"action": "attack", "shirt": 2, "basis": "position"}
        seen = lambda zone: {"action": "attack", "shirt": None, "zone": zone, "basis": None}  # noqa: E731
        ev = self.merged({"opus": answer(decider=guess), "sonnet": answer(decider=guess), "neon": answer(decider=seen(4))}, green=True)
        self.assertEqual((ev["player"], ev["confidence"]), (2, "high"))  # zone 4 in R6: the first outside
        ev = self.merged({"opus": answer(decider=guess), "sonnet": answer(decider=guess), "neon": answer(decider=seen(3))}, green=True)
        self.assertEqual((ev["player"], ev["confidence"]), (2, "low"))
        self.assertIn("by the place #3", ev["doubts"][0]["note"])

    def test_nobody_was_sure_of_the_ending_or_named_the_receiver(self):
        ev = self.merged({x: answer(outcome_sure=False) for x in ("opus", "sonnet", "neon")}, green=True)
        self.assertEqual([d["field"] for d in ev["doubts"]], ["outcome"])
        ev = self.merged({x: answer(reception=None) for x in ("opus", "sonnet", "neon")}, green=True)
        self.assertEqual({d["field"] for d in ev["doubts"]}, {"reception"})

    def test_one_reader_far_off_in_time_is_outvoted(self):
        ev = self.merged({"opus": answer(t_serve=1.0), "sonnet": answer(), "neon": answer()}, green=True)
        self.assertEqual((ev["t_serve"], ev["confidence"]), (85.0, "high"))
        ev = self.merged({"opus": answer(t_serve=1.0), "neon": answer()}, green=True)
        self.assertEqual(ev["confidence"], "low")


class FarSide(unittest.TestCase):
    def details(self, side):
        d = {"last_attack": {"type": "spike", "seen_from": "left"}}
        return pp.to_tag(answer(side=side, details=d), rally(), ROSTER)[0]["details"]["end"]["from"]

    def test_left_in_the_picture(self):
        self.assertEqual((self.details("near"), self.details("far")), ("left", "right"))

    def prompt(self, reader, side):
        ctx = {"team_sheet": None, "roster": ROSTER}
        return pp.build_prompt(reader, [rally()], ctx, {"s1r04": ("part1", 80.0, 101.5)}, {"s1r04": 3.5}, True, None, side,
                               (0.5, 0.5, 0.25, 0.25), (1280, 720))

    def test_prompt_says_where_hs11_plays(self):
        self.assertIn("HS11 is the NEAR team", self.prompt("opus", "near"))
        far = self.prompt("opus", "far")
        self.assertIn("HS11 is the FAR team", far)
        self.assertNotIn("NEAR team", far)
        self.assertIn("right to left in the picture", far)
        self.assertNotIn("{", far.split("Return ONLY")[0])

    def test_only_sheet_readers_get_the_line_up(self):
        self.assertIn("on court by zone", self.prompt("sonnet", "near"))
        self.assertNotIn("on court by zone", self.prompt("neon", "near"))

    def test_place_of_a_tile_point(self):
        self.assertEqual(pp.place((0.75, 0.5, 0.25, 0.5), 1280, 720), "1*x + 320, 1*y + 360")
        self.assertEqual(pp.place((1, 0.68, 0, 0.3), 1920, 1080), "2*x, 2*y + 324")


class Planning(unittest.TestCase):
    def test_a_call_never_mixes_sets(self):
        todo = [rally(set=s, rally=n) for s, n in [(1, n) for n in range(1, 9)] + [(2, 1)]]
        self.assertEqual([[(r["set"], r["rally"]) for r in b] for b in pp.batches_of(todo)],
                         [[(1, n) for n in range(1, 7)], [(1, 7), (1, 8)], [(2, 1)]])

    def test_frozen_share(self):
        text = "x freeze_start: 2.0\nx freeze_duration: 3\nx freeze_end: 5.0\nx freeze_start: 8\n"
        self.assertEqual(pp.parse_frozen(text, 10.0), 0.5)
        self.assertEqual(pp.parse_frozen("", 10.0), 0.0)

    def test_view_file(self):
        self.assertEqual(pp.parse_view({}), (set(), (1, 0.68, 0, 0.3)))
        self.assertEqual(pp.parse_view({"far_sets": [2]})[0], {2})
        for bad in ({"far_sets": 2}, {"crop": [1, 1, 0.5, 0]}, {"crop": [0, 1, 0, 0]}):
            with self.assertRaises(SystemExit):
                pp.parse_view(bad)

    def test_readers(self):
        self.assertEqual(pp.parse_readers(None), ["codex", "neon"])
        self.assertEqual(pp.parse_readers("opus, sonnet"), ["opus", "sonnet"])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            pp.parse_readers("opus,opus")


def message(clock, a, b, s=1, date="2 Oct 2026"):
    return f"Bot, [{date} at {clock}]:\n🏠 Us 1 {a}-{b} ✈️ Them'63 HS 2\nCurrent set: {s} | Game score: 0-0\n\n\n"


class Footage(unittest.TestCase):
    """Two runs at the same time: the first to finish must not delete what the other is reading."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name)
        self.files = [self.ws / x for x in ("clips/s1r07.mp4", "sheets/s1r07_01.jpg", "zoom/opus/s1r07_a.jpg", "full/s1r07.mp4")]
        for f in self.files:
            f.parent.mkdir(parents=True)
            f.touch()

    def left(self):
        return sum(f.is_file() for f in self.files)

    def test_kept_while_another_run_reads_it(self):
        code = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import pretag_pair as pp\n"
                "with pp.in_use(['s1r07'], Path(sys.argv[2])): print('reading', flush=True); sys.stdin.read()")
        other = subprocess.Popen([sys.executable, "-c", code, str(Path(pp.__file__).parent), str(self.ws)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(other.stdout.readline().strip(), "reading")
            pp.drop_sharp("opus", "s1r07", self.ws)
            pp.drop_footage("s1r07", self.ws)
            self.assertEqual(self.left(), 4)
        finally:
            other.communicate()
        pp.drop_footage("s1r07", self.ws)
        self.assertEqual(self.left(), 0)

    def test_two_readers_may_use_it_and_other_rallies_still_go(self):
        with pp.in_use(["s1r07"], self.ws), pp.in_use(["s1r07", "s1r08"], self.ws):
            pp.drop_footage("s1r07", self.ws)
            self.assertEqual(self.left(), 4)
        with pp.in_use(["s1r08"], self.ws):
            pp.drop_footage("s1r07", self.ws)
        self.assertEqual(self.left(), 0)


class ScoreLog(unittest.TestCase):
    def test_home_and_away_and_midnight(self):
        text = message("23:59:50", 1, 0) + message("0:00:10", 1, 1, date="3 Oct 2026")
        self.assertEqual(score_log.parse(text, "Us 1"), [(86390, 1, 1, 0), (86410, 1, 1, 1)])
        self.assertEqual(score_log.parse(text, "Them'63 HS 2"), [(86390, 1, 0, 1), (86410, 1, 1, 1)])
        with self.assertRaises(ValueError):
            score_log.parse(text, "Others")

    def test_a_point_taken_back(self):
        events = [(10, 1, 1, 0), (20, 1, 1, 1), (22, 1, 1, 0), (24, 1, 2, 0)]
        stand, corrections = score_log.settle(events)
        self.assertEqual([e[2:] for e in stand], [(1, 0), (2, 0)])
        self.assertEqual(corrections, [{"set": 1, "from": [1, 1], "to": [1, 0], "second": 22}])

    def test_compare(self):
        events = [(10, 1, 1, 0), (30, 1, 2, 0), (50, 1, 3, 0)]
        row = lambda n, t: {"set": "1", "rally": str(n), "video_id": "part1", "score_us_after": str(n), "score_them_after": "0", "t_score_change": t}  # noqa: E731
        offsets, differ, missing = score_log.compare([row(1, "110"), row(3, "150")], events, events)
        self.assertEqual((offsets, differ, missing), ({"part1": 100}, [], [{"set": 1, "score": [2, 0], "second": 30}]))


if __name__ == "__main__":
    unittest.main()
