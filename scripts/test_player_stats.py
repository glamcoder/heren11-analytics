"""Counts per set for the website: invented rallies for the rules, stored matches for the totals."""
import json
import unittest
from pathlib import Path

import player_stats as ps
import site_model as sm

REPO = Path(__file__).resolve().parent.parent
SIX = {"zones": [1, 2, 3, 4, 5, 6], "libero": None, "libero_for": None, "roles": None, "server": None}


def rally(n, serving, winner, outcome="kill"):
    return {"set": "1", "rally": str(n), "serving": serving, "winner": winner, "outcome": outcome}


def contact(shirt, skill, outcome):
    return {"actor": shirt, "skill": skill, "outcome": outcome}


class PlayerStatsTest(unittest.TestCase):
    def test_court_libero_serve_turns_and_unlisted_shirts(self):
        serve = {**SIX, "server": 1}
        states = {f"1:{n}": serve for n in (1, 2, 3, 5)}
        states["1:4"] = {**SIX, "libero": 9, "libero_for": 5}
        rows = [rally(1, "us", "us"), rally(2, "us", "us", "ace"), rally(3, "us", "them", "serve_error"),
                rally(4, "them", "us", "attack_error"), rally(5, "us", "us"), rally(7, "us", "us")]
        states["1:7"] = serve
        contacts = {2: [contact(1, "serve", "ace")], 3: [contact(1, "serve", "error")],
                    4: [contact(9, "reception", "positive"), contact(77, "attack", "kill"), contact(None, "block", "point")]}
        out = ps.set_stats(1, rows, contacts, states, {1: ("us", "R1"), 3: ("us", "R1")}, {1, 5, 9}, {})
        self.assertEqual(set(out["players"]), {"1", "5", "9"})
        one, five, libero = (out["players"][k] for k in ("1", "5", "9"))
        self.assertEqual([one[k] for k in ("on", "won", "lost", "serves", "ace", "serve_error", "turns_won", "run")], [6, 5, 1, 2, 1, 1, 4, 2])
        self.assertEqual((five["on"], libero["on"], libero["clean"]), (5, 1, 1))
        self.assertEqual(out["team"]["kill"], 1)  # an unlisted shirt counts for the team only
        self.assertEqual(out["points"], {"won": {"attack": 3, "ace": 1, "block": 0, "error": 1, "unknown": 0},
                                         "lost": {"attack": 0, "ace": 0, "block": 0, "error": 1, "unknown": 0}})
        self.assertEqual((out["lost_by"]["own_serve"], out["rotations"]["R1"]["serve"], out["tagged"]), (1, [1, 2], 3))

    def test_unknown_outcomes_and_inferred_serving(self):
        rows = [rally(1, "unknown", "them")]
        contacts = {1: [contact(1, "attack", "continued"), contact(1, "attack", None)]}
        out = ps.set_stats(1, rows, contacts, {}, {1: ("them", "R2")}, {1}, {1: "outside"})
        for line in (out["players"]["1"], out["roles"]["outside"], out["team"]):
            self.assertEqual((line["attacks"], line["continued"], line["kill"]), (2, 1, 0))
        self.assertEqual((out["rotations"]["R2"]["receive"], out["rotations"]["R2"]["lost"]["their_attack"]), ([0, 1], 1))
        # Tagged contacts stay without a line-up, also for what to train.
        self.assertEqual(out["players"]["1"]["on"], 0)
        self.assertEqual(ps.focus(1, [("1", [out])])["tagged"], 2)

    def test_focus_compares_with_the_team(self):
        def match(serves, errors, others=100):
            line = {**dict.fromkeys(ps.FIELDS, 0), "on": 20, "serves": serves, "serve_error": errors}
            return [{"players": {"1": line}, "team": {**dict.fromkeys(ps.FIELDS, 0), "serves": serves + others, "serve_error": errors + 5}}]
        season = [(str(n), match(10, 3)) for n in range(4)]
        found = ps.focus(1, season)
        self.assertEqual(found["match_ids"], ["1", "2", "3"])
        self.assertEqual(found["weakest"], {"skill": "serve", "count": 9, "attempts": 30, "usual": 2})
        self.assertIsNone(ps.focus(1, [("1", match(10, 0))])["weakest"])
        self.assertIsNone(ps.focus(2, season))

    def test_totals_equal_the_published_statistics(self):
        profile = sm.parse_profile(REPO / "team-profile.md")
        index, roles = sm.player_index(profile), {n: p["role"] for p in profile for n in p["numbers"]}
        checked = 0
        for path in sorted(REPO.glob("data/*/matches/*/statistics.json")):
            analysis = json.loads(path.read_text(encoding="utf-8"))["player_analysis"]
            stats = analysis and sm.stats_view(lambda name: (path.parent / name).read_bytes(), analysis, index, roles, path.parent.name)
            if not stats:
                continue
            checked += 1
            for s in stats:
                for name, want in ((analysis["rotations"]["per_set_per_rotation"] or {}).get(str(s["number"])) or {}).items():
                    cell = s["rotations"].get(name, {"receive": [0, 0], "serve": [0, 0], "lost": {}})
                    self.assertEqual((cell["receive"], cell["serve"]), ([want["receive_won"], want["receive_attempts"]],
                                     [want["serve_won"], want["serve_attempts"]]), (path.parent.name, s["number"], name))
                    self.assertEqual(sum(cell["lost"].values()), sum(cell[k][1] - cell[k][0] for k in ("receive", "serve")))
            for p in analysis["players"]["players"]:
                if p["number"] not in index:
                    continue
                mine = ps.total(stats, p["number"])
                for (skill, outcome), field in ps._CONTACT.items():
                    self.assertEqual(mine[field], (p["skills"][skill]["outcomes"] or {}).get(outcome, 0), (path.parent.name, p["number"], field))
                self.assertEqual(mine["on"], mine["won"] + mine["lost"])
        self.assertTrue(checked)


if __name__ == "__main__":
    unittest.main()
