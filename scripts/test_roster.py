"""DWF roster parsing, privacy, and identity authority for player analytics."""
import contextlib
import copy
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import analyze_recordings
import dwf_rosters as dwf
import player_analytics
import roster
from player_analytics import calculate, Invalid
from test_player_analytics import ROOT, enc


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
    def test_public_roster_strips_names_and_private_out_gitignored(self):
        person = lambda first, last: {"first": first, "last": last, "name": f"{first} {last}"}
        match = {
            "id": "fe66", "status": "FINISHED", "reference": "H2C-GE", "timestamp": "2026-12-11T20:15:00.000Z",
            "teams": [
                {"id": "ckl6w1x-hs-2", "clubCode": "ckl6w1x", "name": "Croonenburg HS 2", "players": [
                    {"number": 4, "isLibero": False, "isCaptain": True, "status": "APPROVED", "hasPlayed": True,
                     "person": person("Opponentfirst", "Opponentlast")},
                    {"number": 7, "isLibero": True, "isCaptain": False, "status": "APPROVED", "hasPlayed": True,
                     "person": person("Liberofirst", "Liberolast")},
                ]},
                {"id": "clk5c5a-hs-11", "clubCode": "clk5c5a", "name": "Spaarnestad HS 11", "players": [
                    {"number": 262, "isLibero": False, "isCaptain": True, "status": "APPROVED", "hasPlayed": True,
                     "person": person("Captainfirst", "Captainlast")},
                    {"number": "36", "isLibero": False, "isCaptain": False, "status": "DELAYED", "hasPlayed": False,
                     "person": person("Benchfirst", "Benchlast")},
                    {"number": 200, "isLibero": True, "isCaptain": False, "status": "APPROVED", "hasPlayed": True,
                     "person": None},
                ]},
            ],
        }
        rec = dwf.public_roster(match, "2017564")
        text = json.dumps(rec)
        for part in ("Opponentfirst", "Opponentlast", "Liberofirst", "Liberolast",
                     "Captainfirst", "Captainlast", "Benchfirst", "Benchlast", "person"):
            self.assertNotIn(part, text)
        self.assertEqual((rec["hs11"]["numbers"], rec["hs11"]["roster_size"]), ([36, 200, 262], 3))
        self.assertEqual(set(rec["hs11"]["players"][0]), {"number", "libero", "captain", "marked_played", "approval"})
        self.assertEqual(rec["opponent"], {"team": "Croonenburg HS 2", "roster_size": 2, "libero_count": 1})
        with self.assertRaises(dwf.DwfError):
            dwf.public_roster({**match, "teams": [match["teams"][0], {**match["teams"][0], "name": "Other HS 1"}]}, "1")

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / ".gitignore").write_text(".private/\n")
            with self.assertRaises(dwf.DwfError):
                dwf.assert_gitignored(repo / "data/rosters-private", repo)
            dwf.assert_gitignored(repo / ".private/rosters", repo)


class RosterAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / "actions.json").read_bytes())
        self.src = [(ROOT / n).read_bytes() for n in ("rallies.csv", "manifest.json", "match.json")]

    def calc(self, r):
        return calculate(enc(self.doc), *self.src, roster=r)

    def test_schema_privacy_roster_authority_and_libero_rules(self):
        doc = make_roster([7, 112, 200], libero=(200,), captain=112)
        with tempfile.TemporaryDirectory() as tmp:
            path = roster.roster_path(tmp, "2099-00", "999999999")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(doc))
            loaded = roster.load(tmp, "2099-00", "999999999")
        s = roster.summary(loaded)
        self.assertEqual((s["numbers"], s["liberos"], s["captain"]), ([7, 112, 200], [200], 112))
        self.assertIsNone(roster.load("/nonexistent", "2099-00", "1"))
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

        base = calculate(enc(self.doc), *self.src)
        self.assertNotIn("roster", base)
        self.assertTrue(all("roster" not in p for p in base["players"]))
        out = self.calc(make_roster([*self.doc["participants"], 99], captain=99))
        self.assertEqual(out["roster"]["not_observed"], [99])
        extra = next(p for p in out["players"] if p["number"] == 99)
        self.assertEqual(extra["roster"], {"observed_participant": False, "libero": False,
                                           "captain": True, "marked_played": True})
        self.assertIsNone(extra["skills"]["serve"]["observed_attempts"])

        with self.assertRaisesRegex(Invalid, r"not on official DWF roster: #97"):
            self.calc(make_roster([91, 92, 93, 94, 95, 96]))
        with self.assertRaisesRegex(Invalid, "roster identity"):
            self.calc(make_roster(self.doc["participants"], match_id="1"))
        with self.assertRaisesRegex(Invalid, "libero #91 cannot serve"):
            self.calc(make_roster(self.doc["participants"], libero=(91,)))
        with self.assertRaisesRegex(Invalid, "libero #95 cannot block"):
            self.calc(make_roster(self.doc["participants"], libero=(95,)))
        self.calc(make_roster(self.doc["participants"], libero=(96,)))


class RosterWiringTests(unittest.TestCase):
    def test_ci_regeneration_withholds_on_conflict_or_invalid_roster(self):
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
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
                self.assertTrue(analyze_recordings.write_player_products(
                    root, out, [{"match_id": "999999999", "season": "2099-00"}], rosters=rosters))
            self.assertEqual(seen["roster"]["hs11"]["numbers"], [91])
            self.assertIn("PLAYER_ANALYTICS_UNAVAILABLE 999999999: participant not on official DWF roster: #97", err.getvalue())

            dest = out / "player-analysis/999999999.json"
            dest.parent.mkdir(parents=True)
            dest.write_text("{}")
            bad = make_roster([91, 92])
            bad["hs11"]["players"][1]["number"] = 91
            path.write_text(json.dumps(bad))
            called = mock.Mock()
            err = io.StringIO()
            with mock.patch.object(player_analytics, "calculate_evidence", called), contextlib.redirect_stderr(err):
                analyze_recordings.write_player_products(
                    root, out, [{"match_id": "999999999", "season": "2099-00"}], rosters=rosters)
            self.assertFalse(dest.exists())
            called.assert_not_called()
            self.assertIn("PLAYER_ANALYTICS_UNAVAILABLE 999999999: roster 999999999", err.getvalue())


if __name__ == "__main__":
    unittest.main()
