import csv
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


class ReplayTest(unittest.TestCase):
    def test_last_write_wins_and_clear(self):
        lines = [json.dumps(tag("kill", player=7)), json.dumps(tag("kill", player=8)),
                 json.dumps(dict(tag("ace"), rally=6)), json.dumps({"type": "rally", "set": 1, "rally": 6, "outcome": None})]
        state = tc.replay(lines)
        self.assertEqual(list(state["rallies"]), ["1:5"])
        self.assertEqual(state["rallies"]["1:5"]["player"], 8)

    def test_merged_logs_apply_by_server_time(self):
        older = json.dumps(dict(tag("kill", player=7), at="2026-12-19T10:00:00+00:00"))
        newer = json.dumps(dict(tag("kill", player=8), at="2026-12-19T11:00:00+00:00"))
        self.assertEqual(tc.replay([newer, older])["rallies"]["1:5"]["player"], 8)

    def test_microsecond_stamps_order_within_a_second(self):
        first = json.dumps(dict(tag("kill", player=7), at="2026-12-19T10:00:00.100000+00:00"))
        second = json.dumps(dict(tag("kill", player=8), at="2026-12-19T10:00:00.900000+00:00"))
        self.assertEqual(tc.replay([second, first])["rallies"]["1:5"]["player"], 8)

    def test_remove_drops_sub_and_timeout(self):
        state = tc.replay([
            json.dumps({"type": "sub", "id": "a", "set": 1, "before_rally": 3, "out": 1, "in": 7}),
            json.dumps({"type": "timeout", "id": "b", "set": 1, "before_rally": 4, "team": "us"}),
            json.dumps({"type": "remove", "id": "a"}),
        ])
        self.assertEqual(list(state["subs"]), [])
        self.assertEqual(list(state["timeouts"]), ["b"])

    def test_bad_line_names_line_number(self):
        with self.assertRaisesRegex(tc.TagError, "line 2"):
            tc.replay([json.dumps(tag("kill")), json.dumps(tag("smash"))])

    def test_tagger_initials(self):
        tc.validate_event(tag("kill", by="ГМ"))
        for bad in ("", "x" * 17, "a b", 5):
            with self.assertRaises(tc.TagError):
                tc.validate_event(tag("kill", by=bad))

    def test_event_validation(self):
        for bad in (lineup(zones=[1, 1, 2, 3, 4, 5]), lineup(setter=42), lineup(libero=3),
                    tag("kill", t_serve=100.0, t_end=99.0), tag("kill", player=1000),
                    {"type": "sub", "id": "x", "set": 1, "before_rally": 2, "out": 4, "in": 4}):
            with self.assertRaises(tc.TagError, msg=bad):
                tc.validate_event(bad)


