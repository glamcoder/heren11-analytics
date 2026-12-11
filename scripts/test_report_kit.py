import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_kit import Doc, bar_rows, esc, flow_chart, frac, md_from_html, md_inline, pct, phase_legend, rate, ratio_txt, stack_row  # noqa: E402

XSS = '<script>alert(1)</script>"\'&'


def rally(n, before, after, serving="us"):
    return {"rally": n, "before": before, "after": after, "serving": serving, "serving_source": "overlay"}


def synthetic_set():
    tl = [rally(1, [0, 0], [1, 0]), rally(2, [1, 0], [1, 1], "them"), rally(3, [1, 1], [1, 2]),
          rally(7, [3, 5], [4, 5]), rally(8, [4, 5], [5, 5], "them")]
    tl[3]["review_status"] = "reviewed"
    tl[3]["phase"] = "serve"
    return {"score_timeline": tl, "logged_rallies": 5, "missing_rallies": 5, "gaps": [[4, 6]]}


class FormatTests(unittest.TestCase):
    def test_escape_neutralises_markup(self):
        out = esc(XSS)
        self.assertNotIn("<", out)
        self.assertNotIn('"', out)
        self.assertNotIn("'", out)
        self.assertIn("&lt;script&gt;", out)

    def test_pct_frac_edge_cases(self):
        self.assertEqual(pct(0, 0), "—")
        self.assertEqual(pct(1, 3), "33.3%")
        self.assertEqual(pct(1, 3, 0), "33%")
        self.assertEqual(frac(0, 0), "0/0")
        self.assertEqual(frac(2, 4), "2/4 · 50.0%")
        self.assertEqual(ratio_txt({"won": 1, "attempts": 4}), "1/4 · 25.0%")
        self.assertIsNone(rate({"won": 0, "attempts": 0}))
        self.assertEqual(rate({"won": 1, "attempts": 4}), 0.25)

    def test_inline_markdown(self):
        self.assertEqual(md_inline('<b>a</b> <i>b</i> <a href="https://x.test/">c</a><br>d &amp; e'), "**a** _b_ [c](https://x.test/) d & e")
        self.assertEqual(md_from_html("<p>one</p><p>two</p>"), "one\n\ntwo")
        self.assertEqual(md_from_html("<ul><li>a</li><li>b</li></ul>"), "- a\n- b")


class ComponentTests(unittest.TestCase):
    def test_bar_rows(self):
        out = bar_rows([("Home", 0.5, "50%", ""), ("Away", None, "n/a", "them gap")], ref=0.25)
        self.assertIn("width:50.0%", out)
        self.assertIn("width:0.0%", out)
        self.assertIn('class="brow gap"', out)
        self.assertIn('style="left:25.0%"', out)

    def test_stack_row_and_legend(self):
        out = stack_row('A "x"', [("serve", 2), ("reception", 0), ("unknown", 1)], note="n")
        self.assertIn("Serve 2, Not identified 1", out)
        self.assertNotIn("Reception", out)
        self.assertIn("First attack", phase_legend(["first_attack"]))

    def test_flow_chart_valid_svg_with_gap(self):
        out = flow_chart("f1", synthetic_set(), "Away", title="Set 1", official_end=(25, 20), home_label="Home")
        svg = out[out.index("<svg"):out.index("</svg>") + 6]
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("url(#f1-h)", svg)
        self.assertIn("not validated", out)
        self.assertIn("Home ahead", out)
        self.assertIn("Away ahead", out)
        self.assertIn("25–20", out)
        self.assertEqual(len(re.findall(r"<polyline", svg)), 2)  # gap splits the line into two segments

    def test_flow_chart_escapes_labels(self):
        out = flow_chart("f2", synthetic_set(), XSS, title=XSS, caption=esc(XSS), highlights=[{"from": 1, "to": 2, "label": XSS}], home_label=XSS)
        self.assertNotIn("<script>alert", out.split('<script type="application/json">')[0])
        payload = out.split('<script type="application/json">')[1].split("</script>")[0]
        self.assertNotIn("<", payload)
        self.assertEqual(out.count("<script"), 1)


class DocTests(unittest.TestCase):
    def build(self):
        d = Doc(XSS)
        d.hero("Eyebrow", "Report", "Lede <b>text</b>")
        d.section("s1", "1 · Intro", "Intro", "Kicker")
        d.p("Hello <b>world</b>")
        d.kpis([("Label", "1", "note")])
        d.cards([("Tag", "Title", "Body")])
        d.callout("Heads up", "Careful")
        d.table(["A", "B"], [["1", "2"]], caption="Cap")
        d.ol(["x", "y"])
        d.ul(["z"])
        d.details("More", "<p>inner</p>", "inner")
        d.figure(bar_rows([("Home", 0.5, "50%", "")]), "(bars)", title="Fig")
        return d

    def test_full_page_html(self):
        html = self.build().render()
        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertTrue(html.rstrip().endswith("</html>"))
        self.assertIn("<title>&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn('<meta name="hs11-layout" content="responsive">', html)
        self.assertIn('<nav class="toc noprint"', html)
        self.assertIn('href="#s1"', html)
        self.assertEqual(html.count("<section"), html.count("</section>"))

    def test_matching_markdown(self):
        md = self.build().markdown()
        for frag in ("# Report", "## Intro", "Hello **world**", "- **Label:** 1 — note", "| A | B |", "1. x", "- z", "**More**", "**Fig**"):
            self.assertIn(frag, md)
        self.assertNotIn("<", md)
        self.assertTrue(md.endswith("\n"))

    def test_empty_doc_renders(self):
        self.assertIn("<main", Doc("T").render())

    def test_no_external_resources(self):
        d = self.build()
        d.add(flow_chart("f3", synthetic_set(), "Away"))
        html = d.render()
        self.assertNotRegex(html, r'(?i)\b(src|srcset)\s*=')
        self.assertNotRegex(html, r'(?i)<link\b')
        self.assertNotRegex(html, r'(?i)@import|url\(\s*["\']?https?:|//cdn')
        self.assertNotRegex(html, r'(?i)(fetch|XMLHttpRequest|import)\(')
        self.assertEqual(re.findall(r'https?://', html), [])


if __name__ == "__main__":
    unittest.main()
