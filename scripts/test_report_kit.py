import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_kit import Doc, bi, i18n_attrs, i18n_text, add_flow_chart, add_flow_overview, bar_rows, bar_rows_md, flow_chart_md, phase_tag, esc, flow_chart, frac, md_from_html, md_inline, pct, phase_legend, rate, ratio_txt, stack_row  # noqa: E402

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
        out = flow_chart("f2", synthetic_set(), XSS, title=XSS, caption=XSS, highlights=[{"from": 1, "to": 2, "label": XSS}], home_label=XSS)
        self.assertNotIn("<script>alert", out.split('<script type="application/json">')[0])
        payload = out.split('<script type="application/json">')[1].split("</script>")[0]
        self.assertNotIn("<", payload)
        self.assertEqual(out.count("<script"), 1)


def svg_of(out):
    return ET.fromstring(out[out.index("<svg"):out.index("</svg>") + 6])


def strip_ns(root):
    for e in root.iter():
        e.tag = e.tag.split("}")[-1]
    return root


def sset(rallies, expected, gaps=()):
    tl = []
    sc = [0, 0]
    for n in rallies:
        b = list(sc)
        sc[0 if n % 2 else 1] += 1
        tl.append(rally(n, b, list(sc)))
    return {"score_timeline": tl, "logged_rallies": len(tl), "missing_rallies": expected - len(tl), "gaps": [list(g) for g in gaps]}


class FlowGapTests(unittest.TestCase):
    def lines(self, out):
        root = strip_ns(svg_of(out))
        return [[tuple(map(float, pt.split(","))) for pt in pl.get("points").split()] for pl in root.iter("polyline")]

    def x_of(self, n, n_max):
        return 40 + (680 - 40 - 56) * n / n_max

    def test_trailing_gap_not_bridged(self):
        out = flow_chart("g1", sset([1, 2, 3, 4], 10, gaps=[(5, 10)]), "Away")
        lines = self.lines(out)
        self.assertEqual(len(lines), 1)
        self.assertLessEqual(max(x for x, _ in lines[0]), self.x_of(4, 10) + 0.1)
        root = strip_ns(svg_of(out))
        label = [t for t in root.iter("text") if t.text and "–" in t.text and t.text[0].isdigit()]
        # last observed score is labelled where it was observed, not at the end of the gap
        self.assertTrue(all(float(t.get("x")) < self.x_of(5, 10) + 8 for t in label))
        self.assertIn("not validated", out)

    def test_leading_middle_trailing_gaps(self):
        out = flow_chart("g2", sset([3, 4, 5, 8, 9], 12), "Away")  # gaps not declared: derived from missing rallies
        self.assertEqual(len(self.lines(out)), 2)
        root = strip_ns(svg_of(out))
        hatched = [r for r in root.iter("rect") if r.get("fill", "").startswith("url(#g2-h)")]
        self.assertEqual(len(hatched), 3)  # 1-2, 6-7, 10-12
        for line in self.lines(out):
            xs = [x for x, _ in line]
            for r in hatched:
                x0, w = float(r.get("x")), float(r.get("width"))
                self.assertFalse(any(x0 + 0.5 < x < x0 + w - 0.5 for x in xs))

    def test_official_end_hollow_after_trailing_gap(self):
        out = flow_chart("g3", sset([1, 2], 6, gaps=[(3, 6)]), "Away", official_end=(6, 0))
        root = strip_ns(svg_of(out))
        hollow = [c for c in root.iter("circle") if c.get("fill") == "#fff" and c.get("class") is None]
        self.assertEqual(len(hollow), 1)
        self.assertEqual(len(self.lines(out)), 1)
        self.assertLess(max(x for x, _ in self.lines(out)[0]), float(hollow[0].get("cx")))


