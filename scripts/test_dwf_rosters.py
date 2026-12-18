import contextlib
import io
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

import dwf_rosters as d

NORMALIZED = {
    "hs11_results": [{
        "home": "Croonenburg HS 2", "away": "Spaarnestad HS 11",
        "date": "2026-12-11T21:15:00+01:00", "url": "https://api.nevobo.nl/permalink/wedstrijd/2017564",
    }],
    "hs11_fixtures": [{
        "home": "Spaarnestad HS 11", "away": "MOVE HS 3",
        "date": "2026-12-18T19:15:00+01:00", "url": "https://api.nevobo.nl/permalink/wedstrijd/2017474",
    }],
}


def person(first, last):
    return {"first": first, "last": last, "name": f"{first} {last}"}


MATCH = {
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

NAME_PARTS = ["Opponentfirst", "Opponentlast", "Liberofirst", "Liberolast",
              "Captainfirst", "Captainlast", "Benchfirst", "Benchlast"]


class MappingTests(unittest.TestCase):
    def test_resolves_results_and_fixtures_by_teams_and_kickoff(self):
        index = d.nevobo_index(NORMALIZED)
        self.assertEqual(d.resolve_match_id(MATCH, index), "2017564")
        planned = {"teams": [{"name": "Spaarnestad HS 11"}, {"name": "MOVE HS 3"}],
                   "timestamp": "2026-12-18T18:15:00.000Z"}
        self.assertEqual(d.resolve_match_id(planned, index), "2017474")

    def test_unmatched_kickoff_or_swapped_teams_resolve_to_none(self):
        index = d.nevobo_index(NORMALIZED)
        self.assertIsNone(d.resolve_match_id({**MATCH, "timestamp": "2026-12-11T19:15:00Z"}, index))
        self.assertIsNone(d.resolve_match_id({**MATCH, "teams": MATCH["teams"][::-1]}, index))

    def test_season(self):
        self.assertEqual(d.season_for(d.parse_instant("2026-09-05T13:00:00Z")), "2026-27")
        self.assertEqual(d.season_for(d.parse_instant("2027-04-13T18:00:00Z")), "2026-27")


class PublicRosterTests(unittest.TestCase):
    def test_public_record_never_contains_names(self):
        text = json.dumps(d.public_roster(MATCH, "2017564"))
        for part in NAME_PARTS:
            self.assertNotIn(part, text)
        self.assertNotIn("person", text)

    def test_public_record_shape(self):
        rec = d.public_roster(MATCH, "2017564")
        self.assertEqual(rec["hs11"]["numbers"], [36, 200, 262])
        self.assertEqual(rec["hs11"]["roster_size"], 3)
        self.assertEqual(set(rec["hs11"]["players"][0]), {"number", "libero", "captain", "marked_played", "approval"})
        self.assertEqual(rec["hs11"]["players"][0], {"number": 36, "libero": False, "captain": False,
                                                     "marked_played": False, "approval": "delayed"})
        # Opponents: team-level counts only, no shirt numbers or roles per player.
        self.assertEqual(rec["opponent"], {"team": "Croonenburg HS 2", "roster_size": 2, "libero_count": 1})
        self.assertEqual((rec["home"], rec["away"], rec["kickoff"]),
                         ("Croonenburg HS 2", "Spaarnestad HS 11", "2026-12-11T20:15:00+00:00"))

    def test_rejects_match_without_exactly_one_hs11_team(self):
        bad = {**MATCH, "teams": [MATCH["teams"][0], {**MATCH["teams"][0], "name": "Other HS 1"}]}
        with self.assertRaises(d.DwfError):
            d.public_roster(bad, "1")

    def test_private_roster_keeps_names(self):
        text = json.dumps(d.private_roster(MATCH, "2017564"))
        self.assertIn("Captainfirst", text)


class MainTests(unittest.TestCase):
    def test_without_credentials_is_a_noop(self):
        env = {k: v for k, v in os.environ.items() if k not in ("DWF_USERNAME", "DWF_PASSWORD")}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(d, "Client") as client, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(d.main([]), 0)
            client.assert_not_called()

    def test_end_to_end_with_fake_client_writes_only_public_files(self):
        class FakeClient:
            def login(self, u, p):
                pass

            def query(self, query, variables):
                if "lookupResultsByTeam" in query:
                    return {"lookupResultsByTeam": [
                        {**MATCH, "teams": [{"name": t["name"]} for t in MATCH["teams"]]},
                        {"id": "x", "status": "PLANNED", "reference": "H2C-EF", "timestamp": "2026-12-18T18:15:00Z",
                         "teams": [{"name": "Spaarnestad HS 11"}, {"name": "MOVE HS 3"}]},
                    ]}
                return {"findMatch": MATCH}

        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            (repo / "data").mkdir()
            (repo / "data/normalized.json").write_text(json.dumps(NORMALIZED))
            env = {**os.environ, "DWF_USERNAME": "u", "DWF_PASSWORD": "p"}
            out = io.StringIO()
            with mock.patch.dict(os.environ, env), mock.patch.object(d, "Client", FakeClient), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(d.main(["--repo", str(repo)]), 0)
            files = sorted(p.relative_to(repo).as_posix() for p in (repo / "data/rosters").rglob("*.json"))
            self.assertEqual(files, ["data/rosters/2026-27/2017564.json"])
            text = (repo / files[0]).read_text() + out.getvalue()
            for part in NAME_PARTS:
                self.assertNotIn(part, text)
            self.assertIn("1 written, 0 unchanged, 1 skipped", out.getvalue())

    def test_private_out_must_be_gitignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / ".gitignore").write_text(".private/\n")
            with self.assertRaises(d.DwfError):
                d.assert_gitignored(repo / "data/rosters-private", repo)
            d.assert_gitignored(repo / ".private/rosters", repo)


if __name__ == "__main__":
    unittest.main()
