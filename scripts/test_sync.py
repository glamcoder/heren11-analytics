import unittest
import tempfile
from pathlib import Path
from sync import write_json, rss_semantic

class SyncTests(unittest.TestCase):
    def test_json_noop(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"data.json"
            self.assertTrue(write_json(p, {"b":2,"a":[1,2]}))
            before = p.read_bytes()
            self.assertFalse(write_json(p, {"a":[1,2],"b":2}))
            self.assertEqual(before,p.read_bytes())
            self.assertTrue(write_json(p, {"a":[2,1],"b":2}))
    def test_rss_timestamp(self):
        a = b"<rss><channel><lastBuildDate>A</lastBuildDate><item><title>1-3</title></item></channel></rss>"
        self.assertEqual(rss_semantic(a),rss_semantic(a.replace(b">A<",b">B<")))
        self.assertNotEqual(rss_semantic(a),rss_semantic(a.replace(b"1-3",b"3-1")))