class FlowRangeTests(unittest.TestCase):
    def test_all_points_inside_plot(self):
        s = sset([1, 2, 3], 5, gaps=[(4, 5)])
        out = flow_chart("r1", s, "Away", official_end=(25, 3), checkpoints=[{"rally": 40, "score": [10, 30]}],
                         highlights=[{"from": 30, "to": 45, "label": "run"}])
        root = strip_ns(svg_of(out))
        for c in root.iter("circle"):
            if c.get("cx"):
                self.assertTrue(0 <= float(c.get("cx")) <= 680 - 40 + 40, c.attrib)
                self.assertTrue(40 <= float(c.get("cy")) <= 220, c.attrib)
        for r in root.iter("rect"):
            if r.get("x") and r.get("width") and r.get("fill") and r.get("fill") != "none" and r.get("y") == "40":
                self.assertLessEqual(float(r.get("x")) + float(r.get("width")), 680 - 56 + 0.1)
        self.assertEqual(len([c for c in root.iter("circle") if c.get("class") == "checkpoint"]), 1)

    def test_checkpoint_extends_axis(self):
        out = flow_chart("r2", sset([1], 1), "Away", checkpoints=[{"rally": 1, "score": [0, 9]}])
        root = strip_ns(svg_of(out))
        cp = [c for c in root.iter("circle") if c.get("class") == "checkpoint"][0]
        self.assertTrue(40 < float(cp.get("cy")) < 220)
        self.assertIn("-10", [t.text for t in root.iter("text")])


class FlowEscapeAndConfidenceTests(unittest.TestCase):
    def test_caption_sub_title_escaped_everywhere(self):
        out = flow_chart("e1", synthetic_set(), XSS, title=XSS, sub=XSS, caption=XSS, home_label=XSS, highlights=[{"from": 1, "to": 2, "label": XSS}])
        self.assertNotIn("<script>alert", out.split('<script type="application/json">')[0])
        self.assertIn("<figcaption>&lt;script&gt;alert(1)&lt;/script&gt;&quot;", out)
        self.assertEqual(out.count("<script"), 1)
        svg_of(out)  # still well-formed XML
        for bad in ('x" onload="a', "a b", "1x", ""):
            with self.assertRaises(ValueError):
                flow_chart(bad, synthetic_set(), "Away")

    def test_confidence_rendered(self):
        s = synthetic_set()
        s["score_timeline"][3]["phase_confidence"] = "low"
        out = flow_chart("c1", s, "Away")
        self.assertIn("decided in serve (low confidence)", out)
        self.assertEqual(phase_tag({"review_status": "reviewed", "phase": "serve"}), "reviewed: decided in serve (confidence unknown)")
        self.assertEqual(phase_tag({"review_status": "reviewed", "phase": "unknown", "phase_confidence": "high"}), "reviewed: phase not identified")
        self.assertEqual(phase_tag({"review_status": "unreviewed", "phase": "serve"}), "")
        md = flow_chart_md(s, "Away")
        self.assertIn("low confidence", md)


class ParityAndLayoutTests(unittest.TestCase):
    def test_chart_markdown_has_data(self):
        d = Doc("T")
        d.section("a", "1 · A", "A")
        add_flow_chart(d, "p1", synthetic_set(), "Away", title="Set 1", caption="Cap", official_end=(25, 20))
        d.bars([("Home", 0.5, "<b>5/10</b>", "")])
        d.stack("Seq", [("serve", 2), ("unknown", 1)])
        md = d.markdown()
        for frag in ("**Set 1**", "| 1 | 0–0 | 1–0 |", "| 7 | 3–5 | 4–5 |", "Not validated rallies (gap, not connected): 4–6", "Official final score: 25–20", "_Cap_", "- Home: **5/10**", "Serve 2, Not identified 1"):
            self.assertIn(frag, md)
        self.assertNotIn("<", md)

    def test_add_requires_markdown(self):
        with self.assertRaises(TypeError):
            Doc("T").add("<p>x</p>", None)
        Doc("T").add("<hr>", "")

    def test_md_bar_rows_reference(self):
        self.assertIn("Reference line at 0.25", bar_rows_md([("a", 0.1, "10%", "")], ref=0.25))

    def test_text_at_least_12px_at_rendered_scale(self):
        out = flow_chart("t1", synthetic_set(), "Away", official_end=(25, 20), highlights=[{"from": 1, "to": 2, "label": "x"}])
        for t in strip_ns(svg_of(out)).iter("text"):
            self.assertGreaterEqual(float(t.get("font-size")), 12)
        from report_kit import CSS
        m = re.search(r"\.chartscroll \.flow-svg\{min-width:(\d+)px\}", CSS)
        self.assertGreaterEqual(int(m.group(1)), 680)  # viewBox width: scale >= 1

    def test_custom_section_markup_and_ids(self):
        d = Doc("T")
        d.hero("E", "H", "L")
        d.add('<section class="custom"><p>mine</p></section>', "mine\n")
        d.section("one", "1 · One", "One")
        d.add("<section><p>inside</p></section>", "inside\n")
        d.section("two", "2 · Two", "Two")
        html = d.render()
        self.assertEqual(html.count("<section"), html.count("</section>"))
        self.assertLess(html.index('class="custom"'), html.index('<nav class="toc'))
        self.assertLess(html.index('<nav class="toc'), html.index('id="one"'))
        self.assertLess(html.index('id="one"'), html.index('id="two"'))
        ET.fromstring("<r>" + html[html.index("<main"):html.index("</main>") + 7] + "</r>")
        for bad in ("one", "bad id", "x\"y"):
            with self.assertRaises(ValueError):
                d.section(bad, "e", "t")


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
        add_flow_chart(d, "f3", synthetic_set(), "Away")
        html = d.render()
        self.assertNotRegex(html, r'(?i)\b(src|srcset)\s*=')
        self.assertNotRegex(html, r'(?i)<link\b')
        self.assertNotRegex(html, r'(?i)@import|url\(\s*["\']?https?:|//cdn')
        self.assertNotRegex(html, r'(?i)(fetch|XMLHttpRequest|import)\(')
        self.assertEqual(re.findall(r'https?://', html), [])


