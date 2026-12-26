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

    def test_who_tagged(self):
        for good in ("ГМ", "zoe.de-vries+tags@example.org"):
            tc.validate_event(tag("kill", by=good))
        for bad in ("", "x" * 17, "a b", 5, "@", "a b@example.org", "a@b@c", "a@<b>"):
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

    def test_a_named_server_needs_no_serve_mark(self):
        acts = tc.rally_actions(row(), tag("kill", player=7, server=2, t_serve=None))
        self.assertEqual(summarize(acts), [(1, "us", "serve", 2, "in_play"), (2, "us", "attack", 7, "kill")])
        self.assertLessEqual(acts[0]["time"], acts[1]["time"])
        self.assertEqual(summarize(tc.rally_actions(row(winner="them"), tag("net_fault", server=2, t_serve=None))),
                         [(1, "us", "serve", 2, "in_play")])
        acts = tc.rally_actions(row(winner="them"), tag("serve_error", player=2, t_serve=None))
        self.assertEqual(summarize(acts), [(1, "us", "serve", 2, "error")])

    def test_who_served_when_the_log_does_not_say(self):
        r = row(serving="unknown")
        acts = tc.rally_actions(r, tag("kill", player=7, server=2))
        self.assertEqual(summarize(acts), [(1, "us", "serve", 2, "in_play"), (2, "us", "attack", 7, "kill")])
        acts = tc.rally_actions(r, tag("kill", player=7, reception={"player": 9, "grade": "positive"}))
        self.assertEqual(summarize(acts), [(1, "us", "reception", 9, "positive"), (2, "us", "attack", 7, "kill")])
        acts = tc.rally_actions(r, tag("kill", player=7, details={"serve": {"type": "float", "side": "them"}}))
        self.assertEqual(summarize(acts), [(1, "them", "serve", None, "in_play"), (2, "us", "attack", 7, "kill")])
        self.assertEqual(summarize(tc.rally_actions(r, tag("kill", player=7))), [(1, "us", "attack", 7, "kill")])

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


