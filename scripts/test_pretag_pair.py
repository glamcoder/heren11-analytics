import importlib.util
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import tag_compile as tc

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "pretag_pair", REPO / ".agents/skills/volleyball-match-analysis/scripts/pretag_pair.py")
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)

ROSTER = {"numbers": [1, 2, 3, 4, 5, 6, 7, 9], "liberos": [9]}
LINE_UP = {"zones": [1, 2, 3, 4, 5, 6], "server": None, "libero": 9, "libero_for": 6,
           "roles": {"setter": 1, "outside_1": 2}, "passing_left_to_right": [2, 9, 5]}


def rally(serving="them", winner="us", line_up=LINE_UP, n=1):
    return {"set": 1, "rally": n, "video_id": "part1", "serving": serving, "winner": winner, "line_up": line_up,
            "t_serve": None, "t_end": None, "t_score_change": 130.0}


def answer(outcome="kill", rec=(2, "positive", "digits"), dec=(4, "attack", "digits"), **kw):
    a = {"outcome": outcome, "t_serve": 5.0, "t_end": 9.0, "end_what": "Secret words", "notes": "Secret words",
         "server_shirt": None,
         "reception": rec and {"shirt": rec[0], "grade": rec[1], "basis": rec[2]},
         "decider": dec and {"shirt": dec[0], "action": dec[1], "basis": dec[2]}}
    return {"model": "m", "window": ["part1", 100.0, 131.5], "answer": {**a, **kw}}


def merged(codex, neon, r=None, **kw):
    return pp.merge_rally(r or rally(), {"codex": codex, "neon": neon}, ROSTER, **kw)


def notes(ev):
    return " ".join(d["note"] for d in ev["doubts"])


class MergeTest(unittest.TestCase):
    def test_agreement_stays_yellow_until_switched_on(self):
        self.assertFalse(pp.GREEN)
        ev = merged(answer(), answer())
        self.assertEqual((ev["confidence"], ev["outcome"], ev["player"], ev["reception"]),
                         ("low", "kill", 4, {"player": 2, "grade": "positive"}))
        self.assertEqual((ev["t_serve"], ev["t_end"]), (105.0, 109.0))
        self.assertIn("Both models agree on", notes(ev))
        self.assertEqual(merged(answer(), answer(), green=True)["confidence"], "high")

    def test_model_words_never_reach_the_public_file(self):
        self.assertNotIn("Secret", json.dumps(merged(answer(), answer("attack_error"))))

    def test_disagreement_shows_both_and_is_never_green(self):
        for other in (answer(dec=(5, "attack", "digits")), answer("block", dec=(4, "block", "digits")),
                      answer(rec=(5, "positive", "digits")), answer(rec=(2, "difficult", "digits")),
                      answer(t_end=20.0), answer(dec=(None, "attack", None))):
            ev = merged(answer(), other, green=True)
            self.assertEqual(ev["confidence"], "low")
            self.assertEqual(ev["player"], 4)
        self.assertIn("Codex: #4. Neon: #5", notes(merged(answer(), answer(dec=(5, "attack", "digits")))))

    def test_guess_by_elimination_is_never_green(self):
        guess = answer(dec=(4, "attack", "lineup"))
        ev = merged(guess, guess, green=True)
        self.assertEqual(ev["confidence"], "low")
        self.assertIn("neither read the number", notes(ev))
        self.assertEqual(merged(guess, answer(), green=True)["confidence"], "high")

    def test_player_not_on_court_is_dropped(self):
        ev = merged(answer(dec=(7, "attack", "digits")), answer(dec=(7, "attack", "digits")), green=True)
        self.assertIsNone(ev["player"])
        self.assertEqual(ev["confidence"], "low")
        self.assertIn("#7, who is not on court", notes(ev))
        # Without a line-up only the roster counts.
        self.assertEqual(merged(answer(dec=(7, "attack", "digits")), None, rally(line_up=None))["player"], 7)

    def test_impossible_outcome_is_dropped(self):
        self.assertIsNone(merged(answer("ace"), answer(None)))  # the opponent served and we won
        ev = merged(answer("ace"), answer(), green=True)
        self.assertEqual((ev["outcome"], ev["confidence"]), ("kill", "low"))
        self.assertIn("Only Neon", notes(ev))

    def test_server_comes_from_the_rotation(self):
        r = rally("us", "us", {**LINE_UP, "server": 1})
        ev = merged(answer("ace", rec=None, dec=None), answer("ace", rec=None, dec=None), r)
        self.assertEqual((ev["server"], ev["player"], ev["reception"]), (1, 1, None))
        ev = merged(answer(rec=None, server_shirt=3, server_basis="digits"), answer(rec=None), r, green=True)
        self.assertEqual((ev["server"], ev["confidence"]), (1, "low"))
        self.assertIn("rotation gives #1", notes(ev))

    def test_their_ace_names_the_receiver(self):
        ev = merged(answer("ace", rec=(2, "difficult", "digits"), dec=None), None, rally("them", "them"))
        self.assertEqual((ev["player"], ev["reception"]), (2, {"player": 2, "grade": "error"}))

    def test_every_merge_compiles(self):
        """Whatever the readers say, the event fits the tagger's compiler."""
        for serving in ("us", "them", "unknown"):
            for winner in ("us", "them"):
                row = {"set": 1, "rally": 1, "video_id": "part1", "serving": serving, "winner": winner}
                for outcome in sorted(tc.EARNED | tc.ERRORS):
                    for grade in tc.GRADES:
                        ev = merged(answer(outcome, rec=(2, grade, "digits")), answer(), rally(serving, winner))
                        tc.rally_actions(row, ev)