class BilingualTests(unittest.TestCase):
    def build(self):
        d = Doc("Bilingual", bilingual=True)
        d.hero("Eyebrow", "Report", "Lede")
        d.bi_section("s1", ("1 · Flow", "1 · Ход"), ("Flow", "Ход игры"), ("Kick", "Подсказка"))
        d.add_bilingual("<p>Hello</p>", "<p>Привет</p>", "Hello", "Привет")
        d.add(f'<p>{i18n_text("Won", "Выиграно")} {bi("points", "очков")}</p>', "Won")
        d.add(f'<svg {i18n_attrs("Chart", "График")}></svg>', "chart")
        return d

    def test_page_defaults_to_russian_with_marker_toggle_and_script(self):
        html = self.build().render()
        self.assertIn('<html lang="ru"', html)
        self.assertIn('<meta name="hs11-i18n" content="en ru">', html)
        self.assertIn('data-set-lang="en"', html)
        self.assertIn('aria-pressed=', html)
        self.assertIn("localStorage", html)
        self.assertIn("URLSearchParams(location.search)", html)
        self.assertIn("R.lang=", html)
        self.assertIn('lang="en" data-lang="en"', html)
        self.assertIn('lang="ru" data-lang="ru"', html)
        self.assertIn('data-i18n-ru="Выиграно"', html)
        self.assertIn('data-i18n-label-ru="График"', html)
        self.assertEqual(html.count("<section"), html.count("</section>"))

    def test_no_js_fallback_shows_both_languages_with_headings(self):
        html = self.build().render()
        self.assertIn(">English</p>", html)
        self.assertIn(">Русский</p>", html)
        # hiding the inactive language is scoped to html.i18n-js, which only the script adds
        self.assertIn('html.i18n-js[lang="ru"] [data-lang="en"]', html)
        self.assertIn("html:not(.i18n-js) .i18n-bar{display:none}", html)
        self.assertNotRegex(html.split("<style>")[1].split("</style>")[0].replace("html.i18n-js", ""), r'(?<![\w-])\[data-lang="en"\]\s*\{')

    def test_no_external_resources(self):
        html = self.build().render()
        self.assertNotRegex(html, r'(?i)\b(src|srcset)\s*=')
        self.assertNotRegex(html, r'(?i)<link\b|@import|(fetch|XMLHttpRequest|import)\(')
        self.assertEqual(re.findall(r'https?://', html), [])

    def test_markdown_is_sequential_bilingual(self):
        md = self.build().markdown()
        en, ru = md.split("\n---\n")
        self.assertIn("Hello", en)
        self.assertNotIn("Привет", en)
        self.assertIn("Привет", ru)
        self.assertIn("## Ход игры", ru)
        self.assertIn("## Flow", en)
        self.assertNotIn("<", md)

    def test_inline_and_shared_table_markdown_projects_languages(self):
        d = Doc("T", bilingual=True)
        d.p(bi("<b>Won</b>","<b>Выиграли</b>"))
        d.table([bi("Rotation","Расстановка")],[[i18n_text("Yes","Да")]],caption=bi("Sample","Пример"))
        en,ru=d.markdown().split("\n---\n")
        self.assertIn("**Won**",en)
        self.assertIn("**Выиграли**",ru)
        self.assertIn("| Rotation |",en)
        self.assertIn("| Расстановка |",ru)
        self.assertIn("| Yes |",en)
        self.assertIn("| Да |",ru)
        self.assertNotIn("Пример",en)
        self.assertNotIn("Sample",ru)

    def test_localized_shared_flow_chart(self):
        d=Doc("T",bilingual=True)
        add_flow_chart(d,"test",synthetic_set(),"Away",title="Set",
                       caption="Sample",ru={"title":"Партия","caption":"Пример","home_label":"Мы"})
        h=d.render()
        self.assertEqual(h.count('class="flow-svg"'),1)
        self.assertIn('data-i18n-label-ru="Предыдущий розыгрыш"',h)
        self.assertIn('data-i18n-ru="Партия"',h)
        en,ru=d.markdown().split("\n---\n")
        self.assertIn("| Rally |",en)
        self.assertIn("| Розыгрыш |",ru)
        self.assertNotIn("Score before",ru)
        with self.assertRaises(ValueError):
            add_flow_chart(d,"bad",synthetic_set(),"Away",title="Set")

    def test_single_language_output_unchanged(self):
        html = Doc("T").render()
        self.assertIn('<html lang="en"', html)
        self.assertNotIn("hs11-i18n", html)
        self.assertNotIn("i18n", html)
        with self.assertRaises(ValueError):
            Doc("T").add_bilingual("a", "b", "a", "b")

    def test_i18n_text_escapes(self):
        self.assertNotIn("<script>", i18n_text(XSS, XSS))