@unittest.skipUnless((REPO / "data" / SEASON / "matches" / MATCH / "manifest.json").is_file(), "published match missing")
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

    def test_details_of_an_ai_are_shown_but_never_published_alone(self):
        ev = ai("kill", player=7, details={"end": {"type": "tip"}, "serve": {"zone": 9}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ai-tags.jsonl"
            path.write_text(json.dumps(ev), encoding="utf-8")
            state = tc.load_ai_state(path)
        self.assertEqual(state["rallies"]["1:5"]["details"], {"end": {"type": "tip"}})  # a bad value never costs the tag
        used, _ = tc.effective_state(tc.replay([]), state)
        self.assertNotIn("details", used["rallies"]["1:5"])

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
        # So does taking the clear back, for this rally only.
        undo = {"type": "remove", "id": "clear:1:2", "at": "2026-12-20T10:00:05+00:00"}
        self.assertNotIn("1:2", tc.replay([json.dumps(clear), json.dumps(undo)])["cleared"])
        self.assertIn("1:2", tc.replay([json.dumps(clear), json.dumps(dict(undo, id="clear:1:20"))])["cleared"])

    def make_repo(self, ai_lines):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        rel = Path("data") / SEASON / "matches" / MATCH
        shutil.copytree(REPO / rel, root / rel)
        p = tc.paths(root, SEASON, MATCH)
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


class PublishedTagsTest(unittest.TestCase):
    """Which tags the published data already includes, and what happens to later corrections."""

    AT, LATER = "2026-12-20T10:00:00.000001+00:00", "2026-12-20T11:00:00.000001+00:00"

    def record(self, actor, outcome="kill", skill="attack"):
        return {"set": 1, "rally": 5, "actions": [
            {"side": "us", "skill": skill, "actor": actor, "outcome": outcome}]}

    def test_only_a_later_tag_is_new(self):
        old, new = tag("kill", at=self.AT, by="ZQ"), tag("kill", at=self.LATER)
        self.assertFalse(tc.is_published(old, None))
        self.assertTrue(tc.is_published(old, tc.tag_id(old)))
        self.assertFalse(tc.is_published(new, tc.tag_id(old)))
        self.assertTrue(tc.is_published(old, tc.tag_id(new)))

    def test_tags_without_a_time_use_their_content_and_never_replace_a_person(self):
        ai = tag("kill", player=7, source="ai", confidence="high")
        self.assertTrue(tc.tag_id(ai).startswith("sha256:"))
        self.assertEqual(tc.tag_id(ai), tc.tag_id(dict(ai, by="ZQ")))  # says nothing about who tagged
        self.assertTrue(tc.is_published(ai, tc.tag_id(ai)))
        self.assertFalse(tc.is_published(dict(ai, player=8), tc.tag_id(ai)))
        self.assertTrue(tc.is_published(ai, self.AT))  # a person's tag was published
        self.assertFalse(tc.is_published(tag("kill", at=self.AT), tc.tag_id(ai)))

    def test_page_shows_the_corrected_rally(self):
        ev = tag("kill", player=121, server=8, t_serve=None, at=self.AT)  # published before a server without a serve mark counted
        r = row(outcome="kill", actor="us", outcome_confidence="medium")
        show = lambda rec, marks, r=r: tc.show_corrections(
            tc.replay([json.dumps(ev)]), {"rallies": marks, "lineups": {}}, [r], {"1:5": rec}, {"part1": 500.0}
        )["rallies"].get("1:5")
        self.assertEqual(show(self.record(54), {}), ev)                  # not published yet: the tag
        self.assertEqual(show(self.record(121), {"1:5": self.AT}), ev)   # published as tagged
        fixed = show(self.record(54), {"1:5": self.AT})
        self.assertEqual((fixed["player"], fixed["corrected"], fixed["t_end"]), (54, True, 99.0))
        self.assertEqual(fixed["server"], 8)
        tc.validate_event(fixed)
        # Once the serve is published, another server there is a correction.
        served = dict(self.record(121), actions=tc.rally_actions(r, dict(ev, server=2)))
        self.assertEqual(show(served, {"1:5": self.AT})["server"], 2)
        withdrawn = dict(r, outcome="unknown", actor="unknown")
        self.assertIsNone(show(self.record(54), {"1:5": self.AT}, withdrawn))  # to tag again

    def test_facts_read_back_what_every_kind_of_tag_publishes(self):
        for r, ev in ((row(), tag("kill", player=7, server=8)), (row(), tag("ace", player=8, server=8)),
                      (row(serving="them"), tag("block", player=7, reception={"player": 3, "grade": "difficult"})),
                      (row(serving="them", winner="them"), tag("ace", player=3)),
                      (row(serving="them", winner="them"), tag("reception_error", player=3)),
                      (row(winner="them"), tag("block", player=7, server=8)),
                      (row(winner="them"), tag("serve_error", player=8, server=8)),
                      (row(winner="them"), tag("net_fault", server=8))):
            facts = tc.tag_facts(r, ev, 500.0)
            self.assertEqual((facts["player"], facts["server"]), (ev["player"], ev["server"]), ev["outcome"])
            if ev["reception"]:
                self.assertEqual((facts["receiver"], facts["grade"]), (3, "difficult"))

    def test_changes_list_replaced_values_only(self):
        side = lambda r, rec: {"rows": {"1:5": r}, "records": {"1:5": rec} if rec else {}, "anchors": {}}
        known = row(outcome="kill", actor="us")
        c = tc.published_changes(side(known, self.record(54)), side(known, self.record(121)))
        self.assertEqual((c["new"], c["changed"], c["lines"]),
                         (0, 1, ["Set 1, rally 5: deciding player #54 → #121"]))
        c = tc.published_changes(side(row(), None), side(known, self.record(121)))
        self.assertEqual((c["new"], c["changed"], c["lines"]), (1, 0, []))
        ace, other = row(outcome="ace", actor="us"), row(outcome="block", actor="us")
        c = tc.published_changes(side(ace, self.record(54, "ace", "serve")), side(other, None))
        self.assertEqual(c["lines"], ["Set 1, rally 5: ending our ace → our block; deciding player #54 → none; "
                                      "player actions 1 → 0"])

    def test_carry_over_keeps_the_pull_request_unless_main_changed_since(self):
        def side(actor, mark=None, anchor="R1"):
            return {"rows": {"1:5": row()}, "records": {"1:5": self.record(actor)} if actor else {},
                    "anchors": {"1": {"start_rotation": {"label": anchor}}},
                    "marks": {"rallies": {"1:5": mark} if mark else {}, "lineups": {}}}
        start = side(None)
        kept = tc.carry_over(start, side(121, self.AT), side(None))["rallies"]["1:5"]
        self.assertEqual((kept["id"], kept["record"]["actions"][0]["actor"]), (self.AT, 121))
        self.assertEqual(tc.carry_over(start, side(121, self.AT), side(54))["rallies"]["1:5"], {"id": self.AT})
        self.assertEqual(tc.carry_over(start, start, side(54)), {"rallies": {}, "lineups": {}})
        by_hand = tc.carry_over(start, side(None, anchor="R2"), start)["lineups"]["1"]
        self.assertEqual((by_hand["id"], by_hand["anchor"]["start_rotation"]["label"]), (None, "R2"))
        removed = dict(start, anchors={})
        self.assertEqual(tc.carry_over(start, removed, start)["lineups"]["1"], {"id": None, "anchor": None})
        self.assertEqual(tc.carry_over(start, removed, side(None, anchor="R3"))["lineups"]["1"], {"id": None})

    def test_details_corrected_in_the_published_data(self):
        ev = tag("kill", player=7, server=8, at=self.AT, details={"serve": {"type": "float", "zone": 5}, "end": {"type": "tip"}})
        r = row(outcome="kill", actor="us", outcome_confidence="medium")
        record = lambda ev: {"set": 1, "rally": 5, "actions": tc.rally_actions(r, ev)}
        show = lambda rec: tc.show_corrections(tc.replay([json.dumps(ev)]), {"rallies": {"1:5": self.AT}, "lineups": {}},
                                               [r], {"1:5": rec}, {"part1": 500.0})["rallies"]["1:5"]
        self.assertEqual(show(record(ev)), ev)
        by_hand = record(dict(ev, details={"serve": {"type": "float", "zone": 1}, "end": {"type": "tip"}}))
        self.assertTrue(show(by_hand)["corrected"])
        self.assertEqual(show(by_hand)["details"]["serve"], {"type": "float", "zone": 1})
        side = lambda rec: {"rows": {"1:5": r}, "records": {"1:5": rec}, "anchors": {}}
        self.assertEqual(tc.published_changes(side(by_hand), side(record(ev)))["lines"],
                         ["Set 1, rally 5: serve zone 1 → 5"])

    def test_invalid_record_is_an_error(self):
        for text in ("[]", '{"rallies": {}}', '{"rallies": {"1:5": 3}, "lineups": {}}', "{"):
            with self.assertRaisesRegex(tc.TagError, tc.MARKS):
                tc.parse_marks(text)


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
            # Leave room before the scoreboard update for synthetic times.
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
                                                     by="zq@example.org")
        files, report = self.compile(state)
        self.assertFalse([rel for rel, text in files.items() if "zq@example" in text], "who tagged leaked")
        self.assertEqual(report["tagged_rallies"], 2)
        doc = json.loads(files["player-evidence/player-actions.json"])
        for r in (r1, r2):  # what was recorded before may add contacts, the tag's own are always there
            acts = next(x["actions"] for x in doc["rallies"] if (x["set"], x["rally"]) == (1, int(r["rally"])))
            self.assertEqual(acts[-1]["actor"], numbers[0])
        out = list(csv.DictReader(io.StringIO(files["export/rallies.csv"])))
        self.assertEqual([(r["set"], r["rally"]) for r in out], [(r["set"], r["rally"]) for r in self.rows])
        self.assertEqual([r["winner"] for r in out], [r["winner"] for r in self.rows])
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO,
                             capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        self.assertEqual(json.loads(res.stdout)["reconciliation"]["state"], "verified")

    def test_new_lineup_updates_who_was_on_court_in_a_published_first_rally(self):
        at = "2026-12-20T10:00:00+00:00"
        first = next(r for r in self.rows if (r["set"], r["rally"]) == ("1", "1"))
        numbers = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]]
        end = float(first["t_score_change"]) - 1
        published = self.tmp / "published"
        shutil.copytree(REPO / "data" / SEASON / "matches" / MATCH, published)
        first.update(t_serve=str(end - 5), t_end=str(end), timing_confidence="medium")  # as that tag published it
        with (published / "rallies.csv").open("w", newline="", encoding="utf-8") as fh:
            out = csv.DictWriter(fh, fieldnames=tc.FIELDS_V11, lineterminator="\n")
            out.writeheader()
            out.writerows(self.rows)
        state = tc.replay([json.dumps(tag("kill", rally=1, t_serve=end - 5, t_end=end, at=at)), json.dumps(lineup(
            zones=numbers[:6], setter=numbers[0], libero=None, libero_for=None, first_server=first["serving"],
            video_id=first["video_id"], time=end - 8, at="2026-12-20T11:00:00+00:00"))])
        pub = published
        before = json.loads((pub / "player-actions.json").read_text())
        files, report = tc.compile_match(pub, pub, state, self.roster, {"rallies": {"1:1": at}, "lineups": {}})
        self.assertEqual((report["tagged_rallies"], report["already_published"], report["lineups"]), (0, 1, 1))
        rec = lambda doc: next((r for r in doc["rallies"] if (r["set"], r["rally"]) == (1, 1)), {"actions": []})
        after = json.loads(files["player-evidence/player-actions.json"])
        self.assertEqual(rec(after)["actions"], rec(before)["actions"])  # the rally stays as published
        ours = {a["actor"] for a in rec(before)["actions"] if a["side"] == "us"} - {None}
        on = rec(after).get("on_court")
        self.assertEqual(on["players"] if on else None, numbers[:6] if ours <= set(numbers[:6]) else None)
        self.assertEqual(json.loads(files[tc.MARKS])["lineups"], {"1": "2026-12-20T11:00:00+00:00"})

    def test_a_player_seen_in_a_zone_becomes_a_checkpoint(self):
        import rotation_pilot
        first = next(r for r in self.rows if (r["set"], r["rally"]) == ("1", "1"))
        six = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]][:6]
        base = json.dumps(lineup(zones=six, setter=six[0], libero=None, libero_for=None, first_server=first["serving"],
                                 video_id=first["video_id"], time=1.0, at="2026-12-25T10:00:00+00:00"))
        note = lambda rally, zone, player, at="2026-12-25T11:00:00+00:00": json.dumps(
            {"type": "rotation", "set": 1, "rally": rally, "zone": zone, "player": player, "video_id": None, "time": None, "at": at})
        rows = rotation_pilot.read_rallies((REPO / "data" / SEASON / "matches" / MATCH / "rallies.csv").read_bytes())[1]
        start = {"first_server": first["serving"], "start_rotation": "R1", "start_source": "observed", "checkpoints": {}}
        rally, label = next((k, v) for k, v in rotation_pilot.derive_set(rows, start)["rotation"].items() if v not in (None, "R1"))
        turned = int(label[1]) - 1
        anchors = lambda files: json.loads(files["player-evidence/anchors.json"])["sets"]["1"]["checkpoints"]

        files, report = self.compile(tc.replay([base, note(rally, 3, six[(turned + 2) % 6])]))
        self.assertEqual(([(c["rally"], c["label"], c["source"]) for c in anchors(files)], report["rotations_skipped"]),
                         ([(rally, label, "observed")], []))
        self.assertEqual(json.loads(files[tc.MARKS])["lineups"]["1"], "2026-12-25T11:00:00+00:00")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        # Published once: the same tags change nothing more. Taken back: it goes away again.
        published = self.tmp / "published"
        shutil.copytree(REPO / "data" / SEASON / "matches" / MATCH, published)
        for rel, text in files.items():
            (published / Path(rel).name).write_text(text, encoding="utf-8")
        marks = tc.load_marks(published / tc.MARKS)
        log = [base, note(rally, 3, six[(turned + 2) % 6])]
        again, report = tc.compile_match(published, published, tc.replay(log), self.roster, marks)
        self.assertEqual((report["lineups"], len(anchors(again))), (0, 1))
        back, report = tc.compile_match(published, published, tc.replay(log + [note(rally, None, None, "2026-12-25T12:00:00+00:00")]), self.roster, marks)
        self.assertEqual((report["lineups"], anchors(back)), (1, []))
        # One that contradicts the score, or names somebody who is not on court, is left out and reported.
        files, report = self.compile(tc.replay([base, note(rally, 3, six[(turned + 3) % 6]), note(rally + 1, 3, self.roster["liberos"][0])]))
        self.assertEqual((anchors(files), len(report["rotations_skipped"])), ([], 2))
        for bad in ({"zone": 7, "player": 5}, {"zone": 3, "player": None}, {"zone": None, "player": 5}, {"rally": 0}, {"time": -1}):
            with self.assertRaises(tc.TagError, msg=bad):
                tc.validate_event({"type": "rotation", "set": 1, "rally": 2, "zone": 3, "player": 5, **bad})

    def test_a_set_whose_start_was_not_recorded(self):
        """2017651 set 4 is logged from rally 10 (6-3), on the second video."""
        path = self.tmp / "published"  # without what people have published for it since
        shutil.copytree(REPO / "data" / SEASON / "matches" / "2017651", path)
        for name in ("anchors.json", tc.MARKS):
            (path / name).unlink(missing_ok=True)
        roster = tc.load_roster(REPO, SEASON, "2017651")
        six = [n for n in roster["numbers"] if n not in roster["liberos"]][:6]
        six_ev = lineup(set=4, zones=six, setter=six[0], libero=None, libero_for=None, first_server="us", video_id="part2", time=3.0,
                        at="2026-12-25T10:00:00+00:00")
        note = {"type": "rotation", "set": 4, "rally": 10, "zone": 1, "player": six[1], "video_id": "part2", "time": 3.0, "at": "2026-12-25T11:00:00+00:00"}
        sets = lambda files: json.loads(files["player-evidence/anchors.json"])["sets"]
        files, report = tc.compile_match(path, path, tc.replay([json.dumps(six_ev)]), roster)
        self.assertEqual((sets(files).get("4"), len(report["lineups_skipped"])), (None, 1))
        files, report = tc.compile_match(path, path, tc.replay([json.dumps(six_ev), json.dumps(note)]), roster)
        self.assertEqual(([(c["rally"], c["label"]) for c in sets(files)["4"]["checkpoints"]], report["rotations_skipped"]), ([(10, "R2")], []))
        self.assertNotIn("start_rotation", sets(files)["4"])
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(path / "observations.json", self.tmp / "export/observations.json")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        rows = json.loads((self.tmp / "rotation-stats.json").read_text())["sets"]["4"]["rows"]
        self.assertGreater(sum(r[2] != "unknown" for r in rows), 5)  # it goes on after rally 10, whose server is not known

    def test_a_starting_six_can_be_removed_or_entered_on_a_later_video(self):
        taken = {"type": "remove", "id": "lineup:1", "at": "2026-12-25T11:00:00+00:00"}
        first = dict(lineup(), at="2026-12-25T10:00:00+00:00")
        self.assertEqual(tc.replay([json.dumps(first), json.dumps(taken)])["lineups"], {})
        self.assertIn("1", tc.replay([json.dumps(first), json.dumps(dict(taken, id="lineup:2"))])["lineups"])
        start = row(rally="1", serving="them", t_score_change="50.0")
        self.assertEqual(tc.anchor_for(lineup(video_id="part2"), {1: start})["start_rotation"]["evidence"]["time"], 50.0)
        self.assertIsNone(tc.anchor_for(lineup(video_id="part2"), {1: dict(start, t_score_change="")}))
        self.assertIsNone(tc.on_court_for(lineup(video_id="part2"), start, tag("kill"), []))

    def test_the_first_serve_a_person_entered_corrects_the_log(self):
        """2017479 set 4: the log and an unsure video analysis say they served first."""
        path = REPO / "data" / SEASON / "matches" / "2017479"
        roster = tc.load_roster(REPO, SEASON, "2017479")
        with (path / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            logged = next(r for r in csv.DictReader(fh) if (r["set"], r["rally"]) == ("4", "1"))
        other = {"us": "them", "them": "us"}[logged["serving"]]
        six = [n for n in roster["numbers"] if n not in roster["liberos"]][:6]
        ev = lineup(set=4, zones=six, setter=six[0], libero=None, libero_for=None, first_server=other,
                    video_id=logged["video_id"], time=5640.0, at="2026-12-26T10:00:00+00:00")
        served = lambda files: {(r["set"], r["rally"]): r["serving"] for r in csv.DictReader(io.StringIO(files["export/rallies.csv"]))}
        before = {(r["set"], r["rally"]): r["serving"] for r in csv.DictReader(io.StringIO((path / "rallies.csv").read_text(encoding="utf-8")))}
        files, report = tc.compile_match(path, path, tc.replay([json.dumps(ev)]), roster)
        self.assertEqual({k: v for k, v in served(files).items() if v != before[k]}, {("4", "1"): other})
        self.assertEqual(len(report["first_serves_corrected"]), 1)
        self.assertEqual(json.loads(files["player-evidence/anchors.json"])["sets"]["4"]["first_server"]["team"], other)
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(path / "observations.json", self.tmp / "export/observations.json")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        for source in ("sheet", "ai"):  # only a person corrects the log
            with self.assertRaisesRegex(tc.TagError, "served first"):
                tc.compile_match(path, path, dict(tc.replay([]), lineups={"4": dict(ev, source=source)}), roster)
        # Published once, a reviewer's own correction afterwards stays.
        marks = {"rallies": {}, "lineups": {"4": ev["at"]}}
        self.assertEqual(served(tc.compile_match(path, path, tc.replay([json.dumps(ev)]), roster, marks)[0]), before)

    def test_a_corrected_first_serve_turns_the_recorded_serve_around(self):
        act = lambda n, side, skill, actor: {"contact": n, "side": side, "skill": skill, "actor": actor, "outcome": None}
        records = {(1, 1): {"actions": [act(1, "them", "serve", None), act(2, "us", "reception", 5), act(3, "us", "attack", 7)]}}
        rows = {(1, 1): row(rally="1", serving="them")}
        self.assertEqual(tc.correct_first_serves({"1": lineup(first_server="us")}, {}, rows, records), {(1, 1): "them"})
        self.assertEqual(records[(1, 1)]["actions"], [act(1, "us", "serve", None), act(2, "us", "attack", 7)])
        self.assertEqual((rows[(1, 1)]["serving"], rows[(1, 1)]["serving_source"]), ("us", "observed"))
        rows = {(1, 1): row(rally="1", serving="them", winner="them", outcome="ace", actor="them", outcome_confidence="medium")}
        tc.correct_first_serves({"1": lineup(first_server="us")}, {}, rows, {})
        self.assertEqual((rows[(1, 1)]["outcome"], rows[(1, 1)]["actor"]), ("unknown", "unknown"))  # their ace on our serve: to tag again
        # An ace that only the record knows, and a reception error of the team that served.
        rows = {(1, 1): row(rally="1", serving="them", winner="them", outcome="reception_error", actor="us", outcome_confidence="low")}
        records = {(1, 1): {"actions": [dict(act(1, "them", "serve", None), outcome="ace")]}}
        tc.served_by((1, 1), "us", "inferred", rows, records)
        self.assertEqual((rows[(1, 1)]["outcome"], records[(1, 1)]["actions"]), ("unknown", []))
        self.assertEqual(tc.turn_serve({"actions": [dict(act(1, "them", "serve", None), outcome="ace")]}, "us")["actions"], [dict(act(1, "us", "serve", None), outcome=None)])

    def test_corrected_winners(self):
        """2017564 set 1: a referee gave rally 33 to the wrong team and put it right by leaving rally 36 out."""
        path = REPO / "data" / SEASON / "matches" / "2017564"
        roster = tc.load_roster(REPO, SEASON, "2017564")
        read = lambda text: {(r["set"], r["rally"]): r for r in csv.DictReader(io.StringIO(text))}
        old = read((path / "rallies.csv").read_text(encoding="utf-8"))
        flip = lambda n, **kw: {"type": "winner", "set": 1, "rally": n, "at": "2026-12-26T10:00:00+00:00",
                                "winner": {"us": "them", "them": "us"}[old[("1", str(n))]["winner"]], **kw}
        compiled = lambda *events, **kw: tc.compile_match(path, path, tc.replay([json.dumps(e) for e in events]), roster, **kw)
        ended = tag("kill", rally=33, player=None, t_serve=None, t_end=None, at="2026-12-26T09:00:00+00:00")
        files, report = compiled(ended, flip(33), flip(36))
        new = read(files["export/rallies.csv"])
        self.assertEqual({k for k in old if old[k]["winner"] != new[k]["winner"]}, {("1", "33"), ("1", "36")})
        self.assertEqual({k[1] for k in old if old[k]["score_us_after"] != new[k]["score_us_after"]}, {"33", "34", "35"})
        self.assertEqual(new[("1", "33")]["outcome"], "unknown")  # its earlier tag was about the other team's point
        for n in (34, 37):
            self.assertEqual(new[("1", str(n))]["serving"], new[("1", str(n - 1))]["winner"])
        self.assertEqual(len(report["winners_corrected"]), 2)
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(path / "observations.json", self.tmp / "export/observations.json")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        self.assertEqual(json.loads(res.stdout)["reconciliation"]["state"], "verified")
        # Half a correction is refused; one that was taken back changes nothing.
        with self.assertRaisesRegex(tc.TagError, "set 1: .* 1 point too"):
            compiled(flip(33))
        undo = [flip(n, winner=None, at="2026-12-26T11:00:00+00:00") for n in (33, 36)]
        self.assertEqual(read(compiled(flip(33), flip(36), *undo)[0]["export/rallies.csv"]), old)
        # An open pull request holds the corrected rallies: later tags keep them, and taking them back still works.
        units = lambda f: tc.load_units(lambda name: next((t for rel, t in f.items() if rel.endswith(name)), None))
        start = tc.load_units(lambda name: (path / name).read_text(encoding="utf-8") if (path / name).is_file() else None)
        sent = tc.carry_over(start, units(files), start)
        again = dict(ended, at="2026-12-26T12:00:00+00:00")
        later = read(compiled(ended, flip(33), flip(36), again, sent=sent)[0]["export/rallies.csv"])
        score = lambda rows: {k: [r[f] for f in tc.SCORE_FIELDS] for k, r in rows.items()}
        self.assertEqual((score(later), later[("1", "33")]["outcome"]), (score(new), "kill"))
        self.assertEqual(score(read(compiled(flip(33), flip(36), *undo, sent=sent)[0]["export/rallies.csv"])), score(old))
        lines = tc.published_changes(start, units(files))["lines"]
        self.assertEqual(sum("point for" in x for x in lines), 2)

    def test_more_tags_for_a_match_with_published_tags_and_a_reviewed_decision(self):
        """2017564 has both: its reviewed set order is bound to the rally log, which a new tag changes."""
        path = REPO / "data" / SEASON / "matches" / "2017564"
        roster = tc.load_roster(REPO, SEASON, "2017564")
        event = lambda n, day: tag("net_fault", rally=n, t_serve=None, t_end=None, at=f"2026-12-{day}T10:00:00+00:00")
        marks = {"rallies": {"1:1": event(1, 24)["at"]}, "lineups": {}}
        files, report = tc.compile_match(path, path, tc.replay([json.dumps(event(1, 24)), json.dumps(event(20, 26))]), roster, marks)
        self.assertEqual((report["already_published"], report["tagged_rallies"]), (1, 1))
        log = files["export/rallies.csv"].encode("utf-8")
        self.assertEqual(json.loads(files["export/manifest.json"])["observed_chronology"]["rallies_sha256"], hashlib.sha256(log).hexdigest())

    def test_a_corrected_winner_corrects_what_was_recorded(self):
        def r(n, winner, us, them, serving, **kw):
            return row(rally=str(n), winner=winner, serving=serving, score_us_before=str(us), score_them_before=str(them),
                       score_us_after=str(us + (winner == "us")), score_them_after=str(them + (winner == "them")), **kw)
        rows = {(1, 1): r(1, "us", 0, 0, "us", outcome="kill", actor="us"), (1, 2): r(2, "them", 1, 0, "us", outcome="serve_error", actor="us"),
                (1, 3): r(3, "them", 1, 1, "them")}
        act = lambda n, side, skill, actor, outcome: {"contact": n, "side": side, "skill": skill, "actor": actor, "outcome": outcome}
        records = {(1, 1): {"actions": [act(1, "us", "serve", 4, "in_play"), act(2, "us", "attack", 7, "kill")]},
                   (1, 2): {"actions": [act(1, "us", "serve", 4, "error")]}}
        event = lambda n, winner: {f"1:{n}": {"set": 1, "rally": n, "winner": winner}}
        self.assertEqual(tc.correct_winners({**event(1, "them"), **event(3, "us")}, rows, records), {(1, 1): "us", (1, 3): "them"})
        self.assertEqual([(x["score_us_after"], x["score_them_after"], x["serving"], x["outcome"]) for x in rows.values()],
                         [("0", "1", "us", "unknown"), ("0", "2", "them", "unknown"), ("1", "2", "them", "unknown")])
        self.assertEqual(records[(1, 1)]["actions"], [act(1, "us", "serve", 4, "in_play")])
        self.assertEqual(records[(1, 2)]["actions"], [])
        rows = {(1, 48): r(48, "us", 24, 23, "us"), (1, 47): r(47, "them", 24, 22, "us"), (1, 46): r(46, "us", 23, 22, "us")}
        with self.assertRaisesRegex(tc.TagError, "rally 47 would end at 25-22"):
            tc.correct_winners({**event(47, "us"), **event(48, "them")}, rows, {})
        ai = {"rallies": {"1:5": dict(tag("kill"), source="ai", confidence="high")}, "lineups": {}}
        human = tc.replay([json.dumps({"type": "winner", "set": 1, "rally": 5, "winner": "them"})])
        self.assertEqual(tc.effective_state(human, ai)[0]["rallies"], {})
        with self.assertRaises(tc.TagError):
            tc.validate_event({"type": "winner", "set": 1, "rally": 5, "winner": "nobody"})

    def test_an_anchor_removed_on_the_pull_request_stays_removed(self):
        pub = REPO / "data" / SEASON / "matches" / MATCH
        sent = {"rallies": {}, "lineups": {"1": {"id": None, "anchor": None}}}
        files, _ = tc.compile_match(pub, pub, tc.replay([]), self.roster, None, sent)
        before = json.loads((pub / "anchors.json").read_text())["sets"]
        after = json.loads(files["player-evidence/anchors.json"])["sets"]
        self.assertIn("1", before)
        self.assertEqual(after, {s: a for s, a in before.items() if s != "1"})

    def test_a_clamped_tag_is_recognised_as_published(self):
        r = next(r for r in self.rows if r["timing_confidence"] in ("high", "medium") and r["t_end"])
        key = f"{r['set']}:{r['rally']}"
        ev = ai("net_fault", set=int(r["set"]), rally=int(r["rally"]), t_serve=None, t_end=float(r["t_end"]) + 3)
        pub = REPO / "data" / SEASON / "matches" / MATCH
        state = {**tc.replay([]), "rallies": {key: ev}}
        files, report = tc.compile_match(pub, pub, state, self.roster)
        self.assertEqual(report["tagged_rallies"], 1)
        again = tc.compile_match(pub, pub, state, self.roster, tc.parse_marks(files[tc.MARKS]))[1]
        self.assertEqual((again["tagged_rallies"], again["already_published"]), (0, 1))

    def test_retag_without_actions_keeps_what_the_video_analysis_saw(self):
        # The record is made here: the published rallies change with every tag that is merged.
        _, r = self.pick("us", "us")
        shirts = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]]
        key = (int(r["set"]), int(r["rally"]))
        end = float(r["t_score_change"]) - 1
        seen = tag("kill", set=key[0], rally=key[1], player=shirts[0], server=shirts[1], t_serve=end - 5, t_end=end)
        rec = {"set": key[0], "rally": key[1], "on_court": None, "review": "partial",
               # Only a tag marks its contacts as its own ("tagged"); the video analysis does not.
               "actions": [{k: v for k, v in a.items() if k != "tagged"}
                           for a in tc.rally_actions(dict(r, outcome="kill"), seen)]}
        rec["coverage"] = tc.coverage_for(rec["actions"], r["serving"])
        self.assertEqual([a["skill"] for a in rec["actions"]], ["serve", "attack"])
        published = self.tmp / "published"
        shutil.copytree(REPO / "data" / SEASON / "matches" / MATCH, published)
        doc = json.loads((published / "player-actions.json").read_text())
        doc["rallies"] = sorted([x for x in doc["rallies"] if (x["set"], x["rally"]) != key] + [rec],
                                key=lambda x: (x["set"], x["rally"]))
        (published / "player-actions.json").write_text(json.dumps(doc), encoding="utf-8")
        state = tc.replay([json.dumps(tag("net_fault", set=key[0], rally=key[1], t_serve=None, t_end=None))])
        files, report = tc.compile_match(published, published, state, self.roster)
        out = json.loads(files["player-evidence/player-actions.json"])
        kept = next(x for x in out["rallies"] if (x["set"], x["rally"]) == key)
        self.assertEqual([(a["side"], a["skill"], a["actor"]) for a in kept["actions"]],
                         [(a["side"], a["skill"], a["actor"]) for a in rec["actions"]])
        # A net fault ended it, so no contact may still claim to have.
        self.assertFalse({(a["skill"], a["outcome"]) for a in kept["actions"]} & tc.rally_details.TERMINAL)
        self.assertEqual(len(report["completed_records"]), 1)
        # The same record written by an earlier tag gives way to the new one.
        self.assertEqual(tc.recorded_contacts(rec, True), [])

    def test_published_rallies_get_the_server_that_their_tag_names(self):
        shirts = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]]
        # The serve is taken out here: the published rallies change with every tag that is merged.
        path = self.tmp / "published"
        shutil.copytree(REPO / "data" / SEASON / "matches" / MATCH, path)
        doc = json.loads((path / "player-actions.json").read_text())
        serving = {(int(r["set"]), int(r["rally"])): r for r in self.rows if r["serving"] == "us"}
        known = (tc.EARNED | tc.ERRORS) - {"ace", "serve_error"}
        record = next(r for r in doc["rallies"] if serving.get((r["set"], r["rally"]), {}).get("outcome") in known
                      and [a["skill"] for a in r["actions"]].count("serve") == 1 < len(r["actions"]) and r["actions"][0]["skill"] == "serve")
        key = (record["set"], record["rally"])
        record["actions"] = [dict(a, contact=n) if "contact" in a else a for n, a in enumerate(record["actions"][1:], 1)]
        record["coverage"]["serve"] = "not_reviewed"
        (path / "player-actions.json").write_text(json.dumps(doc), encoding="utf-8")
        before = {(r["set"], r["rally"]): r for r in doc["rallies"]}
        ev = tag(serving[key]["outcome"], set=key[0], rally=key[1],
                 server=shirts[1], t_serve=None, at="2026-12-20T10:00:00+00:00")
        state = tc.replay([json.dumps(ev)])
        marks = {"rallies": {f"{key[0]}:{key[1]}": "2026-12-20T10:00:00+00:00"}, "lineups": {}}
        files, report = tc.compile_match(path, path, state, self.roster, marks=marks)
        after = {(r["set"], r["rally"]): r for r in json.loads(files["player-evidence/player-actions.json"])["rallies"]}
        self.assertEqual(report["servers_added"], [f"set {key[0]} rally {key[1]}: #{shirts[1]}"])
        serve, *rest = after[key]["actions"]
        self.assertEqual((serve["skill"], serve["actor"], after[key]["coverage"]["serve"]), ("serve", shirts[1], "complete"))
        plain = lambda acts: [{k: v for k, v in a.items() if k not in ("contact", "tagged")} for a in acts]
        self.assertEqual(plain(rest), plain(before[key]["actions"]))
        self.assertEqual({k: v for k, v in after.items() if k != key}, {k: v for k, v in before.items() if k != key})
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(path / "observations.json", self.tmp / "export/observations.json")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)

    def test_a_published_fault_gets_its_server_and_a_removed_serve_stays_out(self):
        path = REPO / "data" / SEASON / "matches" / MATCH
        shirt = next(n for n in self.roster["numbers"] if n not in self.roster["liberos"])
        records = {(r["set"], r["rally"]): r for r in json.loads((path / "player-actions.json").read_text())["rallies"]}
        ours = [r for r in self.rows if r["serving"] == "us" and r["t_score_change"]]
        at = "2026-12-20T10:00:00+00:00"

        def added(r, outcome, path=path, **extra):
            ev = tag(outcome, **{"set": int(r["set"]), "rally": int(r["rally"]), "server": shirt, "t_serve": None, "at": at, **extra})
            files, report = tc.compile_match(path, path, tc.replay([json.dumps(ev)]), self.roster,
                                             marks={"rallies": {f"{r['set']}:{r['rally']}": ev["at"]}, "lineups": {}})
            return files, report["servers_added"]

        # A net fault left no record at all without its server.
        r = next(r for r in ours if (int(r["set"]), int(r["rally"])) not in records)
        end = float(r["t_score_change"]) - 1
        old = tag("net_fault", set=int(r["set"]), rally=int(r["rally"]), t_serve=None, t_end=end, at=at)
        published = self.tmp / "published"
        shutil.copytree(path, published)
        for rel, text in tc.compile_match(path, path, tc.replay([json.dumps(old)]), self.roster)[0].items():
            if (published / Path(rel).name).is_file():
                (published / Path(rel).name).write_text(text, encoding="utf-8")
        files, servers = added(r, "net_fault", path=published, t_end=end)
        self.assertEqual(len(servers), 1)
        doc = json.loads(files["player-evidence/player-actions.json"])
        new = next(x for x in doc["rallies"] if (x["set"], x["rally"]) == (int(r["set"]), int(r["rally"])))
        self.assertEqual([(a["skill"], a["actor"]) for a in new["actions"]], [("serve", shirt)])
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        shutil.copy2(path / "observations.json", self.tmp / "export/observations.json")
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO, capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)
        ev = tag("net_fault", server=shirt, t_serve=None, at=at)
        empty = {"set": 1, "rally": 5, "review": "not_reviewed", "actions": [], "on_court": None,
                 "coverage": dict.fromkeys(tc.SKILLS, "not_reviewed")}
        self.assertEqual(tc.add_serve(empty, row(outcome="net_fault"), ev)["review"], "partial")
        for outcome, missing in (("net_fault", True), ("unknown", False), ("ace", False), ("serve_error", False)):
            self.assertEqual(tc.serve_missing(ev, row(outcome=outcome), None), missing, outcome)
        # These tags had their serve published, so somebody took it out later.
        r = next(r for r in ours if (x := records.get((int(r["set"]), int(r["rally"])))) and x["actions"]
                 and not any(a["skill"] == "serve" for a in x["actions"]))
        for extra in ({"t_serve": 1.0}, {"details": {"serve": {"zone": 5}}}, {"at": "2027-02-01T10:00:00+00:00"}):
            self.assertEqual(added(r, "kill", **extra)[1], [], extra)

    def test_details_and_positions_pass_the_validators(self):
        numbers = [n for n in self.roster["numbers"] if n not in self.roster["liberos"]]
        libero = self.roster["liberos"][0]
        state = tc.replay([json.dumps(x) for x in (
            {"type": "positions", "set": 1, "positions": {str(numbers[0]): "opposite", "999": "middle"}},
            {"type": "positions", "set": 2, "positions": {str(numbers[0]): "outside"}},
            {"type": "positions", "set": 1, "positions": {str(numbers[1]): "outside"}},
            {"type": "positions", "set": 1, "positions": {str(numbers[0]): "setter"}})])
        _, r = self.pick("them", "us")
        tsc = float(r["t_score_change"])
        state["rallies"][f"1:{r['rally']}"] = tag(
            "kill", rally=int(r["rally"]), player=numbers[1], reception={"player": libero, "grade": "positive"},
            t_serve=round(tsc - 9, 2), t_end=round(tsc - 1, 2), details={
                "serve": {"type": "float", "zone": 5}, "all_attacks": True,
                "attacks": [{"side": "us", "player": numbers[2], "setter": numbers[0], "touches": 3, "type": "spike"},
                            {"side": "them", "type": "tip", "block_touch": {"player": libero},
                             "dig": {"player": 999, "grade": "difficult"}}],
                "end": {"type": "tip", "from": "left", "touches": 3, "setter": numbers[0]}})
        files, report = self.compile(state)
        doc = json.loads(files["player-evidence/player-actions.json"])
        sets = doc["positions_by_set"]
        self.assertEqual((sets["1"][str(numbers[0])], sets["1"][str(numbers[1])], sets["2"][str(numbers[0])]),
                         ("setter", "outside", "outside"))
        self.assertNotIn("999", sets["1"])  # not on the match form
        # The list published earlier, for the whole match, now stands under the sets where the shirt played.
        self.assertNotIn("positions", doc)
        with self.assertRaises(tc.TagError):
            tc.replay([json.dumps({"type": "positions", "set": 6, "positions": {}})])
        record = next(x for x in doc["rallies"] if (x["set"], x["rally"]) == (1, int(r["rally"])))
        self.assertEqual(record["coverage"]["attack"], "complete")
        last = record["actions"][-1]
        self.assertEqual((last["actor"], last["attack_type"], last["attack_from"], last["attack_phase"]),
                         (numbers[1], "tip", "left", "transition"))
        # Wrong optional details are left out and named; the tag itself is published.
        self.assertEqual(len(report["details_skipped"]), 2)
        self.assertNotIn("999", json.dumps(record))
        res = subprocess.run([sys.executable, str(HELPER), "validate", str(self.tmp)], cwd=REPO,
                             capture_output=True, text=True)
        self.assertIn(res.returncode, (0, 3), res.stderr)

    def test_review_counters_follow_tags(self):
        for match in sorted(p.name for p in (REPO / "data" / SEASON / "matches").iterdir()):
            pub = REPO / "data" / SEASON / "matches" / match
            if not (pub / "rallies.csv").is_file():
                continue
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
        files, _ = tc.compile_match(pub, REPO / "data" / SEASON / "matches" / match, state,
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
        match = next((d.name for d in sorted((REPO / "data" / SEASON / "matches").iterdir())
                      if (d / "rallies.csv").is_file() and
                      json.loads((d / "manifest.json").read_text()).get("observed_chronology")), None)
        if match is None:
            self.skipTest("no match with an observed chronology decision")
        pub = REPO / "data" / SEASON / "matches" / match
        with (pub / "rallies.csv").open(newline="", encoding="utf-8") as fh:
            r = next(csv.DictReader(fh))
        state = tc.replay([])
        state["rallies"][f"{r['set']}:{r['rally']}"] = tag("net_fault", set=int(r["set"]), rally=int(r["rally"]),
                                                           t_serve=None, t_end=None)
        files, _ = tc.compile_match(pub, REPO / "data" / SEASON / "matches" / match, state,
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