class DetailsTest(unittest.TestCase):
    RAW = {"serve_type": "float", "serve_zone": 5, "opponent_received": None,
           "last_attack": {"type": "tip", "seen_from": "left", "miss": None},
           "earlier_attacks": [{"team": "them", "type": "spike", "seen_from": "left", "attacker_shirt": 7, "dug_by_shirt": 2}],
           "earlier_attacks_complete": True}

    def test_only_what_both_saw_is_written(self):
        ev = merged(answer(details=self.RAW), answer(details=self.RAW))
        self.assertEqual(ev["details"], {
            "serve": {"type": "float", "zone": 5}, "end": {"type": "tip", "from": "left"}, "all_attacks": True,
            # the picture's left is the opponent's right; an opponent's shirt is never written
            "attacks": [{"side": "them", "type": "spike", "from": "right", "dig": {"player": 2}}]})
        other = {**self.RAW, "serve_type": "force", "earlier_attacks": []}
        ev = merged(answer(details=self.RAW), answer(details=other))
        self.assertEqual(ev["details"], {"serve": {"zone": 5}, "end": {"type": "tip", "from": "left"}})
        self.assertEqual(notes(ev), notes(merged(answer(), answer())))  # no extra doubts
        self.assertNotIn("details", merged(answer(details=self.RAW), answer()))

    def test_asked_only_on_request(self):
        ctx = {"team_sheet": None, "roster": ROSTER}
        cut = {"s1r01": ("part1", 0.0, 10.0)}
        self.assertNotIn("serve_zone", pp.build_prompt("neon", [rally()], ctx, cut))
        self.assertIn("serve_zone", pp.build_prompt("neon", [rally()], ctx, cut, details=True))

    def test_scored_against_a_person(self):
        person = {"serve": {"type": "float", "zone": 1}, "end": {"type": "tip", "touches": 3},
                  "attacks": [{"side": "them", "type": "spike"}], "all_attacks": True}
        reader = {"serve": {"type": "float", "zone": 5}, "attacks": [{"side": "them", "type": "tip"}]}
        self.assertEqual(pp.detail_scores(person, reader), {
            "earlier attacks listed": [1, 1], "serve type": [1, 1], "serve zone": [0, 1], "earlier attack type": [0, 1]})
        self.assertEqual(pp.detail_scores(None, reader), {})

    def test_validate_names_details_that_do_not_fit(self):
        line = lambda **kw: json.dumps({"type": "rally", "set": 1, "rally": 1, "outcome": "kill", **kw})
        rows = {"1:1": {"serving": "them", "winner": "us"}}
        check = lambda **kw: pp.ai_tags.detail_problems(line(**kw), rows, ROSTER)
        self.assertEqual(check(details={"serve": {"zone": 5}, "end": {"type": "tip", "setter": 1}}), [])
        self.assertEqual(len(check(details={"serve": {"zone": 7}, "end": {"setter": 88}, "received": "positive"})), 3)
        self.assertEqual(len(check(outcome="net_fault", details={"end": {"type": "tip"}})), 1)