class R2FixTests(unittest.TestCase):
    def test_official_score_from_set_object_without_official_end(self):
        so = {"score_timeline": [rally(1, [0, 0], [1, 0])], "logged_rallies": 1, "missing_rallies": 44,
              "gaps": [[2, 45]], "official_score": [25, 20]}
        d = Doc("T")
        add_flow_chart(d, "of1", so, "Away")
        self.assertIn("25–20", d.render())
        self.assertEqual(len(list(strip_ns(svg_of(d.render())).iter("circle"))) >= 2, True)
        self.assertIn("Official final score: 25–20", d.markdown())

    def test_markdown_rally_table_has_serving_source(self):
        so = {"score_timeline": [{**rally(1, [0, 0], [0, 1], "them"), "serving_source": "inferred"}],
              "logged_rallies": 1, "missing_rallies": 0, "gaps": []}
        d = Doc("T")
        add_flow_chart(d, "sv1", so, "Away")
        self.assertIn("Away (inferred)", d.markdown())

    def test_escaped_literal_never_becomes_markup_in_markdown(self):
        d = Doc("T")
        d.p(esc("<em>Example</em> <script>x</script>"))
        d.table(["h"], [[esc("<script>")]])
        md = d.markdown()
        self.assertNotIn("<script", md)
        self.assertNotIn("<em", md)
        self.assertIn("&lt;script&gt;", md)
        self.assertEqual(md_inline("A &amp; B"), "A & B")

    def test_single_use_iterators_keep_data(self):
        d = Doc("T")
        d.bars(iter([("Home", 0.6, "3/5 · 60%", "")]))
        d.stack("Sequence", iter([("serve", 2)]))
        d.table(iter(["H"]), iter([iter(["cell"])]), md_rows=iter([iter(["mcell"])]))
        d.ul(iter(["u1"]))
        d.ol(iter(["o1"]))
        d.kpis(iter([("L", "V", "N")]))
        h, md = d.render(), d.markdown()
        for frag in ("3/5 · 60%", "cell", "u1", "o1", "V"):
            self.assertIn(frag, h)
        for frag in ("3/5 · 60%", "mcell", "u1", "o1", "V"):
            self.assertIn(frag, md)
        self.assertNotIn("no rallies", md)
        self.assertIn("flex:2", h)
        add_flow_chart(d, "it1", synthetic_set(), "Away", highlights=iter([{"from": 1, "to": 2, "label": "Run"}]),
                       checkpoints=iter([{"rally": 3, "score": [1, 2]}]))
        self.assertIn("Run", d.markdown())
        self.assertIn("Checkpoint at rally 3", d.markdown())
        self.assertIn("checkpoint", d.render())

    def test_heading_ids_never_collide_with_section_ids(self):
        d = Doc("T")
        d.section("scores", "e", "Scores")
        with self.assertRaises(ValueError):
            d.section("scores-h", "e", "Other")
        d2 = Doc("T")
        d2.section("scores-h", "e", "A")
        d2.section("scores", "e", "B")
        ids = re.findall(r'\bid="([^"]+)"', d2.render())
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn('aria-labelledby="scores-h2"', d2.render())


