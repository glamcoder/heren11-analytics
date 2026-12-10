import csv
import hashlib
import json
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

    def test_v12_conflicting_overlay_overrides_eligibility(self):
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
        self.assertFalse(r["analytical_eligibility"]["season_rate_aggregation"])
        self.assertIsNone(r["breakpoint"])

    def test_v12_flags_are_strict(self):
        self.restrict()
        self.meta["analytical_eligibility"]["season_rate_aggregation"]="false"
        self.save_v11()
        with self.assertRaisesRegex(ValueError,"must be booleans"): self.check()

if __name__=="__main__": unittest.main()