class ActionsTest(unittest.TestCase):
    def test_our_serve_then_kill(self):
        acts = tc.rally_actions(row(), tag("kill", player=7, server=2))
        self.assertEqual(summarize(acts), [(1, "us", "serve", 2, "in_play"), (2, "us", "attack", 7, "kill")])
        self.assertEqual([a["time"] for a in acts], [90.0, 99.0])

    def test_server_needs_serve_mark_unless_serve_ended_rally(self):
        acts = tc.rally_actions(row(), tag("kill", player=7, server=2, t_serve=None))
        self.assertEqual(summarize(acts), [(1, "us", "attack", 7, "kill")])
        acts = tc.rally_actions(row(winner="them"), tag("serve_error", player=2, t_serve=None))
        self.assertEqual(summarize(acts), [(1, "us", "serve", 2, "error")])

    def test_their_ace_names_our_receiver(self):
        r = row(serving="them", winner="them")
        acts = tc.rally_actions(r, tag("ace", player=4))
        self.assertEqual(summarize(acts), [(1, "them", "serve", None, "ace"), (2, "us", "reception", 4, "error")])

    def test_graded_receiver_kept_on_reception_ending_points(self):
        rec = {"player": 4, "grade": "error"}
        ace = tc.rally_actions(row(serving="them", winner="them"), tag("ace", reception=rec))
        self.assertEqual(summarize(ace), [(1, "them", "serve", None, "ace"), (2, "us", "reception", 4, "error")])
        err = tc.rally_actions(row(serving="them", winner="them"), tag("reception_error", reception=rec))
        self.assertEqual(summarize(err), [(1, "us", "reception", 4, "error")])
        same = tc.rally_actions(row(serving="them", winner="them"), tag("ace", player=4, reception=rec))
        self.assertEqual(summarize(same), summarize(ace))
        for outcome in ("ace", "reception_error"):
            with self.assertRaises(tc.TagError):
                tc.rally_actions(row(serving="them", winner="them"), tag(outcome, player=7, reception=rec))

    def test_reception_grade_on_their_serve(self):
        r = row(serving="them", winner="us")
        acts = tc.rally_actions(r, tag("kill", player=7, reception={"player": 9, "grade": "positive"}))
        self.assertEqual(summarize(acts), [(1, "us", "reception", 9, "positive"), (2, "us", "attack", 7, "kill")])
        self.assertEqual(acts[0]["time"], 91.0)

    def test_we_got_blocked(self):
        r = row(winner="them", serving="them")
        acts = tc.rally_actions(r, tag("block", player=7))
        self.assertEqual(summarize(acts), [(1, "us", "attack", 7, "blocked_terminal"), (2, "them", "block", None, "point")])

    def test_errors_without_player_slot_add_no_action(self):
        self.assertEqual(tc.rally_actions(row(winner="them"), tag("net_fault", player=7)), [])

    def test_serve_outcome_must_match_server(self):
        with self.assertRaises(tc.TagError):
            tc.rally_actions(row(serving="them"), tag("ace", player=2))

    def test_unknown_serving_takes_side_from_serve_ending(self):
        acts = tc.rally_actions(row(serving="unknown", winner="them"), tag("ace", player=4))
        self.assertEqual(summarize(acts), [(1, "them", "serve", None, "ace"), (2, "us", "reception", 4, "error")])

    def test_reception_error_must_end_the_point(self):
        r = row(serving="them", winner="them")
        with self.assertRaisesRegex(tc.TagError, "reception graded as error"):
            tc.rally_actions(r, tag("kill", reception={"player": 9, "grade": "error"}))
        acts = tc.rally_actions(r, tag("reception_error", player=9, reception={"player": 9, "grade": "error"}))
        self.assertEqual(summarize(acts), [(1, "us", "reception", 9, "error")])

    def test_incompatible_published_phase_is_cleared(self):
        old = row(winner="them", outcome="serve_error", actor="us", phase="serve", phase_confidence="medium")
        new = tc.apply_row(old, tag("kill"), 500.0)
        self.assertEqual((new["phase"], new["phase_confidence"]), ("unknown", "unknown"))
        kept = tc.apply_row(row(phase="transition", phase_confidence="medium"), tag("kill"), 500.0)
        self.assertEqual(kept["phase"], "transition")

    def test_rebind_refuses_changed_scores(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "rallies.csv"
            src.write_text("x", encoding="utf-8")
            import hashlib
            manifest = {"observed_chronology": {"rallies_sha256": hashlib.sha256(b"x").hexdigest()}}
            with self.assertRaisesRegex(tc.TagError, "score-bearing"):
                tc.rebind_decisions(manifest, src, [row()], [row(winner="them")], "y")
            tc.rebind_decisions(manifest, src, [row()], [row(outcome="kill")], "y")
            self.assertEqual(manifest["observed_chronology"]["rallies_sha256"], hashlib.sha256(b"y").hexdigest())

    def test_row_update(self):
        new = tc.apply_row(row(visibility="score_only", winner="them"), tag("serve_error", unsure=True), 500.0)
        self.assertEqual((new["outcome"], new["actor"], new["outcome_confidence"]), ("serve_error", "us", "low"))
        self.assertEqual((new["visibility"], new["phase"], new["phase_confidence"]), ("partial", "serve", "low"))
        self.assertEqual((new["t_serve"], new["t_end"], new["timing_confidence"]), ("90.00", "99.00", "medium"))

    def test_rotation_label_from_setter_zone(self):
        rows = {1: row(rally="1", serving="them")}
        for zone, label in tc.LABEL_BY_SETTER_ZONE.items():
            zones = [1, 2, 3, 4, 5, 6]
            a = tc.anchor_for(lineup(zones=zones, setter=zones[zone - 1]), rows)
            self.assertEqual(a["start_rotation"]["label"], label)
        with self.assertRaisesRegex(tc.TagError, "served first"):
            tc.anchor_for(lineup(first_server="us"), rows)

    def test_on_court_swaps_libero_only_before_first_serve(self):
        on = tc.on_court_for(lineup(), row(rally="1"), tag("kill"), [])
        self.assertEqual(on["players"], [1, 2, 3, 4, 9, 6])
        self.assertIsNone(tc.on_court_for(lineup(time=95.0), row(rally="1"), tag("kill"), []))
        self.assertIsNone(tc.on_court_for(lineup(), row(rally="2"), tag("kill"), []))


@unittest.skipUnless((REPO / "recordings/matches" / SEASON / MATCH / "manifest.json").is_file(), "published match missing")
def ai(outcome="kill", confidence="high", doubts=None, **kw):
    ev = tag(outcome, source="ai", confidence=confidence, model="test-model",
             doubts=doubts if doubts is not None else ([] if confidence == "high" else
                                                       [{"field": "player", "note": "shirt not readable at 98.0"}]))
    ev.pop("unsure")
    ev.update(kw)
    return ev


class AiTagsTest(unittest.TestCase):
    """AI pre-tags: the format the video-analysis skill writes and the human > AI-high merge."""

    def write(self, *events):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        path = d / "ai.jsonl"
        path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        return path

    def test_valid_events(self):
        tc.validate_ai_event(ai())
        tc.validate_ai_event(ai(confidence="low"))
        tc.validate_ai_event(dict(lineup(), source="ai", confidence="high", doubts=[]))

    def test_rejects_bad_events(self):
        bad = [
            ai(source="human"), ai(confidence="medium"), ai(by="ZQ"), ai(outcome=None),
            ai(confidence="low", doubts=[]),                       # low must say what is in doubt
            ai(doubts=[{"field": "outcome", "note": "block or out?"}]),  # high must have none
            ai(doubts=[{"field": "zones", "note": "x"}]),          # not a rally field
            ai(doubts=[{"field": "player", "note": ""}]),
            ai(doubts=[{"field": "player", "note": "x" * 301}]),
            ai(unsure=True), dict(ai(), type="sub"), ai(player=1000),
        ]
        for ev in bad:
            with self.subTest(ev=ev), self.assertRaises(tc.TagError):
                tc.validate_ai_event(ev)

    def test_load_last_line_wins_and_roster(self):
        path = self.write(ai(player=7), ai(rally=5, outcome="block", player=8, confidence="low"))
        st = tc.load_ai_state(path)
        self.assertEqual((st["rallies"]["1:5"]["outcome"], st["rallies"]["1:5"]["confidence"]), ("block", "low"))
        with self.assertRaisesRegex(tc.TagError, "line 2.*#8"):
            tc.load_ai_state(path, {"numbers": [7], "liberos": []})
        self.assertEqual(tc.load_ai_state(path.parent / "missing.jsonl"), {"rallies": {}, "lineups": {}})

    def test_human_wins_then_ai_high_low_held(self):
        human = tc.replay([json.dumps(tag("attack_error", rally=1))])
        ai_state = {"rallies": {"1:1": ai(rally=1), "1:2": ai(rally=2), "1:3": ai(rally=3, confidence="low")},
                    "lineups": {"1": dict(lineup(), source="ai", confidence="low",
                                          doubts=[{"field": "zones", "note": "5 and 6 may be swapped"}])}}
        state, report = tc.effective_state(human, ai_state)
        self.assertEqual(state["rallies"]["1:1"]["outcome"], "attack_error")   # the person's tag
        self.assertEqual(state["rallies"]["1:2"]["source"], "ai")               # AI high counts
        self.assertNotIn("1:3", state["rallies"])                               # AI low waits
        self.assertNotIn("1", state["lineups"])
        self.assertEqual(report, {"ai_used": ["1:2"], "ai_pending": ["1:3", "lineup 1"]})
        self.assertNotIn("1:2", human["rallies"], "the human state is not modified")


class AiRejectAndFallbackTest(unittest.TestCase):
    """A person's clear rejects an AI tag; an invalid AI file never blocks people's tags."""

    def test_clear_rejects_ai_tag(self):
        clear = {"type": "rally", "set": 1, "rally": 2, "outcome": None, "at": "2026-12-20T10:00:00+00:00"}
        human = tc.replay([json.dumps(clear)])
        self.assertIn("1:2", human["cleared"])
        state, report = tc.effective_state(human, {"rallies": {"1:2": ai(rally=2)}, "lineups": {}})
        self.assertNotIn("1:2", state["rallies"])
        self.assertEqual(report["ai_used"], [])
        # Tagging the rally again lifts the rejection.
        again = dict(tag("kill", rally=2), at="2026-12-20T11:00:00+00:00")
        self.assertNotIn("1:2", tc.replay([json.dumps(clear), json.dumps(again)])["cleared"])

    def make_repo(self, ai_lines):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        for rel in (f"recordings/matches/{SEASON}/{MATCH}", f"recordings/player-evidence/{SEASON}/{MATCH}"):
            shutil.copytree(REPO / rel, root / rel)
        (root / "data/rosters" / SEASON).mkdir(parents=True)
        shutil.copy2(REPO / "data/rosters" / SEASON / f"{MATCH}.json", root / "data/rosters" / SEASON)
        p = tc.paths(root, SEASON, MATCH)
        p["ai"].parent.mkdir(parents=True)
        p["ai"].write_text("".join(json.dumps(e) + "\n" for e in ai_lines), encoding="utf-8")
        return root, p

    def test_invalid_ai_file_is_ignored_when_compiling(self):
        root, p = self.make_repo([ai(rally=1, player=1000)])
        p["tagging"].mkdir(parents=True)
        (p["tagging"] / "tags.jsonl").write_text("", encoding="utf-8")
        _, report = tc.build_candidate(root, SEASON, MATCH)
        self.assertIn("AI pre-tags ignored", report["ai_error"])

    def test_has_tags(self):
        root, p = self.make_repo([ai(rally=1, confidence="low")])
        self.assertFalse(tc.has_tags(root, SEASON, MATCH))          # low alone publishes nothing
        p["ai"].write_text(json.dumps(ai(rally=1)) + "\n", encoding="utf-8")
        self.assertTrue(tc.has_tags(root, SEASON, MATCH))           # a high AI tag is enough
        p["ai"].write_text("{broken\n", encoding="utf-8")
        self.assertFalse(tc.has_tags(root, SEASON, MATCH))
        p["tagging"].mkdir(parents=True)
        (p["tagging"] / "tags.jsonl").write_text("", encoding="utf-8")
        self.assertTrue(tc.has_tags(root, SEASON, MATCH))


class PublishedMatchTest(unittest.TestCase):
    """Tags on a real published match must pass the unchanged recording validators."""

    def setUp(self):
        pub = REPO / "recordings/matches" / SEASON / MATCH
        with (pub / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            self.rows = list(csv.DictReader(fh))
        self.roster = tc.load_roster(REPO, SEASON, MATCH)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def pick(self, serving, winner, start=0):
        for i, r in enumerate(self.rows[start:], start):
            prev = self.rows[i - 1] if i else None
            # Leave room before the scoreboard update for synthetic times.
            if r["serving"] == serving and r["winner"] == winner and r["t_score_change"] and r["set"] == "1" \
                    and r["timing_confidence"] not in ("high", "medium") and (prev is None or prev["set"] == "1"):
                return i, r
        self.skipTest("no suitable rally")

    def compile(self, state):
        files, report = tc.compile_match(REPO / "recordings/matches" / SEASON / MATCH,
                                         REPO / "recordings/player-evidence" / SEASON / MATCH, state, self.roster)
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(REPO / "recordings/matches" / SEASON / MATCH / "observations.json", self.tmp / "export/observations.json")
        return files, report

    def test_ai_high_tags_compile_and_validate(self):
        numbers = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]]
        _, r1 = self.pick("us", "us")
        _, r2 = self.pick("them", "them")
        tsc = float(r1["t_score_change"])
        ai_state = {"rallies": {
            f"1:{r1['rally']}": ai("kill", rally=int(r1["rally"]), player=numbers[0], server=numbers[1],
                                   t_serve=round(tsc - 6, 2), t_end=round(tsc - 1, 2)),
            f"1:{r2['rally']}": ai("attack_error", confidence="low", rally=int(r2["rally"]), player=numbers[0])},
            "lineups": {}}
        state, ai_report = tc.effective_state(tc.replay([]), ai_state)
        files, report = self.compile(state)
        self.assertEqual(report["tagged_rallies"], 1)
        self.assertEqual(ai_report["ai_pending"], [f"1:{r2['rally']}"])
        self.assertFalse([rel for rel, text in files.items() if "test-model" in text or '"ai"' in text])
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO,
                             capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)

    def test_candidate_passes_validators(self):
        numbers = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]]
        state = tc.replay([])
        _, r1 = self.pick("us", "us")
        _, r2 = self.pick("them", "them")
        for r, outcome in ((r1, "kill"), (r2, "attack_error")):
            tsc = float(r["t_score_change"])
            state["rallies"][f"1:{r['rally']}"] = tag(outcome, rally=int(r["rally"]), player=numbers[0],
                                                     server=numbers[1] if r["serving"] == "us" else None,
                                                     t_serve=round(tsc - 6, 2), t_end=round(tsc - 1, 2),
                                                     by="ZQinitials")
        files, report = self.compile(state)
        self.assertFalse([rel for rel, text in files.items() if "ZQinitials" in text], "tagger initials leaked")
        self.assertEqual(report["tagged_rallies"], 2)
        self.assertEqual(report["player_actions"], 3)
        out = list(csv.DictReader(io.StringIO(files["export/rallies.csv"])))
        self.assertEqual([(r["set"], r["rally"]) for r in out], [(r["set"], r["rally"]) for r in self.rows])
        self.assertEqual([r["winner"] for r in out], [r["winner"] for r in self.rows])
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO,
                             capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        self.assertEqual(json.loads(res.stdout)["reconciliation"]["state"], "verified")

    def test_retag_without_actions_drops_earlier_record(self):
        doc = json.loads((REPO / "recordings/player-evidence" / SEASON / MATCH / "player-actions.json").read_text())
        rec = next((r for r in doc["rallies"] if r["actions"]), None)
        if rec is None:
            self.skipTest("no coded rally")
        state = tc.replay([])
        state["rallies"][f"{rec['set']}:{rec['rally']}"] = tag("net_fault", set=rec["set"], rally=rec["rally"],
                                                               t_serve=None, t_end=None)
        files, report = self.compile(state)
        out = json.loads(files["player-evidence/player-actions.json"])
        self.assertNotIn((rec["set"], rec["rally"]), [(r["set"], r["rally"]) for r in out["rallies"]])
        self.assertEqual(len(report["replaced_records"]), 1)

    def test_review_counters_follow_tags(self):
        for match in sorted(p.name for p in (REPO / "recordings/matches" / SEASON).iterdir()):
            pub = REPO / "recordings/matches" / SEASON / match
            notes = json.loads((pub / "manifest.json").read_text()).get("review_notes") or {}
            with (pub / "rallies.csv").open(newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            r = next((r for r in rows if r["review_status"] == "not_reviewed"), None)
            if "reviewed_rallies" in notes and r is not None:
                break
        else:
            self.skipTest("no match with review counters and unreviewed rallies")
        state = tc.replay([])
        state["rallies"][f"{r['set']}:{r['rally']}"] = tag("net_fault", set=int(r["set"]), rally=int(r["rally"]),
                                                           t_serve=None, t_end=None)
        files, _ = tc.compile_match(pub, REPO / "recordings/player-evidence" / SEASON / match, state,
                                    tc.load_roster(REPO, SEASON, match))
        out = json.loads(files["export/manifest.json"])["review_notes"]
        self.assertEqual(out["reviewed_rallies"], notes["reviewed_rallies"] + 1)
        self.assertEqual(out["reviewed_classified"], notes["reviewed_classified"] + 1)
        self.assertEqual(out["not_reviewed"], notes["not_reviewed"] - 1)
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(pub / "observations.json", self.tmp / "export/observations.json")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO,
                             capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)

    def test_reviewed_chronology_rebound_to_tagged_log(self):
        match = next((d.name for d in sorted((REPO / "recordings/matches" / SEASON).iterdir())
                      if json.loads((d / "manifest.json").read_text()).get("observed_chronology")), None)
        if match is None:
            self.skipTest("no match with an observed chronology decision")
        pub = REPO / "recordings/matches" / SEASON / match
        with (pub / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            r = next(csv.DictReader(fh))
        state = tc.replay([])
        state["rallies"][f"{r['set']}:{r['rally']}"] = tag("net_fault", set=int(r["set"]), rally=int(r["rally"]),
                                                           t_serve=None, t_end=None)
        files, _ = tc.compile_match(pub, REPO / "recordings/player-evidence" / SEASON / match, state,
                                    tc.load_roster(REPO, SEASON, match))
        import hashlib
        chron = json.loads(files["export/manifest.json"])["observed_chronology"]
        self.assertEqual(chron["rallies_sha256"], hashlib.sha256(files["export/rallies.csv"].encode()).hexdigest())
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(pub / "observations.json", self.tmp / "export/observations.json")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO,
                             capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        self.assertEqual(json.loads(res.stdout)["reconciliation"]["state"], "verified")

    def test_unrostered_shirt_rejected(self):
        state = tc.replay([])
        _, r = self.pick("us", "us")
        state["rallies"][f"1:{r['rally']}"] = tag("kill", rally=int(r["rally"]), player=999)
        with self.assertRaisesRegex(tc.TagError, "not on the DWF match roster"):
            self.compile(state)

    def test_libero_cannot_serve(self):
        if not self.roster["liberos"]:
            self.skipTest("no libero on roster")
        state = tc.replay([])
        _, r = self.pick("us", "them")
        tsc = float(r["t_score_change"])
        state["rallies"][f"1:{r['rally']}"] = tag("kill", rally=int(r["rally"]), server=self.roster["liberos"][0],
                                                 t_serve=tsc - 6, t_end=tsc - 1)
        with self.assertRaisesRegex(tc.TagError, "libero"):
            self.compile(state)


if __name__ == "__main__":
    unittest.main()