class MobilePresentationTests(unittest.TestCase):
    def test_overview_and_detail_use_reviewed_chronology_and_preserve_gaps(self):
        first = dict(synthetic_set(), set=1, official_score=[22, 25], observed_score=[19, 25])
        second = dict(synthetic_set(), set=2, official_score=[25, 20], missing_rallies=40)
        doc = Doc("Report", bilingual=True)
        add_flow_overview(doc, "overview", [first, second], ["set1", "set2"], home_label="HS11")
        out = doc.render()
        panels = re.findall(r'<svg viewBox="0 0 250 104".*?</svg>', out)
        self.assertEqual(len(panels), 2)
        for panel in panels:
            self.assertIn(">45</text>", panel)  # common rally axis
            self.assertEqual(panel.count("<polyline"), 2)
        self.assertIn('href="#set1"', out)
        self.assertIn("Reviewed final 19–25", out)
        self.assertNotIn("22–25", out)
        self.assertIn("Reviewed final score: 19–25", flow_chart_md(first, "Away"))
        detailed = flow_chart("set1", first, "Away")
        self.assertIn("4–6, 9–10", detailed)
        self.assertIn("Reviewed final score · 19–25", detailed)

    def test_scorecard_chart_has_separate_event_axis_and_video_gaps(self):
        from score_flow_insights import scorecard_set
        first = dict(synthetic_set(), set=1, official_score=[25, 20], missing_rallies=40)
        raw = {"history": "full", "score": [2, 1], "events": [
            {"type": "point", "team": "home", "score": [1, 0], "offsetMs": 1},
            {"type": "point", "team": "home", "score": [2, 0], "offsetMs": 2},
            {"type": "correction", "team": "home", "score": [1, 0], "offsetMs": 3},
            {"type": "point", "team": "guest", "score": [1, 1], "offsetMs": 4},
            {"type": "point", "team": "home", "score": [2, 1], "offsetMs": 5}]}
        first["scorecard"] = dict(scorecard_set(raw, True, [25, 20]), video_logged=5, video_expected=45)
        doc = Doc("Report", bilingual=True)
        add_flow_overview(doc, "overview", [first], ["set1"], home_label="HS11")
        add_flow_chart(doc, "set1", first, "Away")
        out = doc.render()
        self.assertIn('href="#set1-scorecard"', out)
        self.assertIn('id="set1-scorecard"', out)
        self.assertIn("Scorecard 2–1; reference 25–20; video 5/45", out)
        self.assertIn("not verified rally numbers", out)
        self.assertIn("Correction", doc.markdown())
        self.assertIn("Исправление", doc.markdown())
        self.assertIn("not validated", out)

    def test_compact_table_and_player_anchors(self):
        doc = Doc("Report", bilingual=True)
        doc.table(["Team", "MP", "Pts", "PPM"], [["HS11", 7, 16, 2.29]],
                  caption=bi("Standings", "Таблица"), compact=True, row_header=True)
        doc.players([(112, bi("Reception", "Приём"), f'<p>{bi("Sample", "Выборка")}</p>')])
        html = doc.render()
        self.assertLess(html.index('class="table-caption"'), html.index('class="tscroll fit"'))
        self.assertIn('<th scope="row">HS11</th>', html)
        self.assertIn('href="#player-112"', html)
        self.assertIn('id="player-112"', html)
        self.assertIn("### #112 · Приём", doc.markdown())
        with self.assertRaises(ValueError):
            doc.players([(112, "Repeated", "")])


if __name__ == "__main__":
    unittest.main()