class ReadTest(unittest.TestCase):
    def test_windows(self):
        a, b, c, d = rally(n=1), rally(n=2), rally(n=3), rally(n=4)
        b["t_score_change"], c["t_score_change"], d["t_score_change"] = 150.0, None, None
        d["t_end"] = 400.0
        w = pp.windows([a, b, c, d], {"part1": 401.0})
        self.assertEqual(w["s1r01"], ("part1", 90.0, 131.5))
        self.assertEqual(w["s1r02"], ("part1", 131.0, 151.5))  # starts after the previous point
        self.assertNotIn("s1r03", w)
        self.assertEqual(w["s1r04"][2], 401.0)

    def test_parse_rallies(self):
        self.assertEqual(pp.parse_rallies("2:1-3,3:5"), {(2, 1), (2, 2), (2, 3), (3, 5)})
        with self.assertRaises(SystemExit):
            pp.parse_rallies("set 2")

    def test_parse_answer(self):
        text = 'Here:\n```json\n[{"id": "s1r01", "outcome": "kill"},  // sure\n {"id": "s9r99"}]\n```'
        self.assertEqual(set(pp.parse_answer(text, {"s1r01", "s1r02"})), {"s1r01"})
        self.assertEqual(pp.parse_answer("limit reached", {"s1r01"}), {})

    def test_only_codex_is_told_the_line_up(self):
        ctx = {"team_sheet": {"kit": {"us": "black", "libero": "green", "them": None}}, "roster": ROSTER}
        cut = {"s1r01": ("part1", 90.0, 131.5)}
        codex = pp.build_prompt("codex", [rally()], ctx, cut, {"s1r01": 23.5})
        neon = pp.build_prompt("neon", [rally()], ctx, cut)
        self.assertIn("zone 1 #1 (setter)", codex)
        self.assertIn("Libero #9 plays instead of #6", codex)
        self.assertIn("s1r01 23.5 s", codex)
        self.assertNotIn("zone 1 #1", neon)
        self.assertIn("9 (libero)", neon)

    def test_usage(self):
        text = "Gemini Models\tWeekly Limit Remaining\t55%\t2026-12-29T14:21:42Z\nGemini Models\tFive Hour Limit Remaining\t3%\t2026-12-23T00:21:42Z\nClaude and GPT models\tFive Hour Limit Remaining\t100%"
        left = pp.parse_agy_usage(text)
        self.assertEqual((left["weekly"][0], left["five_hour"][0]), (55, 3))
        self.assertEqual(pp.short_of(left, 5)[0], "five_hour")
        self.assertEqual(pp.short_of(left, 60)[0], "weekly")
        self.assertIsNone(pp.short_of({}, 5))
        log = '{"rate_limits":{"limit_id":"codex","primary":{"used_percent":99.0,"window_minutes":300,"resets_at":100},"secondary":{"used_percent":92.0,"window_minutes":10080,"resets_at":900},"credits":{"x":1}}}'
        self.assertEqual(pp.parse_codex_usage(log, 500), {"five_hour": (100, 100), "weekly": (8, 900)})


