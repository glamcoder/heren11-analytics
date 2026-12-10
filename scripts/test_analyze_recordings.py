import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from analyze_recordings import FIELDS, validate_match, build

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

if __name__=="__main__": unittest.main()
