"""Synthetic adversarial tests for the video-first private pilot."""
import copy
import hashlib
import json
import unittest
from pathlib import Path

from player_analytics import calculate, Invalid

ROOT = Path(__file__).parent / "fixtures/player_pilot"


def enc(x):
    return (json.dumps(x, sort_keys=True) + "\n").encode()


def sha(x):
    return hashlib.sha256(x).hexdigest()


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / "actions.json").read_bytes())
        self.csv = (ROOT / "rallies.csv").read_bytes()
        self.manifest = (ROOT / "manifest.json").read_bytes()
        self.match = (ROOT / "match.json").read_bytes()

    def run_calc(self):
        return calculate(enc(self.doc), self.csv, self.manifest, self.match)

    def fail(self, msg):
        with self.assertRaisesRegex(Invalid, msg):
            self.run_calc()

    def player(self, result, p):
        return next(x for x in result["players"] if x["number"] == p)

    def rec(self, r, a=0):
        return self.doc["rallies"][r - 1]["actions"][a]

    def test_golden_snapshot_and_observed_chronology(self):
        output = calculate((ROOT / "actions.json").read_bytes(), self.csv, self.manifest, self.match)
        self.assertEqual(output, json.loads((ROOT / "statistics.json").read_bytes()))

        manifest = json.loads(self.manifest)
        match = json.loads(self.match)
        scores = [[25, 3], [25, 0], [25, 0]]
        manifest["observed_chronology"] = {"set_scores": scores, "overlay_sha256": None,
            "rallies_sha256": sha(self.csv), "reason": "Reviewed chronological scores"}
        self.manifest = enc(manifest)
        match["source_sha256"]["manifest.json"] = sha(self.manifest)
        match["observed_set_scores"] = match["inputs"]["observed_set_scores"] = scores
        match["expected_rallies"] = 78
        self.match = enc(match)
        self.doc["source_sha256"].update({"manifest.json": sha(self.manifest), "match.json": sha(self.match)})
        result = self.run_calc()
        self.assertEqual((result["coverage"]["official_rallies"], result["sets"][0]["official_rallies"],
                          self.player(result, 91)["skills"]["serve"]["eligible_attempts"]), (78, 28, 4))
        match["inputs"]["observed_set_scores"] = [[25, 4], [25, 0], [25, 0]]
        self.match = enc(match)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        self.fail("observed chronology mismatch")

    def test_restricted_candidate_and_rate_eligibility(self):
        manifest = json.loads(self.manifest)
        manifest["approved_for_publication"] = False
        self.manifest = enc(manifest)
        match = json.loads(self.match)
        match["source_sha256"]["manifest.json"] = sha(self.manifest)
        match["reconciliation"] = {"state": "verified", "reasons": []}
        self.match = enc(match)
        self.doc["source_sha256"].update({"manifest.json": sha(self.manifest), "match.json": sha(self.match)})
        self.fail("source not approved")
        res = calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)
        self.assertEqual((res["scope"], self.player(res, 91)["skills"]["serve"]["eligible_attempts"]),
                         ("private_unaccepted_candidate", 4))

        m = json.loads((ROOT / "match.json").read_bytes())
        m.update(reconciliation={"state": "pending_review", "reasons": ["overlay_conflict"]}, sets=[], effective_rate_eligibility=False)
        m["source_sha256"]["manifest.json"] = sha(self.manifest)
        self.match = enc(m)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        res = calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)
        self.assertEqual((self.player(res, 91)["skills"]["serve"]["eligible_attempts"], self.player(res, 91)["on_court"]), (4, None))
        del m["sets"]
        self.match = enc(m)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        with self.assertRaisesRegex(Invalid, "candidate requires"):
            calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)

        for flag in ("technical_observations", "season_rate_aggregation"):
            self.setUp()
            m = json.loads((ROOT / "match.json").read_bytes())
            m["analytical_eligibility"][flag] = False
            self.match = enc(m)
            self.doc["source_sha256"]["match.json"] = sha(self.match)
            r = self.run_calc()
            self.assertEqual((r["performance_allowed"], self.player(r, 91)["on_court"]), (flag == "season_rate_aggregation", None))
            if flag == "season_rate_aggregation":
                self.assertEqual(self.player(r, 91)["skills"]["serve"]["rates"]["ace"]["denominator"], 4)
            else:
                self.assertIsNone(r["skills"]["serve"]["eligible"])

        self.setUp()
        self.doc["rallies"][0]["review"] = "partial"
        self.doc["rallies"][0]["coverage"]["attack"] = "partial"
        self.assertEqual(self.player(self.run_calc(), 91)["skills"]["serve"]["eligible_attempts"], 4)
        self.doc["rallies"][0]["review"] = "not_reviewed"
        self.fail("coverage exceeds review")

        for name, mutate, check in (
            ("unknown_actor", lambda: self.rec(3, 1).__setitem__("actor", None),
             lambda r: self.assertEqual((r["skills"]["reception"]["unknown_actor"], r["skills"]["reception"]["eligible"]), (1, 0))),
            ("unknown_outcome", lambda: self.rec(3, 1).__setitem__("outcome", None),
             lambda r: self.assertEqual(self.player(r, 92)["skills"]["reception"]["unknown_outcome"], 1)),
            ("partial_coverage", lambda: self.doc["rallies"][2]["coverage"].__setitem__("reception", "partial"),
             lambda r: self.assertEqual((r["skills"]["reception"]["observed"], r["skills"]["reception"]["eligible"]), (1, 0))),
            ("low_confidence", lambda: self.rec(1).__setitem__("confidence", "low"),
             lambda r: self.assertEqual(self.player(r, 91)["skills"]["serve"]["eligible_attempts"], 3)),
        ):
            with self.subTest(case=name):
                self.setUp(); mutate(); check(self.run_calc())

    def test_volleyball_details_and_integrity_invariants(self):
        serve, attack = self.rec(1), self.rec(3, 3)
        serve.update(serve_type="force", tagged="filled")
        attack.update(attack_type="tip", attack_from="left", touches=3)
        self.doc["positions_by_set"] = {"1": {"94": "outside", "91": "setter"}}
        r = self.run_calc()
        self.assertEqual(self.player(r, 91)["skills"]["serve"]["context"]["types"], {"force": 1})
        self.assertEqual((self.player(r, 94)["position"], self.player(r, 94)["skills"]["attack"]["context"]["touches"]),
                         ("outside", {"3": 1}))
        self.doc["positions"] = {"94": "outside"}
        self.fail("positions")
        del self.doc["positions"]
        self.doc["positions_by_set"] = {"9": {"94": "outside"}}
        self.fail("positions")

        # Defence may follow a kill only as an error on the other side.
        self.setUp()
        acts = self.doc["rallies"][2]["actions"]
        after = dict(acts[-1], contact=len(acts) + 1, side="them", skill="dig", actor=None, outcome="error")
        after.pop("attack_phase", None)
        acts.append(after)
        self.run_calc()
        after["outcome"] = "controlled"
        self.fail("action after terminal")

        for name, mutate, pattern in (
            ("source_hash", lambda: setattr(self, "csv", self.csv + b"\n"), "annotation source hash"),
            ("wrong_match", lambda: self.doc.__setitem__("match_id", "1"), "source identity"),
            ("dup_contact", lambda: self.rec(3, 1).__setitem__("contact", 1), "index"),
            ("dup_rally", lambda: self.doc["rallies"].insert(1, copy.deepcopy(self.doc["rallies"][0])), "ordering/source"),
            ("inferred_actor", lambda: self.rec(1).__setitem__("observation", "inferred"), "inferred actor"),
            ("lineup_late", lambda: self.doc["rallies"][0]["on_court"].__setitem__("time", 90.5), "pre-rally"),
            ("lineup_replay", lambda: self.doc.__setitem__("replay_windows", [dict(video_id="synthetic", start=9, end=10)]), "lineup replay"),
            ("wrong_terminal", lambda: self.rec(1).__setitem__("outcome", "error"), "terminal winner"),
            ("serve_contradiction", lambda: self.rec(1).__setitem__("side", "them"), "serve contradiction"),
            ("unknown_player", lambda: self.rec(1).__setitem__("actor", 98), "participant"),
            ("dup_lineup", lambda: self.doc["rallies"][0]["on_court"]["players"].__setitem__(0, 92), "lineup"),
            ("time_outside", lambda: self.rec(1).__setitem__("time", 101), "contact 1"),
            ("unreviewed_action", lambda: self.doc["rallies"][0]["coverage"].__setitem__("serve", "not_reviewed"), "unreviewed action"),
        ):
            with self.subTest(case=name):
                self.setUp(); mutate(); self.fail(pattern)

    def test_input_hygiene_and_no_error_echo(self):
        # 3-digit shirts allowed up to 999; 1000 rejected.
        self.doc["participants"] = [291 if p == 91 else p for p in self.doc["participants"]]
        for r in self.doc["rallies"]:
            for a in r["actions"]:
                for k in ("actor", "set_destination"):
                    if a.get(k) == 91:
                        a[k] = 291
            if r.get("on_court"):
                r["on_court"]["players"] = [291 if p == 91 else p for p in r["on_court"]["players"]]
        self.assertEqual(self.player(self.run_calc(), 291)["skills"]["serve"]["observed_attempts"], 4)
        self.doc["participants"].append(1000)
        self.fail("participant")

        self.setUp()
        self.rec(1)["visibility"] = "score_only"
        self.fail("enums")

        self.setUp()
        self.rec(1)["actor"] = True
        self.fail("actor")

        with self.assertRaisesRegex(Invalid, "duplicate JSON"):
            calculate(b'{"a":1,"a":2}', self.csv, self.manifest, self.match)

        self.setUp()
        self.rec(1)["actor"] = "PRIVATE-INVALID"
        with self.assertRaises(Invalid) as cm:
            self.run_calc()
        self.assertNotIn("PRIVATE-INVALID", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
