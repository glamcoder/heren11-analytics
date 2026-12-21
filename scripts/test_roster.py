"""DWF roster as the identity authority for recording-based player analytics."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import roster
from player_analytics import calculate, Invalid
from test_player_analytics import ROOT, enc

SCRIPTS = Path(__file__).parent


def make_roster(numbers, match_id="999999999", libero=(), captain=None):
    players = [{"number": n, "libero": n in libero, "captain": n == captain,
                "marked_played": True, "approval": "approved"} for n in sorted(numbers)]
    return {"schema_version": 1, "source": "nevobo-dwf", "match_id": match_id,
            "dwf_reference": "H2A-XX", "kickoff": "2099-09-01T18:00:00+00:00",
            "home": roster.TEAM, "away": "Opponent HS 1",
            "hs11": {"team": roster.TEAM, "roster_size": len(players),
                     "numbers": sorted(numbers), "players": players},
            "opponent": {"team": "Opponent HS 1", "roster_size": 8, "libero_count": 1}}


class RosterLoaderTests(unittest.TestCase):
    def test_explicit_roster_directory_is_independent_of_repository_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "layout.json").write_text('{"version":2}')
            custom = data / "rosters"
            expected = custom / "2099-00/999999999.json"
            self.assertEqual(roster.roster_path(custom, "2099-00", "999999999"), expected)
            expected.parent.mkdir(parents=True)
            expected.write_text(json.dumps(make_roster([7])))
            modern = data / "2099-00/matches/999999999/roster.json"
            modern.parent.mkdir(parents=True)
            modern.write_text(json.dumps(make_roster([8])))
            self.assertEqual(roster.load(custom, "2099-00", "999999999")["hs11"]["numbers"], [7])
            self.assertEqual(roster.data_roster_path(data, "2099-00", "999999999"), modern)

    def test_valid_roundtrip_and_summary(self):
        doc = make_roster([7, 112, 200], libero=(200,), captain=112)
        with tempfile.TemporaryDirectory() as tmp:
            path = roster.roster_path(tmp, "2099-00", "999999999")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(doc))
            loaded = roster.load(tmp, "2099-00", "999999999")
        s = roster.summary(loaded)
        self.assertEqual((s["numbers"], s["liberos"], s["captain"]), ([7, 112, 200], [200], 112))
        self.assertIsNone(roster.load("/nonexistent", "2099-00", "1"))

    def test_rejects_wrong_identity_duplicates_and_extra_fields(self):
        doc = make_roster([7, 8])
        with self.assertRaisesRegex(roster.RosterError, "match identity"):
            roster.validate(doc, "123")
        dup = copy.deepcopy(doc)
        dup["hs11"]["players"][1]["number"] = 7
        with self.assertRaises(roster.RosterError):
            roster.validate(dup)
        leak = copy.deepcopy(doc)
        leak["hs11"]["players"][0]["name"] = "x"
        with self.assertRaisesRegex(roster.RosterError, "player fields"):
            roster.validate(leak)


class RosterAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / "actions.json").read_bytes())
        self.src = [(ROOT / n).read_bytes() for n in ("rallies.csv", "manifest.json", "match.json")]

    def calc(self, r):
        return calculate(enc(self.doc), *self.src, roster=r)

    def test_without_roster_output_is_unchanged(self):
        base = calculate(enc(self.doc), *self.src)
        self.assertNotIn("roster", base)
        self.assertTrue(all("roster" not in p for p in base["players"]))

    def test_every_rostered_shirt_gets_a_record(self):
        out = self.calc(make_roster([*self.doc["participants"], 99], captain=99))
        self.assertEqual(out["roster"]["not_observed"], [99])
        extra = next(p for p in out["players"] if p["number"] == 99)
        self.assertEqual(extra["roster"], {"observed_participant": False, "libero": False,
                                           "captain": True, "marked_played": True})
        self.assertIsNone(extra["skills"]["serve"]["observed_attempts"])
        seen = next(p for p in out["players"] if p["number"] == 91)
        self.assertTrue(seen["roster"]["observed_participant"])
        self.assertEqual(seen["skills"]["serve"]["observed_attempts"], 4)

    def test_shirt_not_on_roster_is_rejected(self):
        with self.assertRaisesRegex(Invalid, r"not on official DWF roster: #97"):
            self.calc(make_roster([91, 92, 93, 94, 95, 96]))

    def test_roster_for_other_match_is_rejected(self):
        with self.assertRaisesRegex(Invalid, "roster identity"):
            self.calc(make_roster(self.doc["participants"], match_id="1"))

    def test_libero_cannot_serve_or_block(self):
        with self.assertRaisesRegex(Invalid, "libero #91 cannot serve"):
            self.calc(make_roster(self.doc["participants"], libero=(91,)))
        with self.assertRaisesRegex(Invalid, "libero #95 cannot block"):
            self.calc(make_roster(self.doc["participants"], libero=(95,)))
        self.calc(make_roster(self.doc["participants"], libero=(96,)))  # digs are fine

    def test_cli_roster_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            rp = Path(tmp) / "r.json"
            rp.write_text(json.dumps(make_roster([91, 92, 93, 94, 95, 96])))
            args = [sys.executable, str(SCRIPTS / "player_analytics.py"),
                    "--actions", str(ROOT / "actions.json"), "--rallies", str(ROOT / "rallies.csv"),
                    "--manifest", str(ROOT / "manifest.json"), "--match", str(ROOT / "match.json"),
                    "--roster", str(rp)]
            res = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(res.returncode, 2)
        self.assertIn("not on official DWF roster: #97", res.stderr)


if __name__ == "__main__":
    unittest.main()


class RosterWiringTests(unittest.TestCase):
    def test_ci_regeneration_passes_roster_and_withholds_conflicts(self):
        import contextlib
        import io
        from unittest import mock
        import analyze_recordings
        import player_analytics
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            root, out, rosters = tmp / "recordings/matches", tmp / "out", tmp / "rosters"
            (tmp / "recordings/player-evidence/2099-00/999999999").mkdir(parents=True)
            path = roster.roster_path(rosters, "2099-00", "999999999")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(make_roster([91])))
            seen = {}

            def fake(*args, roster=None, **kw):
                seen["roster"] = roster
                raise player_analytics.Invalid("participant not on official DWF roster: #97")
            err = io.StringIO()
            with mock.patch.object(player_analytics, "calculate_evidence", fake), contextlib.redirect_stderr(err):
                ok = analyze_recordings.write_player_products(
                    root, out, [{"match_id": "999999999", "season": "2099-00"}], rosters=rosters)
        self.assertTrue(ok)
        self.assertEqual(seen["roster"]["hs11"]["numbers"], [91])
        self.assertIn("PLAYER_ANALYTICS_UNAVAILABLE 999999999: participant not on official DWF roster: #97", err.getvalue())

    def test_ci_regeneration_withholds_product_when_roster_invalid(self):
        import contextlib
        import io
        from unittest import mock
        import analyze_recordings
        import player_analytics
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            root, out, rosters = tmp / "recordings/matches", tmp / "out", tmp / "rosters"
            (tmp / "recordings/player-evidence/2099-00/999999999").mkdir(parents=True)
            dest = out / "player-analysis/999999999.json"
            dest.parent.mkdir(parents=True)
            dest.write_text("{}")
            path = roster.roster_path(rosters, "2099-00", "999999999")
            path.parent.mkdir(parents=True)
            bad = make_roster([91, 92])
            bad["hs11"]["players"][1]["number"] = 91  # duplicate shirt
            path.write_text(json.dumps(bad))
            called = mock.Mock()
            err = io.StringIO()
            with mock.patch.object(player_analytics, "calculate_evidence", called), contextlib.redirect_stderr(err):
                analyze_recordings.write_player_products(
                    root, out, [{"match_id": "999999999", "season": "2099-00"}], rosters=rosters)
            self.assertFalse(dest.exists())
        called.assert_not_called()
        self.assertIn("PLAYER_ANALYTICS_UNAVAILABLE 999999999: roster 999999999", err.getvalue())

    def test_roster_only_shirts_are_not_shown_as_observed(self):
        import render_match
        metrics = {"player_analysis": {"players": {"coverage": {}, "players": [
            {"number": 91, "skills": {"serve": {"observed_attempts": 2}}, "roster": {"observed_participant": True}},
            {"number": 99, "skills": {}, "roster": {"observed_participant": False}}]}}}
        html = render_match._render_players_section({"players": {"notes": {}}}, metrics, {}, lambda b: "")
        self.assertIn('id="player-91"', html)
        self.assertNotIn("#99", html)

    def test_studio_payload_keeps_roster_only_shirts_out_of_match_entries(self):
        import datetime as dt
        import build_site
        with tempfile.TemporaryDirectory() as tmp:
            path = roster.roster_path(Path(tmp) / "rosters", "2099-00", "999999999")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(make_roster([91, 99])))
            review = {"match_id": "999999999", "season": "2099-00", "date": dt.date(2099, 9, 1),
                      "opponent": "Opponent HS 1", "home": True, "score": [3, 0], "set_scores": [],
                      "logged": 0, "expected": 0, "restricted": False,
                      "metrics": {"player_analysis": {"players": {"performance_allowed": True, "players": [
                          {"number": 91, "skills": {}, "roster": {"observed_participant": True}},
                          {"number": 99, "skills": {}, "roster": {"observed_participant": False}}]}}}}
            payload = build_site.build_studio_payload([], [review], data_root=tmp)
        by = {p["number"]: p for p in payload["players"]}
        self.assertEqual(len(by[91]["matches"]), 1)
        self.assertEqual(by[99]["matches"], [])
        self.assertEqual(len(by[99]["rostered"]), 1)

    def test_match_page_roster_section(self):
        import render_match
        r = make_roster([91, 99, 200], libero=(200,), captain=99)
        metrics = {"player_analysis": {"players": {"players": [
            {"number": 91, "roster": {"observed_participant": True}},
            {"number": 99, "roster": {"observed_participant": False}},
            {"number": 200, "roster": {"observed_participant": True}}]}}}
        html = render_match._render_roster_section(r, metrics, {})
        self.assertIn('id="roster"', html)
        self.assertIn('href="#player-91"', html)
        self.assertIn("<strong>#99</strong>", html)
        self.assertIn("no video contacts", html)
        self.assertIn("opponent listed 8", html)
        self.assertEqual(render_match._render_roster_section(None, metrics, {}), "")
        legacy = {"player_analysis": {"players": {"players": [{"number": 54}]}}}
        self.assertIn("#54, which is not on the official match form",
                      render_match._render_roster_section(r, legacy, {}))
