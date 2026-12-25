"""Synthetic adversarial tests for the video-first private pilot."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from player_analytics import calculate, Invalid, OUTCOMES

ROOT = Path(__file__).parent / "fixtures/player_pilot"


def enc(x):
    return (json.dumps(x, sort_keys=True) + "\n").encode()


def sha(x):
    return hashlib.sha256(x).hexdigest()


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT/"actions.json").read_bytes())
        self.csv = (ROOT/"rallies.csv").read_bytes()
        self.manifest = (ROOT/"manifest.json").read_bytes()
        self.match = (ROOT/"match.json").read_bytes()

    def run_calc(self):
        return calculate(enc(self.doc), self.csv, self.manifest, self.match)

    def fail(self, msg):
        with self.assertRaisesRegex(Invalid, msg):
            self.run_calc()

    def player(self, result, p):
        return next(x for x in result["players"] if x["number"] == p)

    def rec(self, r, a=0):
        return self.doc["rallies"][r-1]["actions"][a]

    def test_sample_output_exact_bytes(self):
        output = calculate(
            (ROOT/"actions.json").read_bytes(), self.csv, self.manifest, self.match)
        self.assertEqual(output, json.loads((ROOT/"statistics.json").read_bytes()))

    def test_reviewed_chronology_uses_observed_denominators(self):
        manifest = json.loads(self.manifest)
        match = json.loads(self.match)
        scores = [[25,3],[25,0],[25,0]]
        manifest["observed_chronology"] = {"set_scores":scores,"overlay_sha256":None,
            "rallies_sha256":sha(self.csv),"reason":"Reviewed chronological scores"}
        self.manifest = enc(manifest)
        match["source_sha256"]["manifest.json"] = sha(self.manifest)
        match["observed_set_scores"] = scores
        match["inputs"]["observed_set_scores"] = scores
        match["expected_rallies"] = 78
        self.match = enc(match)
        self.doc["source_sha256"].update({"manifest.json":sha(self.manifest),"match.json":sha(self.match)})
        result = self.run_calc()
        self.assertEqual(result["coverage"]["official_rallies"],78)
        self.assertEqual(result["sets"][0]["official_rallies"],28)
        self.assertEqual(self.player(result,91)["skills"]["serve"]["eligible_attempts"],4)
        match["inputs"]["observed_set_scores"] = [[25,4],[25,0],[25,0]]
        self.match = enc(match)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        self.fail("observed chronology mismatch")

    def test_private_candidate_does_not_require_publication(self):
        manifest = json.loads(self.manifest)
        manifest["approved_for_publication"] = False
        self.manifest = enc(manifest)
        match = json.loads(self.match)
        match["source_sha256"]["manifest.json"] = sha(self.manifest)
        match["reconciliation"] = {"state": "verified", "reasons": []}
        self.match = enc(match)
        self.doc["source_sha256"].update({"manifest.json": sha(self.manifest),
                                         "match.json": sha(self.match)})
        self.fail("source not approved")
        result = calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)
        self.assertEqual(result["scope"], "private_unaccepted_candidate")
        self.assertEqual(self.player(result, 91)["skills"]["serve"]["eligible_attempts"], 4)
        match["reconciliation"]["state"] = "pending_review"
        self.match = enc(match)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        with self.assertRaisesRegex(Invalid, "candidate requires"):
            calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)

    def test_overlay_conflict_candidate_keeps_observed_contacts(self):
        m = json.loads(self.match)
        m["reconciliation"] = {"state": "pending_review", "reasons": ["overlay_conflict"]}
        m["sets"] = []
        m["effective_rate_eligibility"] = False
        m["analytical_eligibility"]["season_rate_aggregation"] = False
        self.match = enc(m)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        result = calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)
        self.assertEqual(self.player(result,91)["skills"]["serve"]["eligible_attempts"], 4)
        self.assertIsNone(self.player(result,91)["on_court"])

    def test_pending_candidate_multiple_warnings_keeps_contacts(self):
        m = json.loads(self.match)
        m["reconciliation"] = {"state": "pending_review", "reasons": ["decision_stale", "overlay_conflict"]}
        m["sets"] = []
        m["effective_rate_eligibility"] = False
        self.match = enc(m)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        result = calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)
        self.assertEqual(self.player(result, 91)["skills"]["serve"]["eligible_attempts"], 4)
        self.assertIsNone(self.player(result, 91)["on_court"])
        del m["sets"]
        self.match = enc(m)
        self.doc["source_sha256"]["match.json"] = sha(self.match)
        with self.assertRaisesRegex(Invalid, "candidate requires"):
            calculate(enc(self.doc), self.csv, self.manifest, self.match, candidate=True)

    def test_complete_serve_in_partial_rally(self):
        rally = self.doc["rallies"][0]
        rally["review"] = "partial"
        rally["coverage"]["attack"] = "partial"
        result = self.run_calc()
        self.assertEqual(self.player(result, 91)["skills"]["serve"]["eligible_attempts"], 4)
        rally["review"] = "not_reviewed"
        self.fail("coverage exceeds review")

    def test_all_skill_metrics(self):
        r = self.run_calc()
        def skin(p,s):
            return self.player(r,p)["skills"][s]
        serve=skin(91,"serve")
        self.assertEqual(serve["observed_attempts"],4)
        self.assertEqual(serve["rates"]["ace"], {"numerator":1,"denominator":4,"rate":.25})
        self.assertEqual(serve["rates"]["error"]["numerator"],1)
        self.assertEqual(skin(92,"reception")["outcomes"]["positive"],1)
        self.assertEqual(skin(93,"set")["context"]["destination_counts"],{"94":1,"unknown":1})
        atk=skin(94,"attack")
        self.assertEqual(atk["rates"]["efficiency"],{"numerator":1,"denominator":3,"rate":1/3})
        self.assertEqual(atk["context"]["by_phase"]["first"],{"kill":1})
        self.assertEqual(skin(95,"block")["outcomes"]["touch"],1)
        dig=skin(96,"dig")
        self.assertEqual(dig["observed_attempts"],2)
        self.assertEqual(dig["unknown_outcome"],1)
        self.assertEqual(dig["eligible_attempts"],1)
        self.assertIsNone(skin(97,"serve")["observed_attempts"])
        self.assertIsNone(self.player(r,97)["on_court"])
        self.assertEqual(r["coverage"]["official_rallies"],77)
        self.assertEqual(r["coverage"]["missing_rallies"],70)
        self.assertEqual(r["coverage"]["verified_lineups"],5)
        self.assertEqual(self.player(r,91)["on_court"]["serve_won"],2)
        self.assertEqual(self.player(r,91)["on_court"]["receive_won"],1)
        self.assertEqual(r["sets"][0]["review"]["complete"],5)

    def test_optional_contact_details(self):
        serve, attack = self.rec(1), self.rec(3, 3)
        serve.update(serve_type="force", tagged="filled")
        attack.update(attack_type="tip", attack_from="left", touches=3)
        self.doc["positions"] = {"94": "outside"}
        r = self.run_calc()
        self.assertEqual(self.player(r, 91)["skills"]["serve"]["context"]["types"], {"force": 1})
        context = self.player(r, 94)["skills"]["attack"]["context"]
        self.assertEqual((context["types"], context["from"], context["touches"]), ({"tip": 1}, {"left": 1}, {"3": 1}))
        self.assertNotIn("misses", context)  # nobody recorded one: absent, not zero
        self.assertEqual((self.player(r, 94)["position"], "position" in self.player(r, 91)), ("outside", False))
        for contact, field, value in ((serve, "attack_type", "tip"), (attack, "attack_type", "smash"),
                                      (attack, "touches", True), (attack, "touches", 4), (attack, "miss", "net")):
            old = dict(contact)
            contact[field] = value
            with self.assertRaises(Invalid, msg=field):
                self.run_calc()
            contact.clear()
            contact.update(old)
        self.doc["positions"] = {"94": "keeper"}
        self.fail("positions")

    def test_positions_per_set(self):
        self.doc["positions_by_set"] = {"1": {"94": "outside", "91": "setter"}}
        r = self.run_calc()
        self.assertEqual((self.player(r, 94)["position"], self.player(r, 94)["positions_by_set"]), ("outside", {"1": "outside"}))
        self.doc["positions"] = {"94": "outside"}
        self.fail("positions")
        del self.doc["positions"]
        for wrong in ({"9": {"94": "outside"}}, {"1": {"94": "keeper"}}, {"1": "outside"}, []):
            self.doc["positions_by_set"] = wrong
            self.fail("positions")

    def test_defence_may_follow_a_kill_only_on_the_other_side(self):
        acts = self.doc["rallies"][2]["actions"]
        kill = acts[-1]
        after = dict(kill, contact=len(acts) + 1, side="them", skill="dig", actor=None, outcome="error")
        after.pop("attack_phase", None)
        acts.append(after)
        self.run_calc()
        after["outcome"] = "controlled"
        self.fail("action after terminal")
        after.update(outcome="error", side="us")
        with self.assertRaises(Invalid):
            self.run_calc()

    def test_three_digit_shirt_numbers(self):
        # HS11 shirt numbers have up to three digits; renumber 91 -> 291 everywhere.
        self.doc["participants"] = [291 if p == 91 else p for p in self.doc["participants"]]
        for r in self.doc["rallies"]:
            for a in r["actions"]:
                for k in ("actor", "set_destination"):
                    if a.get(k) == 91:
                        a[k] = 291
            if r.get("on_court"):
                r["on_court"]["players"] = [291 if p == 91 else p for p in r["on_court"]["players"]]
        r = self.run_calc()
        self.assertEqual(self.player(r, 291)["skills"]["serve"]["observed_attempts"], 4)
        self.doc["participants"].append(1000)
        self.fail("participant")

    def test_source_hash(self):
        self.csv += b"\n"
        self.fail("annotation source hash")
        self.doc["source_sha256"]["rallies.csv"]=sha(self.csv)
        self.fail("approved source hash")

    def test_wrong_match(self):
        self.doc["match_id"]="1"
        self.fail("source identity")

    def test_wrong_season(self):
        self.doc["season"]="2026-27"
        self.fail("source identity")

    def test_duplicate_contact(self):
        self.rec(3,1)["contact"]=1
        self.fail("index")

    def test_duplicate_rally(self):
        self.doc["rallies"].insert(1,copy.deepcopy(self.doc["rallies"][0]))
        self.fail("ordering/source")

    def test_out_of_range(self):
        self.doc["rallies"][-1]["rally"]=99
        self.fail("ordering/source")

    def test_missing_review_row(self):
        self.doc["rallies"].pop()
        result = self.run_calc()
        self.assertEqual(sum(result["coverage"]["review"].values()), result["coverage"]["logged_rallies"])
        self.assertGreaterEqual(result["coverage"]["review"]["not_reviewed"], 1)

    def test_unknown_actor_precludes_denominator(self):
        self.rec(3,1)["actor"]=None
        r=self.run_calc()
        self.assertEqual(r["skills"]["reception"]["unknown_actor"],1)
        self.assertEqual(r["skills"]["reception"]["eligible"],0)
        self.assertIsNone(self.player(r,92)["skills"]["reception"]["rates"])

    def test_unknown_outcome_precludes_denominator(self):
        self.rec(3,1)["outcome"]=None
        r=self.run_calc()
        self.assertEqual(r["skills"]["reception"]["classified"],0)
        self.assertEqual(self.player(r,92)["skills"]["reception"]["unknown_outcome"],1)
        self.assertIsNone(self.player(r,92)["skills"]["reception"]["rates"])

    def test_partial_rally_not_rate_eligible(self):
        self.doc["rallies"][2]["coverage"]["reception"]="partial"
        r=self.run_calc()
        self.assertEqual(r["skills"]["reception"]["observed"],1)
        self.assertEqual(r["skills"]["reception"]["eligible"],0)

    def test_inferred_actor_rejected(self):
        self.rec(1)["observation"]="inferred"
        self.fail("inferred actor")

    def test_low_confidence_not_counted(self):
        self.rec(1)["confidence"]="low"
        # paired receipt error now remains independently valid
        r=self.run_calc()
        self.assertEqual(r["skills"]["serve"]["low_or_inferred"],1)
        self.assertEqual(self.player(r,91)["skills"]["serve"]["eligible_attempts"],3)

    def test_uncertain_complementary_terminal(self):
        self.rec(1,1)["confidence"]="low"
        r=self.run_calc()
        self.assertEqual(self.player(r,91)["skills"]["serve"]["outcomes"]["ace"],1)

    def test_lineup_late_or_replay(self):
        self.doc["rallies"][0]["on_court"]["time"]=90.5
        self.fail("pre-rally")
        self.doc["rallies"][0]["on_court"]["time"]=10
        self.doc["replay_windows"]=[dict(video_id="synthetic",start=9,end=10)]
        self.fail("lineup replay")

    def test_low_confidence_source_time_not_exact_bound(self):
        self.csv=self.csv.replace(b",10,18,high,",b",12,18,low,",1)
        m=json.loads(self.manifest); m["sha256"]["rallies.csv"]=sha(self.csv)
        self.manifest=enc(m)
        stats=json.loads(self.match)
        stats["source_sha256"]["rallies.csv"]=sha(self.csv)
        stats["source_sha256"]["manifest.json"]=sha(self.manifest)
        self.match=enc(stats)
        self.doc["source_sha256"]={"rallies.csv":sha(self.csv),"manifest.json":sha(self.manifest),"match.json":sha(self.match)}
        r=self.run_calc()
        self.assertEqual(self.player(r,91)["skills"]["serve"]["outcomes"]["ace"],1)
        self.assertEqual(r["coverage"]["verified_lineups"],5)

    def test_wrong_terminal_winner(self):
        self.rec(1)["outcome"]="error"
        self.fail("terminal winner")

    def test_two_terminal_events(self):
        self.rec(1,1)["skill"]="attack"
        self.fail("incompatible terminal")

    def test_following_contact(self):
        self.rec(1,1)["outcome"]="positive"
        self.fail("action after terminal")

    def test_serve_contradiction(self):
        self.rec(1)["side"]="them"
        self.fail("serve contradiction")

    def test_unknown_player(self):
        self.rec(1)["actor"]=98
        self.fail("participant")

    def test_lineup_contradiction(self):
        self.doc["rallies"][0]["on_court"]["players"][0]=97
        self.fail("participant")

    def test_duplicate_lineup(self):
        self.doc["rallies"][0]["on_court"]["players"][0]=92
        self.fail("lineup")

    def test_time_outside_video(self):
        self.rec(1)["time"]=101
        self.fail("contact 1")

    def test_replay_contact(self):
        self.doc["replay_windows"]=[dict(video_id="synthetic",start=10,end=12)]
        self.fail("replay")

    def test_unreviewed_action(self):
        self.doc["rallies"][0]["coverage"]["serve"]="not_reviewed"
        self.fail("unreviewed action")

    def test_restricted_evidence(self):
        for flag in ("technical_observations","season_rate_aggregation"):
            with self.subTest(flag=flag):
                m=json.loads((ROOT/"match.json").read_bytes())
                m["analytical_eligibility"][flag]=False
                self.match=enc(m)
                self.doc["source_sha256"]["match.json"]=sha(self.match)
                r=self.run_calc()
                self.assertEqual(r["performance_allowed"], flag == "season_rate_aggregation")
                if flag == "season_rate_aggregation":
                    self.assertEqual(r["skills"]["serve"]["eligible"], 4)
                    self.assertEqual(self.player(r,91)["skills"]["serve"]["rates"]["ace"]["denominator"], 4)
                else:
                    self.assertIsNone(r["skills"]["serve"]["eligible"])
                    self.assertIsNone(self.player(r,91)["skills"]["serve"]["outcomes"])
                self.assertIsNone(self.player(r,91)["on_court"])

    def test_unknown_visibility_enum(self):
        self.rec(1)["visibility"]="score_only"
        self.fail("enums")

    def test_bool_not_number(self):
        self.rec(1)["actor"]=True
        self.fail("actor")

    def test_duplicate_json_key(self):
        with self.assertRaisesRegex(Invalid,"duplicate JSON"):
            calculate(b'{"a":1,"a":2}',self.csv,self.manifest,self.match)

    def test_reference_error_not_echoed(self):
        self.rec(1)["actor"]="PRIVATE-INVALID"
        with self.assertRaises(Invalid) as cm:
            self.run_calc()
        self.assertNotIn("PRIVATE-INVALID",str(cm.exception))


if __name__ == "__main__":
    unittest.main()
