import csv
import hashlib
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from analyze_recordings import FIELDS, FIELDS_V11, validate_match, build, season_summary

class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.folder=self.root/"matches"/"2026-27"/"2017651"
        self.folder.mkdir(parents=True)
        self.data={"results":[{"url":"https://api.nevobo.nl/permalink/wedstrijd/2017651","date":"2026-11-20T21:15:00+01:00",
            "home":"vv Jonas HS 4","away":"Spaarnestad HS 11","home_sets":1,"away_sets":3,
            "set_scores":[[24,26],[16,25],[25,17],[23,25]]}]}
        self.meta={"schema_version":"1.0","season":"2026-27","nevobo_match_id":"2017651","overlay_game_id":None,
                   "match_date":"2026-11-20","team":"Spaarnestad HS 11","opponent":"vv Jonas HS 4","status":"finalized",
                   "available_at":"2026-12-10T12:00:00+01:00","approved_for_publication":True,
                   "official_set_scores":[[26,24],[25,16],[17,25],[25,23]],
                   "videos":[{"video_id":"part1","duration_seconds":500},{"video_id":"part2","duration_seconds":500}]}
        self.rows=[
            self.row(1,1,"part1",0,0,"us","them"),
            self.row(1,2,"part1",1,0,"us","us"),
            self.row(4,42,"part2",19,22,"us","them"),
            self.row(4,43,"part2",20,22,"us","us"),
            self.row(4,48,"part2",24,23,"us","unknown")]
        self.save()
    def row(self,s,n,vid,u,t,winner,serving):
        return dict(zip(FIELDS,[s,n,vid,n*3,n*3+1,u,t,u+(winner=="us"),t+(winner=="them"),
          serving,"unknown" if serving=="unknown" else "observed",winner,"unknown","unknown","high","unknown","high","full"]))
    def save(self):
        with (self.folder/"rallies.csv").open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(self.rows)
        (self.folder/"observations.json").write_text("[]\n")
        self.rehash()
    def rehash(self):
        self.meta["sha256"]={n:hashlib.sha256((self.folder/n).read_bytes()).hexdigest() for n in ("rallies.csv","observations.json")}
        (self.folder/"manifest.json").write_text(json.dumps(self.meta))
    def check(self): return validate_match(self.folder,self.data,self.root/"overlay",public=True)
    def test_reviewed_chronology_keeps_official_scores_and_service_continuity(self):
        self.upgrade()
        self.meta["schema_version"]="1.2"
        self.meta["analytical_eligibility"]={"score_flow":True,"season_rate_aggregation":True,
            "technical_observations":False,"reason":"Synthetic reviewed chronology"}
        self.rehash()
        # Same official outcome; first two sets transposed, one extra opponent point.
        scores = [[25,17],[26,24],[17,25],[25,23]]
        self.meta["observed_chronology"] = {"set_scores":scores,"overlay_sha256":None,
            "rallies_sha256":self.meta["sha256"]["rallies.csv"],"reason":"Reviewed video chronology"}
        self.rows[1]["video_id"] = "part2"  # camera moved after first point, not a new set
        self.save_v11()
        self.meta["observed_chronology"]["rallies_sha256"] = self.meta["sha256"]["rallies.csv"]
        self.rehash()
        r = self.check()
        self.assertEqual(r["official_set_scores"], [[26,24],[25,16],[17,25],[25,23]])
        self.assertEqual(r["observed_set_scores"],scores)
        self.assertEqual(r["expected_rallies"],182)
        self.assertEqual(r["sets"][0]["official_score"],[26,24])
        self.assertEqual(r["sets"][0]["observed_score"],[25,17])
        self.assertEqual([x["serving"] for x in r["sets"][0]["score_timeline"]],["them","us"])
        self.assertEqual(r["sets"][0]["missing_rallies"],40)
        self.assertTrue(r["analytical_eligibility"]["season_rate_aggregation"])
        self.meta["observed_chronology"]["rallies_sha256"] = "0"*64
        self.rehash()
        with self.assertRaisesRegex(ValueError,"source changed"): self.check()

    def test_chronology_linked_overlay_conflict_and_stale_review(self):
        self.upgrade()
        self.meta["schema_version"]="1.2"
        self.meta["analytical_eligibility"]={"score_flow":True,"season_rate_aggregation":True,
            "technical_observations":False,"reason":"Synthetic reviewed chronology"}
        self.rehash()
        scores = [[25,17],[26,24],[17,25],[25,23]]
        overlay = self.root/"overlay"
        overlay.mkdir()
        path = overlay/"game-99.json"
        game = {"id":99,"home":{"name":"vv Jonas HS 4"},"guest":{"name":"Spaarnestad HS 11"},
                "start":"2026-11-20T21:15:00+01:00",
                "sets":[{"score":x[::-1]} for x in scores]}
        path.write_text(json.dumps(game))
        self.meta["overlay_game_id"] = 99
        self.meta["observed_chronology"] = {"set_scores":scores,
            "overlay_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "rallies_sha256":self.meta["sha256"]["rallies.csv"],"reason":"Reviewed video chronology"}
        self.rehash()
        result = self.check()
        self.assertEqual(result["overlay_status"],"score_conflict")
        self.assertEqual(result["inputs"]["chronology_review"]["decision"],"observed_chronology")
        self.assertTrue(result["analytical_eligibility"]["season_rate_aggregation"])
        with contextlib.redirect_stdout(io.StringIO()):
            status = build(self.root/"matches",self.root/"out",self.data,overlay)
        self.assertEqual(status["status"],"ok")
        path.write_text(json.dumps(game)+"\n")
        with contextlib.redirect_stdout(io.StringIO()):
            status = build(self.root/"matches",self.root/"out",self.data,overlay)
        self.assertIn("2017651:decision_stale",status["blocking"])
        self.assertTrue((self.root/"out"/"quarantine"/"2017651.json").exists())

    def test_chronology_cannot_change_match_winner(self):
        self.upgrade()
        self.meta["schema_version"]="1.2"
        self.meta["analytical_eligibility"]={"score_flow":True,"season_rate_aggregation":True,
            "technical_observations":False,"reason":"Synthetic reviewed chronology"}
        self.rehash()
        self.meta["observed_chronology"] = {"set_scores":[[24,26],[25,16],[17,25],[25,23]],
            "overlay_sha256":None,"rallies_sha256":self.meta["sha256"]["rallies.csv"],"reason":"Test"}
        self.rehash()
        with self.assertRaisesRegex(ValueError,"winner/count"): self.check()

    def test_partial_deuce_and_late(self):
        r=self.check()
        self.assertEqual(r["official_result"],[3,1])
        self.assertEqual(r["expected_rallies"],181)
        self.assertEqual(r["missing_rallies"],176)
        self.assertEqual(r["sets"][3]["gaps"],[[1,41],[44,47]])
        self.assertEqual(r["late"]["won"],3)
        self.assertEqual(r["close_late"]["won"],2)
        self.assertEqual(r["sets"][3]["longest_observed_runs"]["us"],2)
        self.assertEqual(r["sideout"]["attempts"],2)
        self.assertEqual(r["breakpoint"]["attempts"],2)
    def test_invalid_extra_field(self):
        with (self.folder/"rallies.csv").open("a") as f: f.write(",".join(str(self.rows[-1][k]) for k in FIELDS)+",extra\n")
        self.rehash()
        with self.assertRaisesRegex(ValueError,"Malformed CSV"): self.check()
    def test_hash_mismatch(self):
        (self.folder/"observations.json").write_text("[ ]")
        with self.assertRaisesRegex(ValueError,"hash mismatch"): self.check()
    def test_invalid_identity(self):
        self.meta["opponent"]="wrong";self.save()
        with self.assertRaisesRegex(ValueError,"identity"): self.check()
    def test_gap_cannot_reverse_score(self):
        self.rows[-1]=self.row(4,47,"part2",23,23,"them","unknown");self.rows[-1]["score_them_after"]=24;self.save()
        with self.assertRaises(ValueError): self.check()
    def test_idempotent_and_quarantine(self):
        out=self.root/"out"
        build(self.root/"matches",out,self.data,self.root/"overlay")
        before={str(p.relative_to(out)):p.read_bytes() for p in out.rglob("*.json")}
        build(self.root/"matches",out,self.data,self.root/"overlay")
        self.assertEqual(before,{str(p.relative_to(out)):p.read_bytes() for p in out.rglob("*.json")})
        self.meta["approved_for_publication"]=False;self.save()
        build(self.root/"matches",out,self.data,self.root/"overlay")
        self.assertFalse((out/"matches"/"2017651.json").exists())
        self.assertEqual(json.loads((out/"coverage.json").read_text())["reviewed_matches"],0)

    def upgrade(self):
        self.meta["schema_version"]="1.1"
        for r in self.rows:
            r.update(review_status="not_reviewed",t_score_change="",phase="unknown",phase_confidence="unknown")
        self.save_v11()

    def save_v11(self):
        with (self.folder/"rallies.csv").open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=FIELDS_V11);w.writeheader();w.writerows(self.rows)
        self.rehash()

    def test_v11_review_and_phase(self):
        self.upgrade()
        self.rows[0].update(review_status="reviewed",phase="transition",phase_confidence="medium",t_score_change="5")
        self.rows[1].update(review_status="reviewed",phase="unknown",visibility="partial")
        self.save_v11()
        r=self.check()
        self.assertEqual(r["source_schema_version"],"1.1")
        self.assertEqual(r["technical_review"],{"reviewed":2,"not_reviewed":3,"unknown":0,"classified":0,"unclassified":2,"logged":5})
        self.assertEqual(r["rally_phases"]["us:transition"],1)
        self.assertEqual(r["score_timestamp_coverage"]["won"],1)
        self.assertEqual(r["sets"][0]["score_timeline"][0]["t_score_change"],5)
        self.assertEqual(r["sets"][0]["duration_sample"]["count"],1)

    def test_v11_unreviewed_phase_rejected(self):
        self.upgrade()
        self.rows[0].update(phase="transition",phase_confidence="medium")
        self.save_v11()
        with self.assertRaisesRegex(ValueError,"Unreviewed"): self.check()

    def test_v11_invalid_score_timestamp(self):
        self.upgrade()
        self.rows[0]["t_score_change"]="501"
        self.save_v11()
        with self.assertRaisesRegex(ValueError,"beyond video"): self.check()

    def test_v11_score_timestamp_order(self):
        self.upgrade()
        self.rows[0]["t_score_change"]="20"
        self.rows[1]["t_score_change"]="10"
        self.save_v11()
        with self.assertRaisesRegex(ValueError,"reversed"): self.check()

    def test_v1_unknown_scope(self):
        r=self.check()
        self.assertEqual(r["source_schema_version"],"1.0")
        self.assertEqual(r["technical_review"]["unknown"],5)
        self.assertEqual(r["phase_classified"]["won"],0)

    def test_v1_explicit_review_convention(self):
        self.rows[0]["visibility"]="score_only"
        self.meta["review_notes"]={"visibility_convention":"full or partial means reviewed; score_only means not reviewed",
                                   "reviewed_rallies":4,"not_reviewed":1,"reviewed_classified":0,"reviewed_unclassified":4}
        self.save()
        self.assertEqual(self.check()["technical_review"]["reviewed"],4)
        self.meta["review_notes"]["reviewed_rallies"]=3
        self.save()
        with self.assertRaisesRegex(ValueError,"Review notes count mismatch"): self.check()

    def restrict(self):
        self.upgrade()
        self.meta["schema_version"]="1.2"
        self.meta["analytical_eligibility"]={"score_flow":True,"season_rate_aggregation":False,
                                            "technical_observations":False,"reason":"Non-representative sample"}
        self.save_v11()

    def test_v12_requires_eligibility(self):
        self.upgrade()
        self.meta["schema_version"]="1.2"
        self.save_v11()
        with self.assertRaisesRegex(ValueError,"requires analytical eligibility"): self.check()

    def test_v12_restricted_rates_not_aggregated(self):
        eligible=self.check()
        self.restrict()
        restricted=self.check()
        self.assertEqual(restricted["rate_scope"],"restricted_sample")
        self.assertIsNone(restricted["sideout"])
        self.assertEqual(restricted["observed_subset_rates"]["sideout"]["attempts"],2)
        self.assertNotIn("sideout",restricted["sets"][0])
        self.assertEqual(restricted["sets"][0]["observed_subset_rates"]["sideout"]["attempts"],1)
        result=season_summary([eligible,restricted])
        self.assertEqual(result["sideout"],eligible["sideout"])
        self.assertEqual(season_summary([restricted])["sideout"]["attempts"],0)
        self.assertEqual(result["excluded_match_ids"],["2017651"])

    def test_v12_build_retains_restricted_evidence(self):
        self.restrict()
        out=self.root/"out"
        build(self.root/"matches",out,self.data,self.root/"overlay")
        current=json.loads((out/"current.json").read_text())
        self.assertEqual(current["reviewed_matches"],1)
        self.assertEqual(current["rate_eligible_matches"],0)
        self.assertEqual(current["coverage"]["won"],5)
        self.assertIsNone(current["matches"][0]["sideout"])
        self.assertEqual(current["season_metrics"]["2026-27"]["sideout"]["attempts"],0)
        self.assertTrue((out/"matches"/"2017651.json").exists())
        opponents=json.loads((out/"opponents.json").read_text())["opponents"]
        self.assertFalse(opponents["vv Jonas HS 4"][0]["analytical_eligibility"]["season_rate_aggregation"])

    def test_v12_conflicting_overlay_is_not_silently_restricted(self):
        self.restrict()
        self.meta["overlay_game_id"]=15
        self.meta["analytical_eligibility"]["season_rate_aggregation"]=True
        self.save_v11()
        overlay=self.root/"overlay"
        overlay.mkdir()
        (overlay/"game-15.json").write_text(json.dumps({"id":15,"home":{"name":"vv Jonas HS 4"},
            "guest":{"name":"Spaarnestad HS 11"},"start":"2026-11-20T20:00:00Z",
            "sets":[{"score":s} for s in [[24,26],[18,25],[25,17],[23,25]]]}))
        r=self.check()
        self.assertEqual(r["overlay_status"],"score_conflict")
        # validate_match no longer flips eligibility; build() holds the match as pending_review/overlay_conflict.
        self.assertTrue(r["analytical_eligibility"]["season_rate_aggregation"])
        self.assertIn("Uncovered overlay/official set-score conflict; pending review",r["warnings"])
        out=self.root/"out"
        build(self.root/"matches",out,self.data,overlay)
        self.assertFalse((out/"matches"/"2017651.json").exists())
        self.assertEqual(json.loads((out/"coverage.json").read_text())["reviewed_matches"],0)
        self.assertEqual(json.loads((out/"reconciliation.json").read_text())["status"],"attention")

    def test_v12_flags_are_strict(self):
        self.restrict()
        self.meta["analytical_eligibility"]["season_rate_aggregation"]="false"
        self.save_v11()
        with self.assertRaisesRegex(ValueError,"must be booleans"): self.check()