class SharpTest(unittest.TestCase):
    CTX = {"team_sheet": None, "roster": ROSTER}
    CUT = {"s1r01": ("part1", 0.0, 10.0), "s1r02": ("part2", 0.0, 10.0)}

    def prompt(self, reader, sizes):
        return pp.build_prompt(reader, [rally(n=1), rally(n=2)], self.CTX, self.CUT, {"s1r01": 0.0, "s1r02": 0.0}, False, sizes)

    def test_1080p_prompts_never_mention_the_sharp_files(self):
        for reader in ("codex", "neon"):
            for text in (self.prompt(reader, {}), self.prompt(reader, None)):
                self.assertNotRegex(text, r"full/|close/|4K|\{sharp\}")

    def test_only_the_4k_rallies_get_a_closer_look(self):
        sizes = {"s1r02": (3840, 2160)}
        codex, neon = self.prompt("codex", sizes), self.prompt("neon", sizes)
        self.assertIn("For s1r02 cut the zooms from full/<id>.mp4", codex)
        self.assertIn("4*x, 4*y + 648 in the 3840x2160 picture (s1r02)", codex)
        self.assertIn("At most 4 zooms per rally.", codex)
        self.assertIn("For s1r02 make that extra look in close/<id>_left.mp4", neon)

    def test_what_counts_as_4k(self):
        for w, h, want in ((3840, 2160, (3840, 2160)), (1920, 1080, None), (2560, 1440, None), (1280, 720, None)):
            with mock.patch.object(pp.vbutil, "probe", return_value={"width": w, "height": h}):
                self.assertEqual(pp.sharp_size("x.mp4"), want)

    def test_each_reader_cuts_and_drops_only_its_own_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws, cut = Path(tmp), []

            def fake(clip, *a):
                cut.append(clip.relative_to(ws).as_posix())
                clip.touch()
            for d in ("full", "close"):
                (ws / d).mkdir()
            with mock.patch.object(pp, "_cut", fake):
                for reader in ("codex", "neon"):
                    pp.cut_sharp(reader, "s1r01", self.CUT["s1r01"], {}, ws)
            self.assertEqual(sorted(cut), ["close/s1r01_left.mp4", "close/s1r01_right.mp4", "full/s1r01.mp4"])
            pp.drop_sharp("codex", "s1r01", ws)
            self.assertEqual(sorted(f.name for f in ws.glob("*/*")), ["s1r01_left.mp4", "s1r01_right.mp4"])
            pp.drop_sharp("neon", "s1r01", ws)
            self.assertEqual(list(ws.glob("*/*")), [])


class FakeJob:
    def __init__(self, ws, n):
        self.ws, self.rallies, self.ctx, self.videos = ws, [rally(n=i) for i in range(1, n + 1)], {}, {}
        self.windows = {pp.rally_id(r): ("part1", 90.0, 131.5) for r in self.rallies}
        for d in ("logs", "answers/neon"):
            (ws / d).mkdir(parents=True)
    details, sharp = False, {}
    path, answer, done, todo = pp.Job.path, pp.Job.answer, pp.Job.done, pp.Job.todo


