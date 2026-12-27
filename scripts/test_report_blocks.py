import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import finalize_archive as fa
import report_storage
from report_blocks import EditorialError, MAX_DRAWER_DEPTH, _WEEKLY_BLOCK_TYPES, validate_blocks, youtube_video_id
from report_verify import validate_match_editorial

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
    def test_blocks_bilingual_xss_depth_and_video_embed(self):
        with self.assertRaisesRegex(EditorialError, "expected bilingual"):
            validate_blocks([{"type": "prose", "text": "English only"}], allowed_widgets={"rally_diff_chart"})
        with self.assertRaisesRegex(EditorialError, "unsafe"):
            validate_blocks(
                [{"type": "prose", "text": {"en": "[x](javascript:alert(1))", "ru": "[x](https://example.com)"}}],
                allowed_widgets=set(),
            )
        with self.assertRaisesRegex(EditorialError, "unsupported widget"):
            validate_blocks([{"type": "widget", "widget": "nonexistent"}], allowed_widgets={"rally_diff_chart"})
        node = {"type": "prose", "text": {"en": "Leaf", "ru": "Лист"}}
        for _ in range(MAX_DRAWER_DEPTH + 1):
            node = {"type": "drawer", "summary": {"en": "S", "ru": "С"}, "blocks": [node]}
        with self.assertRaisesRegex(EditorialError, "maximum depth"):
            validate_blocks([node], allowed_widgets=set())

        for url in ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://youtu.be/dQw4w9WgXcQ",
                    "https://www.youtube.com/live/dQw4w9WgXcQ?feature=share", "https://www.youtube.com/shorts/dQw4w9WgXcQ"):
            self.assertEqual(youtube_video_id(url), "dQw4w9WgXcQ")
        for bad in ("http://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://vimeo.com/123456789",
                    "https://www.youtube.com/watch?v=tooshort", "javascript:alert(1)", None):
            self.assertIsNone(youtube_video_id(bad))
        validate_blocks([{"type": "video_embed", "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                          "title": {"en": "Full match recording", "ru": "Полная запись матча"}}], allowed_widgets=set())
        with self.assertRaisesRegex(EditorialError, "expected a public https YouTube"):
            validate_blocks([{"type": "video_embed", "url": "https://example.com/watch?v=dQw4w9WgXcQ"}], allowed_widgets=set())
        with self.assertRaisesRegex(EditorialError, "unsupported block type 'video_embed'"):
            validate_blocks([{"type": "video_embed", "url": "https://youtu.be/dQw4w9WgXcQ"}],
                            allowed_widgets=set(), allowed_types=_WEEKLY_BLOCK_TYPES)


class ReportIntegrationTests(unittest.TestCase):
    def test_restricted_match_rejects_rate_kpis_and_widgets(self):
        restricted_metrics = archived_json("match-reviews/2026-27/2017335", "metrics")
        restricted_metrics["analytical_eligibility"]["season_rate_aggregation"] = False
        valid_ed = json.loads(M564_FIXTURE.read_text(encoding="utf-8"))
        validate_match_editorial(valid_ed, restricted_metrics)

        titled = json.loads(json.dumps(valid_ed))
        titled["hero"]["headline"] = {"en": "Reception broke", "ru": "Развалился приём"}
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
            "type": "drawer", "summary": {"en": "Nested", "ru": "Внутри"},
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

    def test_editorial_only_weekly_and_match_pr_checks(self):
        wmetrics = archived_json("reports/2026-27/2026-W51", "metrics")
        snapshot = json.loads(subprocess.run(
            ["git", "show", f"{wmetrics['source_revision']}:data/analytics/history/2026-27/2026-W51.json"],
            cwd=REPO, capture_output=True, text=True, check=True,
        ).stdout)
        editorial = json.loads(W51_FIXTURE.read_text(encoding="utf-8"))
        ed = json.loads(M479_FIXTURE.read_text(encoding="utf-8"))
        mid = "2017479"

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            def git(*args):
                return subprocess.run(
                    ["git", "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                    cwd=root, capture_output=True, text=True, check=True,
                ).stdout.strip()

            snap_file = root / "data" / "analytics" / "history" / "2026-27" / "2026-W51.json"
            snap_file.parent.mkdir(parents=True)
            snap_file.write_text(json.dumps(snapshot), encoding="utf-8")
            bundle_dst = root / "data" / "authoring" / "2026-27" / "2026-W51.json"
            bundle_dst.parent.mkdir(parents=True)
            shutil.copyfile(REPO / "data" / "authoring" / "2026-27" / "2026-W51.json", bundle_dst)
            for rel in (
                f"data/2026-27/matches/{mid}/statistics.json",
                f"data/2026-27/matches/{mid}/player-actions.json",
                f"data/2026-27/matches/{mid}/anchors.json",
                f"data/2026-27/matches/{mid}/roster.json",
                "data/analytics/video/reconciliation.json",
                "team-profile.md",
            ):
                dst = root / rel; dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(REPO / rel, dst)
            for skill_name in ("weekly-championship-intelligence", "post-match-review"):
                sp = root / ".claude" / "skills" / skill_name / "SKILL.md"
                sp.parent.mkdir(parents=True, exist_ok=True); sp.write_text("# skill\n")

            git("init", "-q"); git("add", "-A"); git("commit", "-q", "-m", "base")
            base = git("rev-parse", "HEAD")

            wdir = root / "reports" / "2026-27" / "2026-W51"; wdir.mkdir(parents=True)
            wmetrics["source_revision"] = base
            (wdir / "metrics.json").write_text(json.dumps(wmetrics), encoding="utf-8")
            (wdir / "editorial.json").write_text(json.dumps(editorial), encoding="utf-8")
            (wdir / "metadata.json").write_text(json.dumps({
                "week": "2026-W51", "edition": "original", "source_revision": base,
                "authoring_skill_revision": base, "generated_at": "2026-12-16T09:00:00Z",
                "knowledge_cutoff": wmetrics["knowledge_cutoff"],
            }), encoding="utf-8")

            stats = json.loads((root / f"data/2026-27/matches/{mid}/statistics.json").read_bytes())
            team_v, pa_v = stats["team"], stats["player_analysis"]
            clean_metrics = {**team_v, "source_revision": base, "recording_sha256": team_v["source_sha256"], "player_analysis": pa_v}
            mdir = root / "match-reviews" / "2026-27" / mid; mdir.mkdir(parents=True)
            (mdir / "metrics.json").write_text(json.dumps(clean_metrics), encoding="utf-8")
            (mdir / "editorial.json").write_text(json.dumps(ed), encoding="utf-8")
            meta = {
                "match_id": mid, "source_revision": base, "recording_sha256": clean_metrics["recording_sha256"],
                "publication_scope": "team_and_hs11_players", "edition": "original",
                "evidence_cutoff": "2099-01-01T00:00:00+01:00", "generated_at": "2026-12-16T12:00:00Z",
                "authoring_skill": ".claude/skills/post-match-review/SKILL.md", "authoring_skill_revision": base,
            }
            (mdir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            git("add", "-A"); git("commit", "-q", "-m", "add editorial week and match")

            self.assertEqual((fa.check(wdir), fa.check(mdir), fa.check_pr(root, base)), ("week", "match", 0))

            bad = json.loads(json.dumps(editorial)); del bad["hero"]["title"]["ru"]
            (wdir / "editorial.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(fa.FinalizeError):
                fa.check_pr(root, base)

            (root / f"data/2026-27/matches/{mid}/anchors.json").unlink()
            git("add", "-u"); git("commit", "-q", "-m", "withdraw anchors")
            stale = git("rev-parse", "HEAD")
            clean_metrics["source_revision"] = stale
            (mdir / "metrics.json").write_text(json.dumps(clean_metrics))
            with self.assertRaisesRegex(fa.FinalizeError, "Stale player inputs"):
                fa.validate_report_source(root, mdir, meta, base=stale)


if __name__ == "__main__":
    unittest.main()
