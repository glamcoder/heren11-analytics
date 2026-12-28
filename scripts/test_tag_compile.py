import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import tag_compile as tc

REPO = Path(__file__).resolve().parent.parent
HELPER = REPO / ".agents/skills/volleyball-match-analysis/scripts/export_helper.py"
SEASON, MATCH = "2026-27", "2017474"


def row(**kw):
    base = {"set": "1", "rally": "5", "video_id": "part1", "t_serve": "", "t_end": "",
            "score_us_before": "2", "score_them_before": "2", "score_us_after": "3", "score_them_after": "2",
            "serving": "us", "serving_source": "inferred", "winner": "us", "outcome": "unknown", "actor": "unknown",
            "score_confidence": "high", "outcome_confidence": "unknown", "timing_confidence": "unknown",
            "visibility": "partial", "review_status": "reviewed", "t_score_change": "100.0",
            "phase": "unknown", "phase_confidence": "unknown"}
    base.update(kw)
    return base


def tag(outcome, **kw):
    t = {"type": "rally", "set": 1, "rally": 5, "outcome": outcome, "player": None, "server": None,
         "reception": None, "t_serve": 90.0, "t_end": 99.0, "unsure": False}
    t.update(kw)
    return t


def lineup(**kw):
    ev = {"type": "lineup", "set": 1, "zones": [1, 2, 3, 4, 5, 6], "setter": 2, "libero": 9,
          "libero_for": 5, "first_server": "them", "video_id": "part1", "time": 10.0}
    ev.update(kw)
    return ev


def summarize(acts):
    return [(a["contact"], a["side"], a["skill"], a["actor"], a["outcome"]) for a in acts]


def ai(outcome="kill", confidence="high", doubts=None, **kw):
    ev = tag(outcome, source="ai", confidence=confidence, model="test-model",
             doubts=doubts if doubts is not None else ([] if confidence == "high" else
                                                       [{"field": "player", "note": "shirt not readable at 98.0"}]))
    ev.pop("unsure")
    ev.update(kw)
    return ev


class ReplayTest(unittest.TestCase):
    def test_replay_and_validation(self):
        lines = [json.dumps(tag("kill", player=7)), json.dumps(tag("kill", player=8)),
                 json.dumps(dict(tag("ace"), rally=6)), json.dumps({"type": "rally", "set": 1, "rally": 6, "outcome": None})]
        state = tc.replay(lines)
        self.assertEqual((list(state["rallies"]), state["rallies"]["1:5"]["player"]), (["1:5"], 8))
        older = json.dumps(dict(tag("kill", player=7), at="2026-12-19T10:00:00.100000+00:00"))
        newer = json.dumps(dict(tag("kill", player=8), at="2026-12-19T10:00:00.900000+00:00"))
        self.assertEqual(tc.replay([newer, older])["rallies"]["1:5"]["player"], 8)
        rem = tc.replay([
            json.dumps({"type": "sub", "id": "a", "set": 1, "before_rally": 3, "out": 1, "in": 7}),
            json.dumps({"type": "timeout", "id": "b", "set": 1, "before_rally": 4, "team": "us"}),
            json.dumps({"type": "remove", "id": "a"}),
        ])
        self.assertEqual((list(rem["subs"]), list(rem["timeouts"])), ([], ["b"]))
        with self.assertRaisesRegex(tc.TagError, "line 2"):
            tc.replay([json.dumps(tag("kill")), json.dumps(tag("smash"))])
        for good in ("ГМ", "zoe.de-vries+tags@example.org"):
            tc.validate_event(tag("kill", by=good))
        for bad in ("", "x" * 17, "a b", 5, "@", "a@<b>"):
            with self.assertRaises(tc.TagError):
                tc.validate_event(tag("kill", by=bad))
        for bad in (lineup(zones=[1, 1, 2, 3, 4, 5]), lineup(setter=42), lineup(libero=3),
                    tag("kill", t_serve=100.0, t_end=99.0), tag("kill", player=1000),
                    {"type": "sub", "id": "x", "set": 1, "before_rally": 2, "out": 4, "in": 4}):
            with self.assertRaises(tc.TagError, msg=bad):
                tc.validate_event(bad)


