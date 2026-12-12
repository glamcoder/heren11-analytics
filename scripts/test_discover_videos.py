import tempfile
import unittest
from pathlib import Path
from discover_videos import parse_name, candidates, discover

BASE = "20261211-Croonenburg HS 2-vs-Spaarnestad HS 11"
ROW = {"home":"Croonenburg HS 2","away":"Spaarnestad HS 11",
       "date":"2026-12-11T21:15:00+01:00",
       "url":"https://api.nevobo.nl/permalink/wedstrijd/2017564"}


class VideoDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = {"results":[ROW], "hs11_results":[ROW.copy()]}

    def file(self, suffix="", base=BASE, directory=None):
        p = (directory or self.root) / (base + suffix + ".mp4")
        p.touch()
        return p

    def test_single_and_duplicate_feed(self):
        p = self.file()
        result = discover(self.data, self.root, [p])
        self.assertEqual(result["match_id"], "2017564")
        self.assertEqual(result["videos"], [{"path":str(p),"suggested_video_id":"part1"}])
        self.assertEqual(result["identity_status"], "candidate_requires_footage_verification")

    def test_multipart_discovery_numeric_order(self):
        for i in reversed(range(1, 11)):
            self.file(f"-part-{i}")
        result = discover(self.data, self.root, [self.root / (BASE+"-part-2.mp4")])
        self.assertEqual([x["suggested_video_id"] for x in result["videos"]],
                         [f"part{i}" for i in range(1, 11)])

    def test_match_id_recursive_archive(self):
        folder = self.root / "season"
        folder.mkdir()
        p = self.file(directory=folder)
        self.assertEqual(discover(self.data, self.root, match_id="2017564")["videos"][0]["path"],str(p))

    def test_missing_and_mixed_parts(self):
        self.file("-part-2")
        with self.assertRaisesRegex(ValueError,"missing"): discover(self.data,self.root)
        self.file()
        with self.assertRaisesRegex(ValueError,"mixed"): discover(self.data,self.root)

    def test_duplicate_parts(self):
        sub = self.root / "other"
        sub.mkdir()
        self.file("-part-1")
        self.file("-part-1",directory=sub)
        with self.assertRaisesRegex(ValueError,"duplicate"): discover(self.data,self.root)

    def test_wrong_date_or_orientation(self):
        for base in ("20261204-Croonenburg HS 2-vs-Spaarnestad HS 11",
                     "20261211-Spaarnestad HS 11-vs-Croonenburg HS 2"):
            with self.assertRaisesRegex(ValueError,"official match"):
                discover(self.data,self.root,[self.file(base=base)])

    def test_ambiguous_official_match(self):
        p = self.file()
        self.data["results"].append(dict(ROW,url=ROW["url"]+"9"))
        with self.assertRaisesRegex(ValueError,"one official match"):
            discover(self.data,self.root,[p])
        self.assertEqual(discover(self.data,self.root,[p],match_id="2017564")["match_id"],"2017564")

    def test_invalid_filenames(self):
        for name in ("20260230-A-vs-B.mp4","20261211-A-vs-B-part-0.mp4",
                     "20261211-A-vs-B-part-01.mp4","20261211-A-vs-B-part-x.mp4",
                     "20261211-A-vs-B-vs-C.mp4","match.mp4"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                parse_name(name)

    def test_amsterdam_game_date_and_punctuation(self):
        row = dict(ROW,home="VVM'63 HS 1",date="2026-12-10T23:30:00+00:00")
        key,_ = parse_name("20261211-VVM'63 HS 1-vs-Spaarnestad HS 11.mp4")
        self.assertEqual(candidates({"results":[row]},key),["2017564"])

    def test_multiple_matches_requires_selection(self):
        self.file()
        self.file(base="20261204-Croonenburg HS 2-vs-Spaarnestad HS 11")
        self.data["results"].append(dict(ROW,date="2026-12-04T21:15:00+01:00",url=ROW["url"]+"8"))
        with self.assertRaisesRegex(ValueError,"select one match"):
            discover(self.data,self.root)


if __name__ == "__main__":
    unittest.main()
