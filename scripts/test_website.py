"""The website source must know every block and widget that report schemas allow."""
import json
import re
import unittest
from pathlib import Path

import report_blocks
import report_verify

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "website/src"


def schema_names(kind, field):
    """Constants of one field, or the widget list, in a report schema."""
    block = json.loads((REPO / f"schemas/{kind}-editorial.schema.json").read_text(encoding="utf-8"))["$defs"]["Block"]
    options = [o["properties"] for o in block["oneOf"]]
    if field == "type":
        return {o["type"]["const"] for o in options}
    return next(set(o["widget"]["enum"]) for o in options if "widget" in o)


class WebsiteSourceTest(unittest.TestCase):
    def test_every_block_type_has_a_component(self):
        cases = set(re.findall(r"case '(\w+)':", (SOURCE / "components/blocks/Blocks.astro").read_text(encoding="utf-8")))
        self.assertEqual(cases, schema_names("match", "type") | schema_names("weekly", "type"))
        self.assertEqual(cases, set(report_blocks._VALID_BLOCK_TYPES))

    def test_every_match_widget_has_a_place(self):
        text = (SOURCE / "lib/review.ts").read_text(encoding="utf-8")
        listed = set(re.findall(r"'(\w+)'", re.search(r"MATCH_WIDGETS = \[(.*?)\]", text, re.S)[1]))
        self.assertEqual(listed, schema_names("match", "widget"))
        self.assertEqual(listed, set(report_verify.MATCH_WIDGETS))

    def test_every_weekly_widget_has_a_component(self):
        text = (SOURCE / "components/blocks/Widget.astro").read_text(encoding="utf-8")
        known = set(re.findall(r"'(\w+)'", re.search(r"KNOWN = \[(.*?)\]", text, re.S)[1]))
        self.assertEqual(known, schema_names("weekly", "widget"))
        for name in known:
            self.assertIn(f"widget === '{name}'", text)

    def test_unknown_blocks_and_widgets_stop_the_build(self):
        for name in ("components/blocks/Blocks.astro", "components/blocks/Widget.astro", "lib/review.ts"):
            self.assertIn("throw new Error", (SOURCE / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