class ActionsTest(unittest.TestCase):
    def test_rally_actions_rebind_and_anchors(self):
        acts = tc.rally_actions(row(), tag("kill", player=7, server=2))
        self.assertEqual((summarize(acts), [a["time"] for a in acts]),
                         ([(1, "us", "serve", 2, "in_play"), (2, "us", "attack", 7, "kill")], [90.0, 99.0]))
        self.assertEqual(summarize(tc.rally_actions(row(serving="unknown"), tag("kill", player=7, server=2))),
                         [(1, "us", "serve", 2, "in_play"), (2, "us", "attack", 7, "kill")])
        rec = {"player": 4, "grade": "error"}
        ace = tc.rally_actions(row(serving="them", winner="them"), tag("ace", player=4))
        self.assertEqual(summarize(ace), [(1, "them", "serve", None, "ace"), (2, "us", "reception", 4, "error")])
        self.assertEqual(summarize(tc.rally_actions(row(serving="them", winner="them"), tag("ace", reception=rec))), summarize(ace))
        with self.assertRaisesRegex(tc.TagError, "reception graded as error"):
            tc.rally_actions(row(serving="them", winner="them"), tag("kill", reception={"player": 9, "grade": "error"}))
        self.assertEqual(summarize(tc.rally_actions(row(winner="them", serving="them"), tag("block", player=7))),
                         [(1, "us", "attack", 7, "blocked_terminal"), (2, "them", "block", None, "point")])
        with self.assertRaises(tc.TagError):
            tc.rally_actions(row(serving="them"), tag("ace", player=2))

        new = tc.apply_row(row(visibility="score_only", winner="them"), tag("serve_error", unsure=True), 500.0)
        self.assertEqual((new["outcome"], new["actor"], new["outcome_confidence"], new["phase"]), ("serve_error", "us", "low", "serve"))
        old = row(winner="them", outcome="serve_error", actor="us", phase="serve", phase_confidence="medium")
        self.assertEqual(tc.apply_row(old, tag("kill"), 500.0)["phase"], "unknown")

        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "rallies.csv"; src.write_text("x", encoding="utf-8")
            manifest = {"observed_chronology": {"rallies_sha256": hashlib.sha256(b"x").hexdigest()}}
            with self.assertRaisesRegex(tc.TagError, "score-bearing"):
                tc.rebind_decisions(manifest, src, [row()], [row(winner="them")], "y")
            tc.rebind_decisions(manifest, src, [row()], [row(outcome="kill")], "y")
            self.assertEqual(manifest["observed_chronology"]["rallies_sha256"], hashlib.sha256(b"y").hexdigest())

        rows = {1: row(rally="1", serving="them")}
        for zone, label in tc.LABEL_BY_SETTER_ZONE.items():
            zones = [1, 2, 3, 4, 5, 6]
            self.assertEqual(tc.anchor_for(lineup(zones=zones, setter=zones[zone - 1]), rows)["start_rotation"]["label"], label)
        with self.assertRaisesRegex(tc.TagError, "served first"):
            tc.anchor_for(lineup(first_server="us"), rows)
        self.assertEqual(tc.on_court_for(lineup(), row(rally="1"), tag("kill"), [])["players"], [1, 2, 3, 4, 9, 6])
        self.assertIsNone(tc.on_court_for(lineup(time=95.0), row(rally="1"), tag("kill"), []))


