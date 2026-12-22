import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import finalize_archive as fa
import report_storage
import render_weekly
from build_site import build, collect, collect_matches
from render_match import render_match_report, validate_match_editorial
from render_weekly import render_weekly_report, validate_weekly_editorial
from report_blocks import EditorialError, MAX_DRAWER_DEPTH, render_blocks, render_inline, validate_blocks

REPO = Path(__file__).resolve().parent.parent
def archived_json(legacy_path, section):
    path = REPO / report_storage.document_path(legacy_path)
    if path.is_file():
        return json.loads(report_storage.read_document(path)[section])
    return json.loads((REPO / legacy_path / f"{section}.json").read_text(encoding="utf-8"))


W51_FIXTURE = REPO / "scripts" / "fixtures" / "weekly-editorial-2026-W51.json"
M479_FIXTURE = REPO / "scripts" / "fixtures" / "match-editorial-2017479.json"
M564_FIXTURE = REPO / "scripts" / "fixtures" / "match-editorial-2017564.json"


class ReportBlocksUnitTests(unittest.TestCase):
    def test_inline_markdown_escapes_html_and_rejects_unsafe_href(self):
        out = render_inline('Hello **<script>alert(1)</script>** & `a < b` + [Site](https://h11.glamcoder.org/)')
        self.assertIn("<strong>&lt;script&gt;alert(1)&lt;/script&gt;</strong>", out)
        self.assertIn("<code>a &lt; b</code>", out)
        self.assertIn('<a href="https://h11.glamcoder.org/">Site</a>', out)
        with self.assertRaisesRegex(EditorialError, "Unsafe href"):
            render_inline("[bad](javascript:alert(1))")

    def test_validate_blocks_enforces_bilingual_safety_and_depth(self):
        with self.assertRaisesRegex(EditorialError, "expected bilingual"):
            validate_blocks([{"type": "prose", "text": "English only"}], allowed_widgets={"rally_diff_chart"})
        with self.assertRaisesRegex(EditorialError, "unsafe"):
            validate_blocks(
                [{"type": "prose", "text": {"en": "[x](javascript:alert(1))", "ru": "[x](https://example.com)"}}],
                allowed_widgets=set(),
            )
        with self.assertRaisesRegex(EditorialError, "unsupported widget"):
            validate_blocks([{"type": "widget", "widget": "nonexistent"}], allowed_widgets={"rally_diff_chart"})

        deep = {"type": "prose", "text": {"en": "Leaf", "ru": "Лист"}}
        node = deep
        for _ in range(MAX_DRAWER_DEPTH + 1):
            node = {"type": "drawer", "summary": {"en": "S", "ru": "С"}, "blocks": [node]}
        with self.assertRaisesRegex(EditorialError, "maximum depth"):
            validate_blocks([node], allowed_widgets=set())

    def test_all_block_primitives_render_clean_semantic_html(self):
        blocks = [
            {"type": "prose", "text": {"en": "Body **text**", "ru": "Текст"}, "tone": "muted"},
            {"type": "callout", "tone": "key", "title": {"en": "Key", "ru": "Ключ"}, "body": {"en": "Takeaway", "ru": "Вывод"}},
            {"type": "priority_list", "ordered": True, "title": {"en": "Order", "ru": "Порядок"}, "items": [{"en": "First", "ru": "Первый"}]},
            {"type": "courtside_card", "items": [{"en": "Rule 1", "ru": "Правило 1"}]},
            {"type": "bar_chart", "title": {"en": "Bars", "ru": "Полосы"}, "max": 100, "rows": [{"label": "R1", "value": 60, "display": "60%", "ref": 50, "tone": "us"}]},
            {"type": "phase_stack", "title": {"en": "Phases", "ru": "Фазы"}, "rows": [{"label": "S4", "segments": [{"kind": "tr", "count": 6, "label": "6 tr"}, {"kind": "rec", "count": 2}]}]},
            {"type": "drawer", "id": "deep-box", "summary": {"en": "More", "ru": "Ещё"}, "meta": {"en": "1 item", "ru": "1 блок"}, "blocks": [{"type": "prose", "text": {"en": "Inside", "ru": "Внутри"}}]},
        ]
        validate_blocks(blocks, allowed_widgets=set())
        out = render_blocks(blocks, lambda b: "")
        for cls in ('class="muted"', 'class="callout key"', 'class="prio-list"', 'class="courtside-card"', 'class="bars"', 'class="stack"', 'id="deep-box"'):
            self.assertIn(cls, out)
        self.assertNotIn("<style", out)
        self.assertNotIn("<script", out)


    def test_youtube_video_id_parsing(self):
        from report_blocks import youtube_video_id
        self.assertEqual(youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(youtube_video_id("https://youtube.com/watch?v=dQw4w9WgXcQ&t=90s"), "dQw4w9WgXcQ")
        self.assertEqual(youtube_video_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertEqual(youtube_video_id("https://www.youtube.com/live/dQw4w9WgXcQ?feature=share"), "dQw4w9WgXcQ")
        self.assertEqual(youtube_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
        self.assertIsNone(youtube_video_id("http://www.youtube.com/watch?v=dQw4w9WgXcQ"))
        self.assertIsNone(youtube_video_id("https://vimeo.com/123456789"))
        self.assertIsNone(youtube_video_id("https://www.youtube.com/watch?v=tooshort"))
        self.assertIsNone(youtube_video_id("javascript:alert(1)"))
        self.assertIsNone(youtube_video_id(None))

    def test_video_embed_block_validates_and_renders_youtube_nocookie_iframe(self):
        block = {
            "type": "video_embed",
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "title": {"en": "Full match recording", "ru": "Полная запись матча"},
        }
        validate_blocks([block], allowed_widgets=set())
        out = render_blocks([block], lambda b: "")
        self.assertIn('class="video-embed"', out)
        self.assertIn('src="https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0"', out)
        self.assertIn('href="https://www.youtube.com/watch?v=dQw4w9WgXcQ"', out)
        self.assertIn("Watch on YouTube", out)
        self.assertIn("Смотреть на YouTube", out)
        self.assertIn('loading="lazy"', out)
        self.assertIn("allowfullscreen", out)
        self.assertNotIn("<script", out)
        self.assertNotIn("<style", out)

        # Defaults: no title needed; bilingual fallback labels render.
        out_default = render_blocks([{"type": "video_embed", "url": "https://youtu.be/dQw4w9WgXcQ"}], lambda b: "")
        self.assertIn("Видео матча", out_default)

    def test_video_embed_rejects_non_youtube_and_unsafe_urls(self):
        for bad in ("http://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://example.com/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/watch?v=short"):
            with self.assertRaisesRegex(EditorialError, "expected a public https YouTube"):
                validate_blocks([{"type": "video_embed", "url": bad}], allowed_widgets=set())
        with self.assertRaisesRegex(EditorialError, "expected bilingual"):
            validate_blocks(
                [{"type": "video_embed", "url": "https://youtu.be/dQw4w9WgXcQ", "title": "Plain string"}],
                allowed_widgets=set(),
            )

    def test_weekly_pages_reject_video_embed(self):
        from report_blocks import _WEEKLY_BLOCK_TYPES
        with self.assertRaisesRegex(EditorialError, "unsupported block type 'video_embed'"):
            validate_blocks(
                [{"type": "video_embed", "url": "https://youtu.be/dQw4w9WgXcQ"}],
                allowed_widgets=set(),
                allowed_types=_WEEKLY_BLOCK_TYPES,
            )


class WeeklyRendererIntegrationTests(unittest.TestCase):
    def test_renders_w51_fixture_from_pinned_metrics_and_bundle(self):
        editorial = json.loads(W51_FIXTURE.read_text(encoding="utf-8"))
        metrics = archived_json("reports/2026-27/2026-W51", "metrics")
        meta = archived_json("reports/2026-27/2026-W51", "metadata")
        validate_weekly_editorial(editorial, metrics)

        with tempfile.TemporaryDirectory() as tmpdir:
            wdir = Path(tmpdir) / "2026-27" / "2026-W51"
            wdir.mkdir(parents=True)
            (wdir / "editorial.json").write_text(json.dumps(editorial), encoding="utf-8")
            (wdir / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
            (wdir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            html_out = render_weekly_report(wdir, metrics, meta, data_root=REPO / "data")

        self.assertNotIn("<style", html_out)
        self.assertNotIn("<script", html_out)
        self.assertIsNone(re.search(r'<svg\b.*?(?:fill|stroke)=["\']#[0-9a-fA-F]{3,6}', html_out, re.S))
        for sid in ('id="overview"', 'id="league"', 'id="next-match"', 'id="team-performance"', 'id="opponents"', 'id="edition-history"'):
            self.assertIn(sid, html_out)
        self.assertIn('<tr class="ours"><th scope="row">7</th><td>+1</td><td>Spaarnestad HS 11</td>', html_out)
        self.assertIn('<tr class="row-opp"><th scope="row">5</th><td>0</td><td>MOVE HS 3</td>', html_out)
        self.assertIn("Croonenburg HS 2 — Spaarnestad HS 11", html_out)
        self.assertIn("The Setfighters HS 1 — vc De Where HS 4", html_out)
        self.assertIn("Spaarnestad HS 8 — Zaanstad HS 6", html_out)
        self.assertIn("85.7%", html_out)
        self.assertIn("62.5%", html_out)
        self.assertIn("+256", html_out)
        self.assertIn("-202", html_out)
        self.assertIn("25/52 · 48.1%", html_out)
        self.assertIn("scorecard 25–19; reference 25–18", html_out)
        self.assertIn("scorecard 25–21; reference 25–20", html_out)
        self.assertIn('fill="var(--chart-2)"', html_out)
        self.assertIn("9.14", html_out)

    def test_editorial_only_weekly_archive_passes_finalize_check_pr_and_build_site(self):
        wmetrics = archived_json("reports/2026-27/2026-W51", "metrics")
        # The archive is pinned to its source revision; read the league snapshot
        # from there, since nightly syncs keep rewriting the live file.
        snapshot = json.loads(subprocess.run(
            ["git", "show", f"{wmetrics['source_revision']}:data/analytics/history/2026-27/2026-W51.json"],
            cwd=REPO, capture_output=True, text=True, check=True,
        ).stdout)
        editorial = json.loads(W51_FIXTURE.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            snap_file = root / "data" / "analytics" / "history" / "2026-27" / "2026-W51.json"
            snap_file.parent.mkdir(parents=True)
            snap_file.write_text(json.dumps(snapshot), encoding="utf-8")
            bundle_src = REPO / "data" / "authoring" / "2026-27" / "2026-W51.json"
            bundle_dst = root / "data" / "authoring" / "2026-27" / "2026-W51.json"
            bundle_dst.parent.mkdir(parents=True)
            shutil.copyfile(bundle_src, bundle_dst)

            skill = root / ".claude" / "skills" / "weekly-championship-intelligence" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("# skill\n")

            def git(*args):
                r = subprocess.run(
                    ["git", "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                    cwd=root, capture_output=True, text=True, check=True,
                )
                return r.stdout.strip()

            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            base = git("rev-parse", "HEAD")

            wdir = root / "reports" / "2026-27" / "2026-W51"
            wdir.mkdir(parents=True)
            wmetrics["source_revision"] = base
            (wdir / "metrics.json").write_text(json.dumps(wmetrics), encoding="utf-8")
            (wdir / "editorial.json").write_text(json.dumps(editorial), encoding="utf-8")
            meta = {
                "week": "2026-W51",
                "edition": "original",
                "source_revision": base,
                "authoring_skill_revision": base,
                "generated_at": "2026-12-16T09:00:00Z",
                "knowledge_cutoff": wmetrics["knowledge_cutoff"],
            }
            (wdir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", "add editorial week")

            self.assertEqual(fa.check(wdir), "week")
            self.assertEqual(fa.check_pr(root, base), 0)

            collected = collect(root / "reports")
            self.assertEqual(len(collected), 1)
            self.assertIn("Croonenburg", collected[0]["lede_en"])
            self.assertIn("Croonenburg", collected[0]["lede_ru"])

            out = root / "_site_out"
            build(root / "reports", out, REPO / "site", root / "match-reviews", data_root=root / "data")
            built = (out / "reports" / "2026-27" / "2026-W51" / "report.html").read_text(encoding="utf-8")
            self.assertRegex(built, r'report-base\.css\?v=[0-9a-f]{8}')
            self.assertRegex(built, r'report-nav\.css\?v=[0-9a-f]{8}')
            self.assertRegex(built, r'report-base\.js\?v=[0-9a-f]{8}')
            self.assertIn('class="hs11-app-header noprint"', built)
            self.assertIn("Week 51 · Convert the opening phase", built)

            # Corrupting editorial.json fails check_pr cleanly
            bad = json.loads(json.dumps(editorial))
            del bad["hero"]["title"]["ru"]
            (wdir / "editorial.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(fa.FinalizeError):
                fa.check_pr(root, base)


class ReviewFixRegressionTests(unittest.TestCase):
    """Regression tests for PR #97 review findings."""

    def test_skill_sample_badge_uses_eligible_rate_numerator(self):
        from render_match import _skill_sample_badge
        skills = {
            "serve": {
                "observed_attempts": 4,
                "eligible_attempts": 3,
                "outcomes": {"in_play": 4},
                "rates": {"in_play": {"numerator": 3, "denominator": 3, "rate": 1.0}},
            },
        }
        out = _skill_sample_badge(skills)
        self.assertIn("3/3", out["en"])
        self.assertIn("3/3", out["ru"])
        self.assertNotIn("4/3", out["en"])

        # Without a deterministic rate, observed counts stay separate (no fake ratio).
        out2 = _skill_sample_badge({
            "serve": {
                "observed_attempts": 4,
                "eligible_attempts": 3,
                "outcomes": {"in_play": 4},
                "rates": {},
            },
        })
        self.assertIn("4 sv (4 in play)", out2["en"])

    def test_score_flow_overview_shares_vertical_scale_across_sets(self):
        from render_match import _widget_score_flow_overview

        def timeline(winners):
            tl = []
            us = them = 0
            for i, w in enumerate(winners, 1):
                b = [us, them]
                if w:
                    us += 1
                else:
                    them += 1
                tl.append({"rally": i, "before": b, "after": [us, them]})
            return tl

        # Set 1 stays balanced (max margin 1); set 2 opens on a 16-0 HS11 run.
        set1_winners = [i % 2 for i in range(30)]
        set2_winners = [1] * 16 + [0] * 14
        sets_ins = [
            {"set": 1, "expected": 30, "logged": 30, "official_score": [15, 15],
             "observed_score": [15, 15], "gaps": []},
            {"set": 2, "expected": 30, "logged": 30, "official_score": [30, 14],
             "observed_score": [30, 14], "gaps": []},
        ]
        raw_sets = [
            {"set": 1, "score_timeline": timeline(set1_winners)},
            {"set": 2, "score_timeline": timeline(set2_winners)},
        ]
        ctx = {
            "insights": {"sets": sets_ins},
            "metrics": {"sets": raw_sets},
        }
        out = _widget_score_flow_overview(ctx, {}, None)
        axis = [m for m in re.findall(r'font-size="12"[^>]*>([+-]\d+)</text>', out)]
        self.assertGreaterEqual(len(axis), 4)
        self.assertEqual({m.lstrip("+-") for m in axis}, {"16"}, f"panels use different scales: {axis}")

    def test_scrubber_suppresses_classifications_when_technical_observations_false(self):
        ed = json.loads(M479_FIXTURE.read_text(encoding="utf-8"))
        metrics = archived_json("match-reviews/2026-27/2017479", "metrics")
        meta = archived_json("match-reviews/2026-27/2017479", "metadata")
        self.assertTrue(metrics["analytical_eligibility"]["technical_observations"])
        with tempfile.TemporaryDirectory() as tmpdir:
            mdir = Path(tmpdir) / "2026-27" / "2017479"
            mdir.mkdir(parents=True)
            (mdir / "editorial.json").write_text(json.dumps(ed), encoding="utf-8")
            allowed = render_match_report(mdir, metrics, meta, data_root=REPO / "data", profile_path=REPO / "team-profile.md")
            self.assertIn("serve / serve_error", allowed)
            restricted = json.loads(json.dumps(metrics))
            restricted["analytical_eligibility"]["technical_observations"] = False
            out = render_match_report(mdir, restricted, meta, data_root=REPO / "data", profile_path=REPO / "team-profile.md")
        self.assertNotIn("serve / serve_error", out)
        self.assertIn("score log", out)

    def test_set_flow_scrubbers_render_note_only_sets(self):
        from render_match import _widget_set_flow_scrubbers
        # Set 1 has a trace; set 2 has neither rallies nor a scorecard, but the
        # author supplied a bilingual set note explaining the board conflict.
        tl = [{"rally": 1, "before": [0, 0], "after": [1, 0]}, {"rally": 2, "before": [1, 0], "after": [1, 1]}]
        ctx = {
            "metrics": {
                "opponent": "Test HS 2",
                "analytical_eligibility": {"technical_observations": True},
                "sets": [
                    {"set": 1, "score_timeline": tl},
                    {"set": 2, "score_timeline": []},
                ],
            },
            "insights": {
                "sets": [
                    {"set": 1, "expected": 2, "logged": 2, "gaps": []},
                    {"set": 2, "expected": 43, "logged": 0, "gaps": [], "official_score": [18, 25]},
                ],
            },
        }
        note = {"en": "Board totals unresolved; official score retained.", "ru": "Итоги табло не сверены; сохранён официальный счёт."}
        out = _widget_set_flow_scrubbers(ctx, {"set_notes": {"2": note}}, None)
        self.assertIn("Board totals unresolved", out)
        self.assertIn("Итоги табло не сверены", out)
        self.assertIn('id="set2"', out)
        self.assertIn("No retained rally trace", out)
        # Set 1 keeps its full trace with the scrubber anchor.
        self.assertIn('id="set1"', out)

    def test_weekly_scorecard_fallback_refuses_unpinned_newer_bundle(self):
        editorial = json.loads(W51_FIXTURE.read_text(encoding="utf-8"))
        metrics = archived_json("reports/2026-27/2026-W51", "metrics")
        meta = archived_json("reports/2026-27/2026-W51", "metadata")
        with tempfile.TemporaryDirectory() as tmpdir:
            wdir = Path(tmpdir) / "2026-27" / "2026-W51"
            wdir.mkdir(parents=True)
            (wdir / "editorial.json").write_text(json.dumps(editorial), encoding="utf-8")
            data_root = Path(tmpdir) / "data"
            (data_root / "authoring" / "2026-27").mkdir(parents=True)
            # Simulate a shallow checkout: git show cannot read the pinned revision.
            real_run = subprocess.run

            def fake_run(cmd, **kwargs):
                if cmd[:2] == ["git", "show"]:
                    return subprocess.CompletedProcess(cmd, 128, b"", b"shallow")
                return real_run(cmd, **kwargs)

            newer = json.loads((REPO / "data" / "authoring" / "2026-27" / "2026-W51.json").read_text(encoding="utf-8"))
            newer["knowledge_cutoff"] = "2999-01-01T00:00:00+00:00"
            (data_root / "authoring" / "2026-27" / "2026-W51.json").write_text(json.dumps(newer), encoding="utf-8")
            render_weekly.subprocess.run = fake_run
            try:
                with self.assertRaisesRegex(EditorialError, "newer than this report's pinned cutoff"):
                    render_weekly_report(wdir, metrics, meta, data_root=data_root)
            finally:
                render_weekly.subprocess.run = real_run

    def test_weekly_prefers_bundle_pinned_at_source_revision(self):
        editorial = json.loads(W51_FIXTURE.read_text(encoding="utf-8"))
        metrics = archived_json("reports/2026-27/2026-W51", "metrics")
        meta = archived_json("reports/2026-27/2026-W51", "metadata")
        with tempfile.TemporaryDirectory() as tmpdir:
            wdir = Path(tmpdir) / "2026-27" / "2026-W51"
            wdir.mkdir(parents=True)
            (wdir / "editorial.json").write_text(json.dumps(editorial), encoding="utf-8")
            data_root = Path(tmpdir) / "data"
            (data_root / "authoring" / "2026-27").mkdir(parents=True)
            # Working tree holds a drifted bundle; git show returns the pinned one.
            drifted = json.loads((REPO / "data" / "authoring" / "2026-27" / "2026-W51.json").read_text(encoding="utf-8"))
            drifted["knowledge_cutoff"] = "2999-01-01T00:00:00+00:00"
            (data_root / "authoring" / "2026-27" / "2026-W51.json").write_text(json.dumps(drifted), encoding="utf-8")
            pinned = (REPO / "data" / "authoring" / "2026-27" / "2026-W51.json").read_bytes()
            real_run = subprocess.run

            def fake_run(cmd, **kwargs):
                if cmd[:2] == ["git", "show"]:
                    return subprocess.CompletedProcess(cmd, 0, pinned, b"")
                return real_run(cmd, **kwargs)

            render_weekly.subprocess.run = fake_run
            try:
                out = render_weekly_report(wdir, metrics, meta, data_root=data_root)
            finally:
                render_weekly.subprocess.run = real_run
        self.assertIn("id=\"edition-history\"", out)


class MatchRendererIntegrationTests(unittest.TestCase):
    def test_restricted_match_rejects_rate_kpis_and_rate_widgets(self):
        restricted_metrics = archived_json("match-reviews/2026-27/2017564", "metrics")
        valid_ed = json.loads(M564_FIXTURE.read_text(encoding="utf-8"))
        validate_match_editorial(valid_ed, restricted_metrics)

        # An optional headline needs both languages.
        titled = json.loads(json.dumps(valid_ed))
        titled["hero"]["headline"] = {"en": "Reception broke in two sets", "ru": "В двух сетах развалился приём"}
        validate_match_editorial(titled, restricted_metrics)
        del titled["hero"]["headline"]["ru"]
        with self.assertRaises(EditorialError):
            validate_match_editorial(titled, restricted_metrics)

        bad_kpi = json.loads(json.dumps(valid_ed))
        bad_kpi["hero"]["kpis"][1] = {"metric": "side_out"}
        with self.assertRaisesRegex(EditorialError, "Rate-gated KPI"):
            validate_match_editorial(bad_kpi, restricted_metrics)

        bad_widget = json.loads(json.dumps(valid_ed))
        bad_widget["analysis"]["blocks"].append({
            "type": "drawer",
            "summary": {"en": "Nested", "ru": "Внутри"},
            "blocks": [{"type": "widget", "widget": "sideout_duel"}],
        })
        with self.assertRaisesRegex(EditorialError, "Rate-gated widget"):
            validate_match_editorial(bad_widget, restricted_metrics)

        bad_notes = json.loads(json.dumps(valid_ed))
        for b in bad_notes["analysis"]["blocks"]:
            if b.get("widget") == "set_flow_scrubbers":
                b["params"]["set_notes"]["1"] = "EN only"
        with self.assertRaisesRegex(EditorialError, "expected bilingual"):
            validate_match_editorial(bad_notes, restricted_metrics)

    def test_renders_eligible_match_2017479_fixture(self):
        ed = json.loads(M479_FIXTURE.read_text(encoding="utf-8"))
        metrics = archived_json("match-reviews/2026-27/2017479", "metrics")
        meta = archived_json("match-reviews/2026-27/2017479", "metadata")
        validate_match_editorial(ed, metrics)

        with tempfile.TemporaryDirectory() as tmpdir:
            mdir = Path(tmpdir) / "2026-27" / "2017479"
            mdir.mkdir(parents=True)
            (mdir / "editorial.json").write_text(json.dumps(ed), encoding="utf-8")
            out = render_match_report(mdir, metrics, meta, data_root=REPO / "data", profile_path=REPO / "team-profile.md")

        self.assertNotIn("<style", out)
        # Only JSON scrubber payloads are allowed; zero inline executable JS
        self.assertIsNone(re.search(r"<script(?![^>]*type=[\"']application/json[\"'])", out, re.I))
        self.assertIsNone(re.search(r'<svg\b.*?(?:fill|stroke)=["\']#[0-9a-fA-F]{3,6}', out, re.S))
        for sid in ('id="overview"', 'id="coaching"', 'id="players"', 'id="analysis"', 'id="edition-history"'):
            self.assertIn(sid, out)
        self.assertIn("49.0%", out)
        self.assertIn("9/26 (34.6%)", out)
        self.assertIn('data-player-filter="serve"', out)
        self.assertIn('data-flow id="set1"', out)
        self.assertIn('<script type="application/json">', out)
        self.assertIn('<clipPath id="set1-up">', out)
        self.assertIn('class="legend"', out)
        self.assertIn("Observed rally data", out)
        self.assertIn("Side-out duel &amp; set summary", out)
        self.assertIn("HS11 stayed level at 16–16", out)

    def test_pinned_roster_is_optional_and_never_uses_live_roster(self):
        ed = json.loads(M479_FIXTURE.read_text(encoding="utf-8"))
        metrics = archived_json("match-reviews/2026-27/2017479", "metrics")
        meta = archived_json("match-reviews/2026-27/2017479", "metadata")
        valid = (REPO / "data/2026-27/matches/2017479/roster.json").read_bytes()
        incompatible = json.loads(valid)
        incompatible["schema_version"] = 2
        cases = (
            ("valid", valid, True),
            ("missing", None, False),
            ("malformed JSON", b"{", False),
            ("invalid encoding", b"\xff", False),
            ("incompatible schema", json.dumps(incompatible).encode(), False),
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            folder = Path(tmpdir) / "2026-27" / "2017479"
            folder.mkdir(parents=True)
            (folder / "editorial.json").write_text(json.dumps(ed), encoding="utf-8")
            for label, roster_bytes, expected in cases:
                with self.subTest(label=label), patch(
                    "render_match._pinned_match_inputs", return_value=(None, roster_bytes, None)
                ), patch("render_match._load_match_roster", return_value=json.loads(valid)) as live:
                    out = render_match_report(folder, metrics, meta, data_root=REPO / "data")
                    self.assertIn('id="overview"', out)
                    self.assertEqual('id="roster"' in out, expected)
                    live.assert_not_called()

    def test_renders_restricted_match_2017564_fixture(self):
        ed = json.loads(M564_FIXTURE.read_text(encoding="utf-8"))
        metrics = archived_json("match-reviews/2026-27/2017564", "metrics")
        meta = archived_json("match-reviews/2026-27/2017564", "metadata")
        validate_match_editorial(ed, metrics)

        with tempfile.TemporaryDirectory() as tmpdir:
            mdir = Path(tmpdir) / "2026-27" / "2017564"
            mdir.mkdir(parents=True)
            (mdir / "editorial.json").write_text(json.dumps(ed), encoding="utf-8")
            out = render_match_report(mdir, metrics, meta, data_root=REPO / "data", profile_path=REPO / "team-profile.md")

        self.assertNotIn("<style", out)
        self.assertIsNone(re.search(r"<script(?![^>]*type=[\"']application/json[\"'])", out, re.I))
        self.assertIn("Croonenburg HS 2 <span class=\"score-accent\">3–2</span> Spaarnestad HS 11", out)
        self.assertIn("S1 28–30", out)
        self.assertIn("#277", out)
        self.assertIn("scorecard 25–19; reference 25–18", out)
        self.assertIn("scorecard 25–21; reference 25–20", out)
        self.assertIn('fill="var(--chart-2)"', out)
        self.assertIn('data-flow id="set1"', out)
        self.assertIn("Observed rally data", out)
        self.assertIn("Scorecard event table", out)
        self.assertIn("Selected burst decomposition table", out)
        self.assertIn("Descriptive rotation alignment only", out)
        self.assertNotIn("34.6%", out)

    def test_editorial_only_match_archive_passes_finalize_check_pr_and_build_site(self):
        mmetrics = archived_json("match-reviews/2026-27/2017479", "metrics")
        ed = json.loads(M479_FIXTURE.read_text(encoding="utf-8"))
        mid = "2017479"

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            for rel in (
                f"data/2026-27/matches/{mid}/statistics.json",
                f"data/2026-27/matches/{mid}/player-actions.json",
                f"data/2026-27/matches/{mid}/anchors.json",
                f"data/2026-27/matches/{mid}/roster.json",
                "data/analytics/video/reconciliation.json",
                "team-profile.md",
            ):
                src = REPO / rel
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)

            skill = root / ".claude" / "skills" / "post-match-review" / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text("# skill\n")

            def git(*args):
                r = subprocess.run(
                    ["git", "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                    cwd=root, capture_output=True, text=True, check=True,
                )
                return r.stdout.strip()

            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            base = git("rev-parse", "HEAD")

            stats = json.loads((root / f"data/2026-27/matches/{mid}/statistics.json").read_bytes())
            team_v, pa_v = stats["team"], stats["player_analysis"]
            clean_metrics = {**team_v, "source_revision": base, "recording_sha256": team_v["source_sha256"], "player_analysis": pa_v}

            mdir = root / "match-reviews" / "2026-27" / mid
            mdir.mkdir(parents=True)
            (mdir / "metrics.json").write_text(json.dumps(clean_metrics), encoding="utf-8")
            (mdir / "editorial.json").write_text(json.dumps(ed), encoding="utf-8")
            meta = {
                "match_id": mid,
                "source_revision": base,
                "recording_sha256": clean_metrics["recording_sha256"],
                "publication_scope": "team_and_hs11_players",
                "edition": "original",
                "evidence_cutoff": "2099-01-01T00:00:00+01:00",
                "generated_at": "2026-12-16T12:00:00Z",
                "authoring_skill": ".claude/skills/post-match-review/SKILL.md",
                "authoring_skill_revision": base,
            }
            (mdir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "-m", "add editorial match")

            self.assertEqual(fa.check(mdir), "match")
            self.assertEqual(fa.check_pr(root, base), 0)

            reviews = collect_matches(root / "match-reviews")
            self.assertEqual(len(reviews), 1)
            self.assertIn("Set 3", reviews[0]["lede_en"])

            out = root / "_site_out"
            build(root / "reports", out, REPO / "site", root / "match-reviews", data_root=root / "data", profile_path=root / "team-profile.md")
            built = (out / "matches" / "2026-27" / mid / "report.html").read_text(encoding="utf-8")
            self.assertRegex(built, r'report-base\.css\?v=[0-9a-f]{8}')
            self.assertRegex(built, r'report-nav\.css\?v=[0-9a-f]{8}')
            self.assertRegex(built, r'report-base\.js\?v=[0-9a-f]{8}')
            self.assertIn('class="hs11-app-header noprint"', built)
            self.assertIn("Spaarnestad HS 11", built)

            # A source-only commit must not authorize the preceding player product.
            (root / f"data/2026-27/matches/{mid}/anchors.json").unlink()
            git("add", "-u")
            git("commit", "-q", "-m", "withdraw anchors")
            stale = git("rev-parse", "HEAD")
            clean_metrics["source_revision"] = stale
            (mdir / "metrics.json").write_text(json.dumps(clean_metrics))
            with self.assertRaisesRegex(fa.FinalizeError, "Stale player inputs"):
                fa.validate_report_source(root, mdir, meta, base=stale)


if __name__ == "__main__":
    unittest.main()