class ResumeTest(unittest.TestCase):
    def test_4k_files_are_cut_only_for_4k_videos(self):
        for sharp, want in (({}, 0), ({"part1": (3840, 2160)}, 8)):
            with mock.patch.object(pp, "cut_sharp") as cut, mock.patch.object(FakeJob, "sharp", sharp):
                job, _, why = self.run_reader(lambda n, p: self.full(p))
            self.assertIsNone(why)
            self.assertEqual(cut.call_count, want)
            self.assertEqual(job.answer("neon", "s1r01")["sharp"], bool(want))

    def run_reader(self, replies, n=8):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        job, asked = FakeJob(Path(tmp.name), n), []

        def ask(prompt, ws, log):
            asked.append(prompt)
            return replies(len(asked), prompt)
        with mock.patch.multiple(pp, cut_clip=lambda *a: None, usage=lambda *a: {}, ASK={"neon": ask},
                                 build_prompt=lambda reader, rs, *a: " ".join(map(pp.rally_id, rs))), \
                mock.patch("builtins.print"):
            return job, asked, pp.read_all(job, "neon", 1, 5, False)

    @staticmethod
    def full(prompt):
        return json.dumps([{"id": i, "outcome": "kill"} for i in prompt.split()]), ""

    def test_reads_everything_in_batches(self):
        job, asked, why = self.run_reader(lambda n, p: self.full(p))
        self.assertIsNone(why)
        self.assertEqual((len(asked), job.todo("neon")), (2, []))

    def test_limit_keeps_what_was_read(self):
        job, asked, why = self.run_reader(lambda n, p: self.full(p) if n == 1 else ("", "RESOURCE_EXHAUSTED"))
        self.assertIn("limit reached", why)
        self.assertEqual((len(asked), len(job.todo("neon"))), (2, 2))

    def test_gives_up_after_two_empty_rounds(self):
        job, asked, why = self.run_reader(lambda n, p: ("I cannot", ""))
        self.assertIn("two rounds", why)
        self.assertEqual(len(asked), 2)


class ScoreTest(unittest.TestCase):
    def test_against_people(self):
        stored = {("codex", "s1r01"): answer(), ("neon", "s1r01"): answer(),
                  ("codex", "s1r02"): answer(), ("neon", "s1r02"): answer(),
                  ("codex", "s1r03"): answer(), ("neon", "s1r03"): answer(dec=(5, "attack", "digits"))}
        tag = {"outcome": "kill", "player": 4, "server": None, "reception": {"player": 2, "grade": "positive"}}
        truth = {"1:1": tag, "1:2": {**tag, "player": 5}, "1:3": {**tag, "player": None}}
        out = pp.score(truth, [rally(n=n) for n in (1, 2, 3, 4)], lambda x, i: stored.get((x, i)), ROSTER)
        self.assertEqual(out["compared"], 3)
        self.assertEqual((out["agreed"]["rallies"], out["agreed"]["right"]), (2, 1))
        self.assertEqual(out["agreed"]["wrong"], [{"rally": "s1r02", "differs": ["player: #4, person #5"]}])
        self.assertEqual(out["readers"]["Codex"]["player"], "1/2")

    def test_lower_bound(self):
        self.assertAlmostEqual(pp.lower_bound(17, 17), 0.838, 3)
        self.assertAlmostEqual(pp.lower_bound(16, 17), 0.750, 3)
        self.assertEqual(pp.lower_bound(0, 0), 0.0)


class MergeFileTest(unittest.TestCase):
    def test_replaces_only_the_rallies_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = [dict(type="rally", set=1, rally=n, outcome="block", source="ai", confidence="high", doubts=[]) for n in (1, 2, 3)]
            (root / "ai-tags.jsonl").write_text("".join(json.dumps(e) + "\n" for e in old))
            stored = {("codex", "s1r01"): answer(), ("neon", "s1r01"): answer(), ("codex", "s1r02"): answer()}
            job = types.SimpleNamespace(ctx={"output": "ai-tags.jsonl", "roster": ROSTER}, rallies=[rally(n=n) for n in (1, 2, 3)],
                                        answer=lambda x, i: stored.get((x, i)))
            with mock.patch.multiple(pp, REPO=root, Job=lambda a: job), mock.patch("builtins.print"):
                pp.merge(types.SimpleNamespace(partial=False))
            got = tc.load_ai_state(root / "ai-tags.jsonl")["rallies"]
            self.assertEqual([got[k]["outcome"] for k in ("1:1", "1:2", "1:3")], ["kill", "block", "block"])


if __name__ == "__main__":
    unittest.main()