class AiTagsTest(unittest.TestCase):
    def test_ai_precedence_clear_and_fallback(self):
        tc.validate_ai_event(ai())
        tc.validate_ai_event(ai(confidence="low"))
        for bad in (ai(source="human"), ai(confidence="medium"), ai(by="ZQ"), ai(confidence="low", doubts=[]),
                    ai(unsure=True), ai(player=1000)):
            with self.subTest(bad=bad), self.assertRaises(tc.TagError):
                tc.validate_ai_event(bad)

        ev = ai("kill", player=7, details={"end": {"type": "tip"}, "serve": {"zone": 9}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ai-tags.jsonl"
            path.write_text(json.dumps(ev), encoding="utf-8")
            state = tc.load_ai_state(path)
            with self.assertRaisesRegex(tc.TagError, "line 1.*#7"):
                tc.load_ai_state(path, {"numbers": [8], "liberos": []})
        self.assertEqual(state["rallies"]["1:5"]["details"], {"end": {"type": "tip"}})
        self.assertNotIn("details", tc.effective_state(tc.replay([]), state)[0]["rallies"]["1:5"])

        human = tc.replay([json.dumps(tag("attack_error", rally=1))])
        ai_state = {"rallies": {"1:1": ai(rally=1), "1:2": ai(rally=2), "1:3": ai(rally=3, confidence="low")},
                    "lineups": {"1": dict(lineup(), source="ai", confidence="low", doubts=[{"field": "zones", "note": "5/6"}])}}
        merged, report = tc.effective_state(human, ai_state)
        self.assertEqual((merged["rallies"]["1:1"]["outcome"], merged["rallies"]["1:2"]["source"]), ("attack_error", "ai"))
        self.assertEqual(report, {"ai_used": ["1:2", "1:3"], "ai_provisional": ["1:3"], "ai_pending": ["lineup 1"]})
        self.assertNotIn("1", merged["lineups"])
        clear = {"type": "rally", "set": 1, "rally": 2, "outcome": None, "at": "2026-12-20T10:00:00+00:00"}
        for confidence in tc.AI_CONFIDENCE:
            rejected = {"rallies": {"1:2": ai(rally=2, confidence=confidence)}, "lineups": {}}
            self.assertNotIn("1:2", tc.effective_state(tc.replay([json.dumps(clear)]), rejected)[0]["rallies"])
        # A person's tag replaces a published provisional one.
        self.assertFalse(tc.is_published(tag("kill", at="2026-12-20T10:00:00+00:00"), tc.tag_id(ai(confidence="low"))))

        if (REPO / "data" / SEASON / "matches" / MATCH / "manifest.json").is_file():
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                rel = Path("data") / SEASON / "matches" / MATCH
                shutil.copytree(REPO / rel, root / rel)
                p = tc.paths(root, SEASON, MATCH)
                p["ai"].write_text(json.dumps(dict(lineup(), source="ai", confidence="low", doubts=[{"field": "zones", "note": "5/6"}])) + "\n", encoding="utf-8")
                self.assertFalse(tc.has_tags(root, SEASON, MATCH))
                p["ai"].write_text(json.dumps(ai(rally=1, confidence="low")) + "\n", encoding="utf-8")
                self.assertTrue(tc.has_tags(root, SEASON, MATCH))
                p["ai"].write_text(json.dumps(ai(rally=1, player=1000)) + "\n", encoding="utf-8")
                p["tagging"].mkdir(parents=True)
                (p["tagging"] / "tags.jsonl").write_text("", encoding="utf-8")
                self.assertTrue(tc.has_tags(root, SEASON, MATCH))
                self.assertIn("AI pre-tags ignored", tc.build_candidate(root, SEASON, MATCH)[1]["ai_error"])


class PublishedTagsTest(unittest.TestCase):
    AT, LATER = "2026-12-20T10:00:00.000001+00:00", "2026-12-20T11:00:00.000001+00:00"

    def record(self, actor, outcome="kill", skill="attack"):
        return {"set": 1, "rally": 5, "actions": [{"side": "us", "skill": skill, "actor": actor, "outcome": outcome}]}

    def test_carry_over_and_corrections_diff(self):
        old, new = tag("kill", at=self.AT, by="ZQ"), tag("kill", at=self.LATER)
        self.assertEqual((tc.is_published(old, tc.tag_id(old)), tc.is_published(new, tc.tag_id(old))), (True, False))
        ai_ev = tag("kill", player=7, source="ai", confidence="high")
        self.assertEqual(tc.tag_id(ai_ev), tc.tag_id(dict(ai_ev, by="ZQ")))
        self.assertFalse(tc.is_published(tag("kill", at=self.AT), tc.tag_id(ai_ev)))
        for text in ("[]", '{"rallies": {}}', '{"rallies": {"1:5": 3}, "lineups": {}}', "{"):
            with self.assertRaisesRegex(tc.TagError, tc.MARKS):
                tc.parse_marks(text)

        ev = tag("kill", player=7, server=8, at=self.AT, details={"serve": {"type": "float", "zone": 5}, "end": {"type": "tip"}})
        r = row(outcome="kill", actor="us", outcome_confidence="medium")
        rec = lambda e: {"set": 1, "rally": 5, "actions": tc.rally_actions(r, e)}
        by_hand = rec(dict(ev, details={"serve": {"type": "float", "zone": 1}, "end": {"type": "tip"}}))
        side = lambda rr, x: {"rows": {"1:5": rr}, "records": {"1:5": x} if x else {}, "anchors": {}}
        self.assertEqual(tc.published_changes(side(r, by_hand), side(r, rec(ev)))["lines"], ["Set 1, rally 5: serve zone 1 → 5"])
        self.assertEqual(tc.published_changes(side(row(), None), side(r, self.record(121)))["new"], 1)

        def s_(actor, mark=None, anchor="R1"):
            return {"rows": {"1:5": row()}, "records": {"1:5": self.record(actor)} if actor else {},
                    "anchors": {"1": {"start_rotation": {"label": anchor}}},
                    "marks": {"rallies": {"1:5": mark} if mark else {}, "lineups": {}}}
        start = s_(None)
        kept = tc.carry_over(start, s_(121, self.AT), s_(None))["rallies"]["1:5"]
        self.assertEqual((kept["id"], kept["record"]["actions"][0]["actor"]), (self.AT, 121))
        self.assertEqual(tc.carry_over(start, s_(121, self.AT), s_(54))["rallies"]["1:5"], {"id": self.AT})
        self.assertEqual(tc.carry_over(start, start, s_(54)), {"rallies": {}, "lineups": {}})
        e = {"zones": [1, 2, 3, 4, 5, 6], "setter": 1, "libero": 9, "libero_for": [3, 6],
             "first_server": "us", "camera_corner": "left", "substitutions": []}
        s_side = lambda sh, mk={}: {"rows": {}, "records": {}, "anchors": {}, "sheet": sh, "kit": {},
                                    "marks": {"rallies": {}, "lineups": {}, "sheets": mk}}
        base = s_side({"1": e})
        self.assertEqual(tc.carry_over(base, s_side({"1": e, "2": e}, {"2": self.AT}), base)["sheets"],
                         {"2": {"id": self.AT, "entry": e}})
        moved = s_side({"1": {**e, "first_server": "them"}})
        self.assertEqual(tc.carry_over(base, s_side({"1": {**e, "setter": 2}}, {"1": self.AT}), moved)["sheets"],
                         {"1": {"id": self.AT}})


@unittest.skipUnless((REPO / "data" / SEASON / "matches" / MATCH / "manifest.json").is_file(), "published match missing")
class PublishedMatchTest(unittest.TestCase):
    """Tags on a real published match must pass the unchanged recording validators."""

    def setUp(self):
        pub = REPO / "data" / SEASON / "matches" / MATCH
        with (pub / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            self.rows = list(csv.DictReader(fh))
        self.roster = tc.load_roster(REPO, SEASON, MATCH)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def pick(self, serving, winner, start=0):
        for i, r in enumerate(self.rows[start:], start):
            prev = self.rows[i - 1] if i else None
            if r["serving"] == serving and r["winner"] == winner and r["t_score_change"] and r["set"] == "1" \
                    and r["timing_confidence"] not in ("high", "medium") and (prev is None or prev["set"] == "1"):
                return i, r
        self.skipTest("no suitable rally")

    def compile(self, state):
        files, report = tc.compile_match(REPO / "data" / SEASON / "matches" / MATCH,
                                         REPO / "data" / SEASON / "matches" / MATCH, state, self.roster)
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(REPO / "data" / SEASON / "matches" / MATCH / "observations.json", self.tmp / "export/observations.json")
        return files, report

    def validate_tmp(self):
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        return json.loads(res.stdout)

    def test_compile_validate_privacy_and_roster_guards(self):
        numbers = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]]
        _, r1 = self.pick("us", "us")
        _, r2 = self.pick("them", "them")
        tsc1, tsc2 = float(r1["t_score_change"]), float(r2["t_score_change"])
        ai_state = {"rallies": {
            f"1:{r1['rally']}": ai("kill", rally=int(r1["rally"]), player=numbers[0], server=numbers[1],
                                   t_serve=round(tsc1 - 6, 2), t_end=round(tsc1 - 1, 2)),
            f"1:{r2['rally']}": ai("attack_error", confidence="low", rally=int(r2["rally"]), player=numbers[0])},
            "lineups": {}}
        eff, ai_report = tc.effective_state(tc.replay([]), ai_state)
        ai_files, rep_ai = self.compile(eff)
        self.assertEqual((rep_ai["tagged_rallies"], ai_report["ai_provisional"], ai_report["ai_pending"]), (2, [f"1:{r2['rally']}"], []))
        self.assertFalse([rel for rel, text in ai_files.items() if "test-model" in text or '"ai"' in text])

        state = tc.replay([])
        for r, outcome, tsc in ((r1, "kill", tsc1), (r2, "attack_error", tsc2)):
            state["rallies"][f"1:{r['rally']}"] = tag(outcome, rally=int(r["rally"]), player=numbers[0],
                                                     server=numbers[1] if r["serving"] == "us" else None,
                                                     t_serve=round(tsc - 6, 2), t_end=round(tsc - 1, 2), by="zq@example.org")
        files, report = self.compile(state)
        self.assertFalse([rel for rel, text in files.items() if "zq@example" in text], "who tagged leaked")
        self.assertEqual(report["tagged_rallies"], 2)
        self.assertEqual(self.validate_tmp()["reconciliation"]["state"], "verified")

        bad = tc.replay([])
        bad["rallies"][f"1:{r1['rally']}"] = tag("kill", rally=int(r1["rally"]), player=999)
        with self.assertRaisesRegex(tc.TagError, "not on the DWF match roster"):
            self.compile(bad)
        if self.roster["liberos"]:
            _, r_srv = self.pick("us", "them")
            tsc = float(r_srv["t_score_change"])
            bad_srv = tc.replay([])
            bad_srv["rallies"][f"1:{r_srv['rally']}"] = tag("kill", rally=int(r_srv["rally"]), server=self.roster["liberos"][0],
                                                            t_serve=tsc - 6, t_end=tsc - 1)
            with self.assertRaisesRegex(tc.TagError, "libero"):
                self.compile(bad_srv)

    def test_winner_and_first_serve_corrections(self):
        path = REPO / "data" / SEASON / "matches" / "2017564"
        roster = tc.load_roster(REPO, SEASON, "2017564")
        read = lambda text: {(r["set"], r["rally"]): r for r in csv.DictReader(io.StringIO(text))}
        old = read((path / "rallies.csv").read_text(encoding="utf-8"))
        flip = lambda n, **kw: {"type": "winner", "set": 1, "rally": n, "at": "2026-12-26T10:00:00+00:00",
                                "winner": {"us": "them", "them": "us"}[old[("1", str(n))]["winner"]], **kw}
        compiled = lambda *events: tc.compile_match(path, path, tc.replay([json.dumps(e) for e in events]), roster)
        ended = tag("kill", rally=33, player=None, t_serve=None, t_end=None, at="2026-12-26T09:00:00+00:00")
        files, report = compiled(ended, flip(33), flip(36))
        new = read(files["export/rallies.csv"])
        self.assertEqual({k for k in old if old[k]["winner"] != new[k]["winner"]}, {("1", "33"), ("1", "36")})
        self.assertEqual((new[("1", "33")]["outcome"], len(report["winners_corrected"])), ("unknown", 2))
        with self.assertRaisesRegex(tc.TagError, "set 1: .* 1 point too"):
            compiled(flip(33))
        undo = [flip(n, winner=None, at="2026-12-26T11:00:00+00:00") for n in (33, 36)]
        self.assertEqual(read(compiled(flip(33), flip(36), *undo)[0]["export/rallies.csv"]), old)

        r_mk = lambda n, w, us, th: row(rally=str(n), winner=w, serving="us", score_us_before=str(us), score_them_before=str(th),
                                        score_us_after=str(us + (w == "us")), score_them_after=str(th + (w == "them")))
        rows_end = {(1, 48): r_mk(48, "us", 24, 23), (1, 47): r_mk(47, "them", 24, 22), (1, 46): r_mk(46, "us", 23, 22)}
        with self.assertRaisesRegex(tc.TagError, "rally 47 would end at 25-22"):
            tc.correct_winners({"1:47": {"set": 1, "rally": 47, "winner": "us"}, "1:48": {"set": 1, "rally": 48, "winner": "them"}}, rows_end, {})

        # First-serve correction: human lineup can flip, sheet/ai cannot.
        path79 = REPO / "data" / SEASON / "matches" / "2017479"
        roster79 = tc.load_roster(REPO, SEASON, "2017479")
        with (path79 / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            logged = next(r for r in csv.DictReader(fh) if (r["set"], r["rally"]) == ("4", "1"))
        other = {"us": "them", "them": "us"}[logged["serving"]]
        six = [n for n in roster79["numbers"] if n not in roster79["liberos"]][:6]
        ev = lineup(set=4, zones=six, setter=six[0], libero=None, libero_for=None, first_server=other,
                    video_id=logged["video_id"], time=5640.0, at="2026-12-26T10:00:00+00:00")
        files79, rep79 = tc.compile_match(path79, path79, tc.replay([json.dumps(ev)]), roster79)
        served = {(r["set"], r["rally"]): r["serving"] for r in csv.DictReader(io.StringIO(files79["export/rallies.csv"]))}
        self.assertEqual((served[("4", "1")], len(rep79["first_serves_corrected"])), (other, 1))
        for source in ("sheet", "ai"):
            with self.assertRaisesRegex(tc.TagError, "served first"):
                tc.compile_match(path79, path79, dict(tc.replay([]), lineups={"4": dict(ev, source=source)}), roster79)

        # Observed chronology hash rebinds to tagged CSV.
        chron_match = next((d.name for d in sorted((REPO / "data" / SEASON / "matches").iterdir())
                            if (d / "rallies.csv").is_file() and json.loads((d / "manifest.json").read_text()).get("observed_chronology")), None)
        if chron_match:
            pub = REPO / "data" / SEASON / "matches" / chron_match
            with (pub / "rallies.csv").open(newline="", encoding="utf-8") as fh:
                r0 = next(csv.DictReader(fh))
            st = tc.replay([])
            st["rallies"][f"{r0['set']}:{r0['rally']}"] = tag("net_fault", set=int(r0["set"]), rally=int(r0["rally"]), t_serve=None, t_end=None)
            files_c, _ = tc.compile_match(pub, pub, st, tc.load_roster(REPO, SEASON, chron_match))
            chron = json.loads(files_c["export/manifest.json"])["observed_chronology"]
            self.assertEqual(chron["rallies_sha256"], hashlib.sha256(files_c["export/rallies.csv"].encode()).hexdigest())


if __name__ == "__main__":
    unittest.main()