TEAM_NAME = "Spaarnestad HS 11"
REPO = Path(__file__).resolve().parent.parent
# Frozen copies (as of commit 7c61d74) so live Nevobo/overlay/recording updates never break these tests.
FIXTURE = Path(__file__).resolve().parent/"fixtures"/"recordings_v12"

class ReconciliationTests(unittest.TestCase):
    """Run the real pipeline on a temp copy of the repository's evidence and inject source faults."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        shutil.copytree(FIXTURE/"matches", self.dir/"matches")
        shutil.copytree(FIXTURE/"overlay", self.dir/"overlay")
        self.data = json.loads((FIXTURE/"normalized.json").read_text(encoding="utf-8"))
        self.out = self.dir/"out"
        self.run_build()
        self.base = self.snapshot()

    def run_build(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return build(self.dir/"matches", self.out, self.data, self.dir/"overlay")

    def snapshot(self):
        return {str(p.relative_to(self.out)): p.read_bytes() for p in sorted(self.out.rglob("*")) if p.is_file()}

    def load(self, rel): return json.loads((self.out/rel).read_text(encoding="utf-8"))
    def rec(self, mid): return {r["match_id"]: r for r in self.load("reconciliation.json")["matches"]}[mid]
    def manifest(self, mid): return next((self.dir/"matches").glob(f"*/{mid}/manifest.json"))

    def official(self, mid):
        return next(m for m in self.data["results"] if m["url"].rstrip("/").endswith(mid))

    def correct_official(self, mid):
        m = self.official(mid)
        for sc in m["set_scores"]:
            lo = 0 if sc[0] < sc[1] else 1
            if max(sc) == 25 and abs(sc[0]-sc[1]) >= 3:
                sc[lo] -= 1
                return
        self.fail("no adjustable set")

    def overlay_file(self, gid): return self.dir/"overlay"/f"game-{gid}.json"
    def edit_overlay(self, gid, fn):
        g = json.loads(self.overlay_file(gid).read_text(encoding="utf-8")); fn(g)
        self.overlay_file(gid).write_text(json.dumps(g), encoding="utf-8")
    def edit_manifest(self, mid, fn):
        p = self.manifest(mid); m = json.loads(p.read_text(encoding="utf-8")); fn(m)
        p.write_text(json.dumps(m, indent=2), encoding="utf-8")
    def overlay_sha(self, gid): return hashlib.sha256(self.overlay_file(gid).read_bytes()).hexdigest()

    def assertOthersIdentical(self, changed):
        now = self.snapshot()
        for k, v in self.base.items():
            if k in {f"matches/{c}.json" for c in changed}: continue
            if k in ("coverage.json", "current.json", "reconciliation.json", "opponents.json"): continue
            self.assertEqual(now.get(k), v, k)

    def test_baseline_verified_and_restricted_unchanged(self):
        r = self.load("reconciliation.json")
        self.assertEqual((r["status"], r["blocking"]), ("ok", []))
        self.assertEqual({x["state"] for x in r["matches"]}, {"verified"})
        self.assertFalse((self.out/"quarantine").exists())
        for mid in ("2017335", "2017464"):
            m = self.load(f"matches/{mid}.json")
            self.assertFalse(m["analytical_eligibility"]["season_rate_aggregation"])
            self.assertEqual(m["rate_scope"], "restricted_sample")
        m = self.load("matches/2017464.json")
        self.assertEqual(m["overlay_status"], "score_conflict")
        self.assertTrue(m["analytical_eligibility"]["reason"].endswith("; unresolved overlay/official set-score conflict"))
        self.assertEqual(m["inputs"]["official_set_scores"], m["official_set_scores"])
        self.assertEqual(self.load("current.json")["quarantined_match_ids"], [])

    def test_idempotent_rerun_byte_identical(self):
        self.run_build()
        self.assertEqual(self.snapshot(), self.base)

    def test_official_correction_quarantines_not_deletes(self):
        prev = (self.out/"matches"/"2017464.json").read_bytes()
        self.correct_official("2017464")
        res = self.run_build()
        self.assertFalse((self.out/"matches"/"2017464.json").exists())
        q = self.load("quarantine/2017464.json")
        self.assertEqual((q["state"], q["reasons"]), ("pending_review", ["official_changed"]))
        self.assertEqual(q["last_known_good"], json.loads(prev))
        self.assertEqual(q["last_known_good_sha256"], hashlib.sha256(prev).hexdigest())
        r = self.rec("2017464")
        self.assertNotEqual(r["approved_official_set_scores"], r["current_official_set_scores"])
        self.assertEqual(res["status"], "attention")
        self.assertEqual(self.load("reconciliation.json")["blocking"], ["2017464:official_changed"])
        self.assertEqual(self.load("current.json")["quarantined_reasons"], {"2017464": ["official_changed"]})
        self.assertEqual(self.load("coverage.json")["quarantined_match_ids"], ["2017464"])
        self.assertNotIn("2017464", [m["match_id"] for m in self.load("current.json")["matches"]])
        self.assertOthersIdentical({"2017464"})
        # A second run must not replace last-known-good.
        self.run_build()
        self.assertEqual(self.load("quarantine/2017464.json")["last_known_good_sha256"], hashlib.sha256(prev).hexdigest())

    def test_strict_exit_code(self):
        data = self.dir/"data.json"
        cmd = [sys.executable, str(REPO/"scripts"/"analyze_recordings.py"), "--root", str(self.dir/"matches"),
               "--out", str(self.out), "--data", str(data), "--overlay", str(self.dir/"overlay"), "--strict"]
        data.write_text(json.dumps(self.data))
        ok = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0)
        self.assertIn("RECONCILIATION_CHECK", ok.stdout)
        self.correct_official("2017464")
        data.write_text(json.dumps(self.data))
        bad = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 3)
        self.assertIn('"status": "attention"', bad.stdout)
        cmd.remove("--strict")
        self.assertEqual(subprocess.run(cmd, capture_output=True, text=True).returncode, 0)

    def test_recovery_restores_byte_identical_outputs(self):
        original = json.loads(json.dumps(self.data))
        self.correct_official("2017464")
        self.run_build()
        self.assertTrue((self.out/"quarantine"/"2017464.json").exists())
        self.data = original
        self.run_build()
        self.assertFalse((self.out/"quarantine"/"2017464.json").exists())
        self.assertEqual(self.snapshot(), self.base)

    def test_trailing_placeholder_set_ignored(self):
        self.edit_overlay(16, lambda g: g["sets"].append({"score": [0, 0], "events": []}))
        self.run_build()
        self.assertEqual(self.rec("2017479")["state"], "verified")
        m = self.load("matches/2017479.json")
        self.assertEqual(m["inputs"]["overlay_notes"], ["placeholder_sets_ignored: 1"])
        self.assertEqual(m["overlay_status"], "scores_agree")
        old = json.loads(self.base["matches/2017479.json"])
        self.assertEqual(m["analytical_eligibility"], old["analytical_eligibility"])
        self.assertTrue(m["analytical_eligibility"]["season_rate_aggregation"])
        so = self.load("current.json")["season_metrics"]["2026-27"]["sideout"]
        self.assertEqual((so["won"], so["attempts"]), (86, 167))
        self.assertEqual(self.load("reconciliation.json")["status"], "ok")
        self.assertEqual(self.rec("2017479")["overlay_notes"], ["placeholder_sets_ignored: 1"])
        self.assertFalse((self.out/"quarantine").exists())

    def conflict_2017479(self):
        def f(g): g["sets"][0]["score"] = [g["sets"][0]["score"][0] + 1, g["sets"][0]["score"][1]]
        self.edit_overlay(16, f)

    def test_real_overlay_conflict_pending_review(self):
        self.conflict_2017479()
        res = self.run_build()
        self.assertEqual(res["status"], "attention")
        r = self.rec("2017479")
        self.assertEqual((r["state"], r["reasons"]), ("pending_review", ["overlay_conflict"]))
        self.assertEqual(r["overlay_sha256"], self.overlay_sha(16))
        self.assertFalse((self.out/"matches"/"2017479.json").exists())
        q = self.load("quarantine/2017479.json")
        self.assertEqual(q["last_known_good"], json.loads(self.base["matches/2017479.json"]))
        cur = self.load("current.json")
        sm = cur["season_metrics"]["2026-27"]
        self.assertNotIn("2017479", sm["contributing_match_ids"])
        self.assertNotIn("2017479", sm["excluded_match_ids"])
        self.assertEqual(cur["quarantined_reasons"], {"2017479": ["overlay_conflict"]})
        self.assertEqual(self.load("reconciliation.json")["blocking"], ["2017479:overlay_conflict"])
        self.assertNotIn("2017479", [m["match_id"] for m in cur["matches"]])
        self.assertOthersIdentical({"2017479"})

    def decision_body(self, decision):
        m = json.loads(self.manifest("2017479").read_text(encoding="utf-8"))
        return {"kind": "overlay_conflict", "overlay_sha256": self.overlay_sha(16),
                "rallies_sha256": m["sha256"]["rallies.csv"], "official_set_scores": m["official_set_scores"],
                "decision": decision, "reason": "Reviewed against recording"}

    def decide(self, decision, sha=None, **extra):
        self.edit_manifest("2017479", lambda m: m.update(reconciliation_decisions=[
            dict(self.decision_body(decision), overlay_sha256=sha or self.overlay_sha(16), **extra)]))

    def test_decision_restrict_rates(self):
        self.conflict_2017479(); self.decide("restrict_rates")
        self.run_build()
        r = self.rec("2017479")
        self.assertEqual(r["state"], "verified")
        self.assertEqual(r["decision_applied"]["decision"], "restrict_rates")
        m = self.load("matches/2017479.json")
        self.assertFalse(m["analytical_eligibility"]["season_rate_aggregation"])
        self.assertIsNone(m["sideout"])
        self.assertIn("2017479", self.load("current.json")["season_metrics"]["2026-27"]["excluded_match_ids"])
        self.assertFalse((self.out/"quarantine"/"2017479.json").exists())
        self.assertEqual(self.load("reconciliation.json")["status"], "ok")

    def test_decision_retain_eligibility(self):
        self.conflict_2017479(); self.decide("retain_eligibility")
        self.run_build()
        m = self.load("matches/2017479.json")
        self.assertTrue(m["analytical_eligibility"]["season_rate_aggregation"])
        self.assertEqual(m["overlay_status"], "score_conflict")
        self.assertTrue(any("retained by review decision" in w for w in m["warnings"]))
        self.assertEqual(self.rec("2017479")["decision_applied"]["decision"], "retain_eligibility")
        self.assertEqual(self.load("reconciliation.json")["status"], "ok")
        self.assertEqual(m["sideout"], json.loads(self.base["matches/2017479.json"])["sideout"])

    def test_decision_with_stale_hash_stays_pending(self):
        self.conflict_2017479(); self.decide("retain_eligibility", sha="0"*64)
        self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["decision_stale", "overlay_conflict"])
        self.assertEqual(self.rec("2017479")["state"], "pending_review")
        self.assertTrue((self.out/"quarantine"/"2017479.json").exists())

    def test_invalid_decisions_are_rejected(self):
        good = dict(self.decision_body("restrict_rates"), overlay_sha256="a"*64, reason="ok")
        for bad in (dict(good, kind="other"), dict(good, decision="ignore"), dict(good, extra=1),
                    dict(good, reason=" "), dict(good, reason="x"*501), dict(good, overlay_sha256="zz"),
                    dict(good, rallies_sha256="zz"), dict(good, official_set_scores=[[25, "x"]])):
            with self.subTest(bad=bad):
                self.edit_manifest("2017479", lambda m: m.update(reconciliation_decisions=[bad]))
                self.run_build()
                r = self.rec("2017479")
                self.assertEqual((r["state"], r["reasons"]), ("invalid", ["export_invalid"]))
                self.assertTrue((self.out/"quarantine"/"2017479.json").exists())

    def test_official_match_missing(self):
        self.data["results"] = [m for m in self.data["results"] if not m["url"].rstrip("/").endswith("2017479")]
        res = self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["official_missing"])
        self.assertEqual(self.rec("2017479")["state"], "pending_review")
        self.assertEqual(res["status"], "attention")
        self.assertEqual(self.load("quarantine/2017479.json")["last_known_good"], json.loads(self.base["matches/2017479.json"]))
        self.assertFalse((self.out/"matches"/"2017479.json").exists())
        self.assertOthersIdentical({"2017479"})

    def test_overlay_identity_mismatch(self):
        def f(g): g["home"]["name"], g["guest"]["name"] = g["guest"]["name"], g["home"]["name"]
        self.edit_overlay(16, f)
        self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["overlay_identity_mismatch"])
        self.assertTrue((self.out/"quarantine"/"2017479.json").exists())
        self.assertEqual(self.load("reconciliation.json")["status"], "attention")

    def test_malformed_export_of_published_match_is_invalid_and_quarantined(self):
        obs = next((self.dir/"matches").glob("*/2017651/observations.json"))
        obs.write_text("[ ]\n")
        res = self.run_build()
        r = self.rec("2017651")
        self.assertEqual((r["state"], r["reasons"]), ("invalid", ["export_invalid"]))
        self.assertIn("hash mismatch", r["detail"])
        self.assertEqual(self.load("quarantine/2017651.json")["last_known_good"], json.loads(self.base["matches/2017651.json"]))
        self.assertFalse((self.out/"matches"/"2017651.json").exists())
        self.assertEqual(res["blocking"], ["2017651:export_invalid"])
        self.assertOthersIdentical({"2017651"})

    def test_removed_export_is_quarantined(self):
        shutil.rmtree(next((self.dir/"matches").glob("*/2017651")))
        res = self.run_build()
        r = self.rec("2017651")
        self.assertEqual((r["state"], r["reasons"]), ("invalid", ["export_removed"]))
        self.assertEqual(self.load("quarantine/2017651.json")["last_known_good"], json.loads(self.base["matches/2017651.json"]))
        self.assertFalse((self.out/"matches"/"2017651.json").exists())
        self.assertEqual(res["status"], "attention")

    def test_decision_does_not_survive_rally_or_official_change(self):
        self.conflict_2017479()
        self.decide("retain_eligibility", rallies_sha256="1"*64)
        self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["overlay_conflict"])
        self.decide("retain_eligibility", official_set_scores=[[25, 1]])
        self.run_build()
        self.assertEqual(self.rec("2017479")["state"], "pending_review")
        self.decide("retain_eligibility")
        self.run_build()
        self.assertEqual(self.rec("2017479")["state"], "verified")

    def test_overlay_file_missing_is_pending_not_verified(self):
        self.conflict_2017479(); self.decide("restrict_rates")
        self.run_build()
        self.assertFalse(self.load("matches/2017479.json")["analytical_eligibility"]["season_rate_aggregation"])
        self.overlay_file(16).unlink()
        res = self.run_build()
        r = self.rec("2017479")
        self.assertEqual((r["state"], r["reasons"], r["overlay_sha256"]), ("pending_review", ["overlay_missing"], None))
        self.assertTrue((self.out/"quarantine"/"2017479.json").exists())
        self.assertFalse((self.out/"matches"/"2017479.json").exists())
        self.assertEqual(res["status"], "attention")

    def test_other_overlay_missing_also_pending(self):
        self.overlay_file(15).unlink()
        self.run_build()
        self.assertEqual(self.rec("2017651")["reasons"], ["overlay_missing"])

    def test_malformed_manifest_values_are_not_copied_into_outputs(self):
        marker = "SECRET-MARKER-XYZ"
        def f(m):
            m["official_set_scores"] = {"note": marker}
            m["overlay_game_id"] = marker
        self.edit_manifest("2017479", f)
        self.run_build()
        r = self.rec("2017479")
        self.assertEqual(r["state"], "pending_review")
        self.assertIsNone(r["approved_official_set_scores"])
        self.assertIsNone(r["overlay_game_id"])
        self.assertIn("approved_scores_malformed", r["input_flags"])
        for rel, raw in self.snapshot().items():
            if rel != "matches/2017651.json": self.assertNotIn(marker.encode(), raw, rel)

    def test_detail_never_embeds_csv_or_manifest_content(self):
        marker = "LEAK-MARKER-ABC"
        csv_path = next((self.dir/"matches").glob("*/2017651/rallies.csv"))
        lines = csv_path.read_text(encoding="utf-8").split("\n")
        cells = lines[1].split(","); cells[0] = marker; lines[1] = ",".join(cells)
        csv_path.write_text("\n".join(lines), encoding="utf-8")
        self.edit_manifest("2017651", lambda m: m["sha256"].update({"rallies.csv": hashlib.sha256(csv_path.read_bytes()).hexdigest()}))
        self.run_build()
        r = self.rec("2017651")
        self.assertEqual(r["state"], "invalid")
        self.assertEqual(r["detail"], "Malformed export (ValueError)")
        for raw in self.snapshot().values(): self.assertNotIn(marker.encode(), raw)

    def test_unreadable_quarantine_is_set_aside_not_lost(self):
        self.correct_official("2017464")
        self.run_build()
        q = self.out/"quarantine"/"2017464.json"
        q.write_text("{not json", encoding="utf-8")
        prev = (self.out/"matches"/"2017651.json").read_bytes()
        self.data = json.loads((FIXTURE/"normalized.json").read_text(encoding="utf-8"))
        # Fresh fault on a match that has a current output but a corrupt quarantine file.
        (self.out/"matches"/"2017464.json").write_bytes(self.base["matches/2017464.json"])
        self.correct_official("2017464")
        self.run_build()
        self.assertEqual((self.out/"quarantine"/"2017464.unreadable.json").read_text(encoding="utf-8"), "{not json")
        qq = self.load("quarantine/2017464.json")
        self.assertEqual(qq["last_known_good_sha256"], hashlib.sha256(self.base["matches/2017464.json"]).hexdigest())
        self.assertFalse((self.out/"matches"/"2017464.json").exists())
        self.assertEqual((self.out/"matches"/"2017651.json").read_bytes(), prev)

    def test_unreadable_quarantine_blocks_when_aside_taken(self):
        self.correct_official("2017464")
        (self.out/"quarantine").mkdir()
        (self.out/"quarantine"/"2017464.json").write_text("{bad", encoding="utf-8")
        (self.out/"quarantine"/"2017464.unreadable.json").write_text("older", encoding="utf-8")
        res = self.run_build()
        self.assertTrue((self.out/"matches"/"2017464.json").exists())
        self.assertEqual((self.out/"quarantine"/"2017464.json").read_text(encoding="utf-8"), "{bad")
        self.assertIn("2017464:quarantine_unreadable", res["blocking"])
        self.assertEqual(res["status"], "attention")

    def test_malformed_official_rows_do_not_crash_build(self):
        self.data["results"].append({"url": "https://api.nevobo.nl/permalink/wedstrijd/999", "home": TEAM_NAME})
        self.data["results"].append({"home": TEAM_NAME, "away": "x"})
        self.data["results"].append("garbage")
        for m in self.data["results"]:
            if isinstance(m, dict) and m.get("url", "").endswith("2017479"): del m["set_scores"]
        res = self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["official_missing"])
        self.assertEqual(res["status"], "attention")
        self.assertTrue(self.load("reconciliation.json")["warnings"])
        self.assertEqual(self.rec("2017651")["state"], "verified")

    def test_official_results_missing_entirely(self):
        self.data = {}
        res = self.run_build()
        self.assertEqual(res["status"], "attention")
        self.assertEqual({r["reasons"][0] for r in self.load("reconciliation.json")["matches"]}, {"official_missing"})
        self.assertEqual(len(list((self.out/"quarantine").glob("*.json"))), 4)

    def test_official_record_hash_recorded(self):
        row = self.official("2017479")
        want = hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(self.rec("2017479")["official_record_sha256"], want)
        self.assertEqual(self.load("matches/2017479.json")["inputs"]["official_record_sha256"], want)

    def test_overlay_only_update_cannot_lift_a_prior_decision(self):
        original = self.overlay_file(16).read_bytes()
        self.conflict_2017479(); self.decide("restrict_rates")
        self.run_build()
        restricted = (self.out/"matches"/"2017479.json").read_bytes()
        self.assertEqual(self.rec("2017479")["state"], "verified")
        self.overlay_file(16).write_bytes(original)  # overlay now agrees again
        res = self.run_build()
        r = self.rec("2017479")
        self.assertEqual((r["state"], r["reasons"]), ("pending_review", ["decision_stale"]))
        self.assertEqual(res["blocking"], ["2017479:decision_stale"])
        q = self.load("quarantine/2017479.json")
        self.assertEqual(q["last_known_good_sha256"], hashlib.sha256(restricted).hexdigest())
        self.assertFalse((self.out/"matches"/"2017479.json").exists())

    def test_malformed_overlay_scores_are_pending(self):
        for bad in ([[25.0, 20.0]], [[False, False]], [["25", "20"]], [[25, 20, 1]]):
            with self.subTest(bad=bad):
                def f(g): g["sets"][0]["score"] = bad[0]
                self.edit_overlay(16, f)
                self.run_build()
                self.assertEqual(self.rec("2017479")["state"], "pending_review")
                self.assertEqual(self.rec("2017479")["reasons"], ["overlay_malformed"])
                self.overlay_file(16).write_bytes((FIXTURE/"overlay"/"game-16.json").read_bytes())
                self.run_build()
                self.assertEqual(self.snapshot(), self.base)

    def run_cli(self, *extra, data=None):
        if data is None:
            data = self.dir/"data.json"
            data.write_text(json.dumps(self.data))
        cmd = [sys.executable, str(REPO/"scripts"/"analyze_recordings.py"), "--data", str(data),
               "--overlay", str(self.dir/"overlay")] + list(extra)
        return subprocess.run(cmd, capture_output=True, text=True)

    def test_check_mode_never_presents_pending_match_as_verified(self):
        folder = next((self.dir/"matches").glob("*/2017479"))
        ok = self.run_cli("--check", str(folder))
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(json.loads(ok.stdout)["reconciliation"], {"reasons": [], "state": "verified"})
        self.conflict_2017479()
        bad = self.run_cli("--check", str(folder))
        self.assertEqual(bad.returncode, 3)
        out = json.loads(bad.stdout)
        self.assertEqual(out["reconciliation"], {"reasons": ["overlay_conflict"], "state": "pending_review"})
        self.assertIs(out["effective_rate_eligibility"], False)
        self.assertIsNone(out["sideout"])
        self.assertIn("sideout", out["observed_subset_rates"])
        self.assertEqual(out["rate_scope"], "restricted_sample")
        self.overlay_file(16).unlink()
        gone = self.run_cli("--check", str(folder))
        self.assertEqual(gone.returncode, 3)
        self.assertEqual(json.loads(gone.stdout)["reconciliation"]["reasons"], ["overlay_missing"])

    def test_decision_reason_text_stays_out_of_outputs(self):
        marker = "REASON-TEXT-MARKER"
        self.conflict_2017479(); self.decide("restrict_rates", reason=marker)
        self.run_build()
        applied = self.rec("2017479")["decision_applied"]
        self.assertEqual(set(applied), {"decision", "overlay_sha256", "reason_sha256"})
        self.assertEqual(applied["reason_sha256"], hashlib.sha256(marker.encode()).hexdigest())
        for rel, raw in self.snapshot().items(): self.assertNotIn(marker.encode(), raw, rel)

    def test_unreadable_quarantine_keeps_match_held_until_resolved(self):
        self.correct_official("2017464")
        self.run_build()
        (self.out/"quarantine"/"2017464.json").write_text("{bad", encoding="utf-8")
        res = self.run_build()
        self.assertTrue((self.out/"quarantine"/"2017464.unreadable.json").exists())
        self.assertIn("2017464:quarantine_unreadable", res["blocking"])
        # Even after the official data is corrected back, the match stays held while the aside file exists.
        self.data = json.loads((FIXTURE/"normalized.json").read_text(encoding="utf-8"))
        res = self.run_build()
        r = self.rec("2017464")
        self.assertEqual((r["state"], r["reasons"]), ("invalid", ["quarantine_unreadable"]))
        self.assertEqual(res["status"], "attention")
        self.assertNotIn("2017464", [m["match_id"] for m in self.load("current.json")["matches"]])
        # A human removes the aside file: the match verifies again.
        (self.out/"quarantine"/"2017464.unreadable.json").unlink()
        self.run_build()
        self.assertEqual(self.rec("2017464")["state"], "verified")

    def test_aside_name_taken_excludes_match_from_outputs(self):
        (self.out/"quarantine").mkdir()
        (self.out/"quarantine"/"2017464.json").write_text("{bad", encoding="utf-8")
        (self.out/"quarantine"/"2017464.unreadable.json").write_text("older", encoding="utf-8")
        res = self.run_build()
        r = self.rec("2017464")
        self.assertEqual((r["state"], r["reasons"]), ("invalid", ["quarantine_unreadable"]))
        self.assertNotIn("2017464", [m["match_id"] for m in self.load("current.json")["matches"]])
        self.assertNotIn("2017464", self.load("current.json")["season_metrics"]["2026-27"]["excluded_match_ids"])
        self.assertEqual((self.out/"quarantine"/"2017464.json").read_text(encoding="utf-8"), "{bad")
        self.assertEqual((self.out/"matches"/"2017464.json").read_bytes(), self.base["matches/2017464.json"])
        self.assertEqual(res["status"], "attention")

    def test_unreadable_feed_still_publishes_status(self):
        for content in (None, "{not json", "[]"):
            with self.subTest(content=content):
                data = self.dir/"bad.json"
                if content is None:
                    data.unlink(missing_ok=True)
                else:
                    data.write_text(content)
                res = self.run_cli("--root", str(self.dir/"matches"), "--out", str(self.out), data=data)
                self.assertEqual(res.returncode, 1)
                self.assertIn("RECONCILIATION_CHECK", res.stdout)
                rec = self.load("reconciliation.json")
                self.assertEqual(rec["status"], "attention")
                self.assertIn("feed_unreadable", rec["blocking"])
                self.assertEqual({m["reasons"][0] for m in rec["matches"]}, {"official_missing"})
                self.assertEqual(len(list((self.out/"quarantine").glob("*.json"))), 4)
                # Restore for the next sub-case.
                (self.dir/"data.json").write_text(json.dumps(self.data))
                good = self.run_cli("--root", str(self.dir/"matches"), "--out", str(self.out))
                self.assertEqual(good.returncode, 0)
                self.assertEqual(self.snapshot(), self.base)

    def test_scoreless_feed_rows_are_skipped_and_counted(self):
        for m in self.data["results"]:
            if m["url"].endswith("2017651"): m["set_scores"] = []
        self.data["results"].append({"url": "https://api.nevobo.nl/permalink/wedstrijd/42", "home": TEAM_NAME,
                                     "away": "x", "date": "2026-12-01T20:00:00+01:00"})
        self.run_build()
        listed = [m["match_id"] for m in self.load("coverage.json")["matches"]]
        self.assertNotIn("2017651", listed)
        self.assertNotIn("42", listed)
        self.assertEqual(self.load("reconciliation.json")["warnings"], ["official_rows_malformed: 2"])
        self.assertEqual(self.rec("2017651")["reasons"], ["official_missing"])

    def test_unaffected_matches_and_restricted_states_stay_identical(self):
        self.conflict_2017479()
        self.run_build()
        now = self.snapshot()
        for mid in ("2017335", "2017464", "2017651"):
            self.assertEqual(now[f"matches/{mid}.json"], self.base[f"matches/{mid}.json"])
            self.assertEqual(self.rec(mid)["state"], "verified")

if __name__=="__main__": unittest.main()
