import json
import tempfile
import unittest
from pathlib import Path
from build_site import build, build_studio_payload, collect, collect_matches, report_language, report_nav, web_edition

class MatchArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.reviews=self.root/"match-reviews"
        self.folder=self.reviews/"2026-27"/"123"
        self.folder.mkdir(parents=True)
        self.assets=self.root/"assets"
        self.assets.mkdir()
        (self.assets/"style.css").write_text("body{}")
        (self.assets/"archive.js").write_text("// filters")
        self.metrics={"match_id":"123","season":"2026-27","match_date":"2026-12-04",
            "source_revision":"a"*40,"recording_sha256":{"manifest.json":"b"*64},
            "opponent":"Test & opponent","official_result":[1,3],"home":True,
            "logged_rallies":41,"expected_rallies":170,
            "analytical_eligibility":{"season_rate_aggregation":False}}
        self.meta={"match_id":"123","source_revision":"a"*40,
                   "recording_sha256":self.metrics["recording_sha256"],"publication_scope":"team_only"}
        self.save()
    def save(self):
        (self.folder/"metrics.json").write_text(json.dumps(self.metrics))
        (self.folder/"report.html").write_text(getattr(self,"report_html","<html>Review</html>"))
        (self.folder/"metadata.json").write_text(json.dumps(self.meta))
    def test_weekly_homepage_values_are_escaped(self):
        weekly=self.root/"weekly"/"2026-27"/"2026-W50"
        weekly.mkdir(parents=True)
        metrics={"source_revision":"a"*40,"cutoff_exclusive":"2026-12-07",
            "teams":{"Spaarnestad HS 11":{"reconstructed_position":"<b>1</b>","season":{"points":"<i>x</i>","points_per_match":2.0}}}}
        (weekly/"metrics.json").write_text(json.dumps(metrics))
        (weekly/"report.html").write_text("<html>W</html>")
        meta={"week":"2026-W50","source_revision":"a"*40}
        (weekly/"metadata.json").write_text(json.dumps(meta))
        output=self.root/"out"
        build(self.root/"weekly",output,self.assets,self.reviews)
        page=(output/"index.html").read_text()
        self.assertNotIn("<b>1</b>",page)
        self.assertNotIn("<i>x</i>",page)
        self.assertIn("&lt;b&gt;1&lt;/b&gt;",page)
    def test_publishes_only_html_and_index(self):
        output=self.root/"out"
        build(self.root/"weekly",output,self.assets,self.reviews)
        dest=output/"matches"/"2026-27"/"123"/"report.html"
        self.assertIn("Review",dest.read_text())
        self.assertEqual((self.folder/"report.html").read_text(),"<html>Review</html>")
        self.assertFalse((dest.parent/"metrics.json").exists())
        self.assertIn("Test &amp; opponent",(output/"index.html").read_text())
        self.assertIn("Restricted evidence",(output/"index.html").read_text())
        self.assertIn("LATEST MATCH REVIEW",(output/"index.html").read_text())
        self.assertIn("Read match analysis",(output/"index.html").read_text())
        self.assertIn('data-scope="restricted"',(output/"index.html").read_text())
        self.assertIn('id="archive-search"',(output/"index.html").read_text())
        self.assertTrue((output/"archive.js").exists())
    def test_web_edition_preserves_source_and_adds_viewport(self):
        src=self.root/"source.html"; dest=self.root/"page.html"
        original="<html><meta charset=\"utf-8\"><title>Weekly</title><body><table><tr><td>Data</td></tr></table></body></html>"
        src.write_text(original)
        web_edition(src,dest,'<div class="hs11-top-bar"><nav>Archive</nav></div>')
        self.assertEqual(src.read_text(),original)
        self.assertIn('name="viewport"',dest.read_text())
        self.assertIn("report-screen.css",dest.read_text())
        self.assertNotIn("report-base.css",dest.read_text())
        self.assertNotIn("report-base.js",dest.read_text())
        self.assertIn('<body><div class="hs11-top-bar"><nav>Archive</nav></div>',dest.read_text())
    def test_native_layout_skips_override_layer(self):
        src=self.root/"native.html"; dest=self.root/"native-out.html"
        src.write_text('<html><head><meta name="hs11-layout" content="responsive"><title>R</title></head><body><main>R</main></body></html>')
        web_edition(src,dest,"<nav>Archive</nav>")
        out=dest.read_text()
        self.assertIn("report-base.css",out)
        self.assertIn("report-nav.css",out)
        self.assertIn("report-base.js",out)
        self.assertNotIn("report-screen.css",out)
        self.assertNotIn("report-screen.js",out)
    def test_fixture_orientation(self):
        output=self.root/"out2"
        build(self.root/"weekly",output,self.assets,self.reviews)
        self.assertIn("HS11 1–3 Test &amp; opponent",(output/"index.html").read_text())
        self.metrics["home"]=False; self.save()
        output=self.root/"out3"
        build(self.root/"weekly",output,self.assets,self.reviews)
        self.assertIn("Test &amp; opponent 3–1 HS11",(output/"index.html").read_text())
    def test_localized_nav_for_bilingual_and_english_tagged_for_russian_pages(self):
        for name,html_,mode in (("bi",'<html lang="ru"><head><meta name="hs11-i18n" content="en ru"></head><body>x</body></html>',"bilingual"),
                                ("ru",'<html lang="ru"><head></head><body><button>RU</button>x</body></html>',"en"),
                                ("en",'<html lang="en"><head></head><body>x</body></html>',"en")):
            self.assertEqual(report_language(html_),mode)
            src=self.root/f"{name}.html"; dest=self.root/f"{name}-out.html"
            src.write_text(html_)
            web_edition(src,dest,lambda m:report_nav(m,[("../m/report.html","Opp & Co")]))
            self.assertEqual(src.read_text(),html_)
            out=dest.read_text()
            self.assertIn('<div class="hs11-top-bar"><div class="hs11-top-bar-inner">',out)
            if mode=="bilingual":
                self.assertIn('<span lang="en" data-lang="en">← Archive</span><span lang="ru" data-lang="ru">← Архив</span>',out)
                self.assertIn('data-i18n-label-ru="Навигация по отчёту"',out)
                self.assertIn("Разбор: Opp &amp; Co",out)
            else:
                self.assertEqual(out.count('<nav class="hs11-web-nav" lang="en" aria-label='),2)
                self.assertEqual(out.count("<nav"),2)
                self.assertIn('<nav class="hs11-web-nav" lang="en" aria-label="Report navigation"><a href="../../../index.html">← Archive</a><a href="../../../index.html#match-reviews">Match reviews</a>',out)
                self.assertNotIn("Архив",out)
    def test_build_localizes_archived_bilingual_review_without_changing_archive(self):
        original='<html lang="ru"><head><meta name="hs11-i18n" content="en ru"></head><body>Review</body></html>'
        self.report_html=original
        self.save()
        output=self.root/"out-bi"
        build(self.root/"weekly",output,self.assets,self.reviews)
        page=(output/"matches"/"2026-27"/"123"/"report.html").read_text()
        self.assertIn('data-lang="ru">Обзор и архив',page)
        self.assertIn('data-toggle-theme',page)
        self.assertIn('class="hs11-tab" aria-current="page"',page)
        self.assertEqual((self.folder/"report.html").read_text(),original)
        self.assertEqual(collect_matches(self.reviews)[0]["match_id"],"123")
        self.assertIn('<html lang="en">',(output/"index.html").read_text())
    def test_bento_hero_precedes_collapsed_filters_and_supports_i18n(self):
        weekly=self.root/"weekly"/"2026-27"/"2026-W51"
        weekly.mkdir(parents=True)
        metrics={
            "source_revision":"a"*40,"cutoff_exclusive":"2026-12-14",
            "official_standings":[
                {"position":6,"team":"MOVE HS 3","played":7,"points":19},
                {"position":7,"team":"Spaarnestad HS 11","played":8,"points":18},
                {"position":8,"team":"vc De Where HS 3","played":8,"points":17},
            ],
            "weekly_changes":{"Spaarnestad HS 11":{"position_delta":1,"points_delta":2}},
            "hs11_fixtures":[{"home":"Spaarnestad HS 11","away":"MOVE HS 3","date":"2026-12-18T19:15:00+01:00","venue":"Hall"}],
            "difficulty":{"MOVE HS 3":{"score":5.78}},
            "teams":{"Spaarnestad HS 11":{
                "reconstructed_position":7,
                "season":{"points":18,"points_per_match":2.25},
                "matches":[{"date":"2026-12-11T21:15:00+01:00","opponent":"Croonenburg HS 2","won":2,"lost":3,"home":False}],
            }},
        }
        (weekly/"metrics.json").write_text(json.dumps(metrics))
        (weekly/"report.html").write_text('<p class="lede"><span lang="en" data-lang="en">Weekly EN</span><span lang="ru" data-lang="ru">Weekly RU</span></p>')
        (weekly/"metadata.json").write_text(json.dumps({"week":"2026-W51","source_revision":"a"*40}))
        self.metrics["observed_set_scores"]=[[21,25],[25,18],[19,25],[15,25]]
        self.report_html='<p class="lede"><span lang="en" data-lang="en">Match EN</span><span lang="ru" data-lang="ru">Match RU</span></p>'
        self.save()
        output=self.root/"out-bento"
        build(self.root/"weekly",output,self.assets,self.reviews)
        page=(output/"index.html").read_text()
        self.assertLess(page.index("LATEST INTELLIGENCE"),page.index('id="filters"'))
        self.assertLess(page.index("LATEST MATCH REVIEW"),page.index('id="filters"'))
        self.assertIn('<section id="filters" class="filter-panel" hidden>',page)
        self.assertIn('id="filters-toggle"',page)
        self.assertIn('data-set-lang="ru"',page)
        self.assertIn('Mid-table snapshot',page)
        self.assertIn('MOVE HS 3',page)
        self.assertIn('Index</span>',page)
        self.assertIn('5.78/10',page)
        self.assertIn('S2 25–18',page)
        self.assertIn('80–93 (-13)',page)
        self.assertIn('Неделя 51',page)
        self.assertIn('data-toggle-theme',page)
        self.assertIn('Match RU',page)
    def test_asset_cache_busting_query_hashes(self):
        import re
        (self.assets/"report-nav.css").write_text(".hs11-top-bar{}")
        (self.assets/"report-screen.css").write_text("body{color:black}")
        (self.assets/"report-screen.js").write_text("// screen")
        self.report_html='<html><head><meta name="hs11-layout" content="responsive"></head><body>R</body></html>'
        self.save()
        legacy=self.root/"weekly"/"2026-27"/"2026-W49"
        legacy.mkdir(parents=True)
        (legacy/"metrics.json").write_text(json.dumps({
            "source_revision":"a"*40,"cutoff_exclusive":"2026-11-30",
            "teams":{"Spaarnestad HS 11":{"reconstructed_position":8,"season":{"points":15,"points_per_match":2.14}}}
        }))
        (legacy/"report.html").write_text("<html><head></head><body>Legacy</body></html>")
        (legacy/"metadata.json").write_text(json.dumps({"week":"2026-W49","source_revision":"a"*40}))
        output=self.root/"out-ver"
        build(self.root/"weekly",output,self.assets,self.reviews)
        idx=(output/"index.html").read_text()
        self.assertRegex(idx,r'href="style\.css\?v=[0-9a-f]{8}"')
        self.assertRegex(idx,r'src="archive\.js\?v=[0-9a-f]{8}"')
        match_out=(output/"matches"/"2026-27"/"123"/"report.html").read_text()
        self.assertRegex(match_out,r'href="\.\./\.\./\.\./report-nav\.css\?v=[0-9a-f]{8}"')
        legacy_out=(output/"reports"/"2026-27"/"2026-W49"/"report.html").read_text()
        self.assertRegex(legacy_out,r'href="\.\./\.\./\.\./report-screen\.css\?v=[0-9a-f]{8}"')
        self.assertRegex(legacy_out,r'src="\.\./\.\./\.\./report-screen\.js\?v=[0-9a-f]{8}"')
    def test_missing_report_rejected_and_optional_md_allowed(self):
        (self.folder/"report.html").unlink()
        with self.assertRaisesRegex(ValueError,"Missing archived"): collect_matches(self.reviews)
        self.save()
        (self.folder/"report.md").write_text("Legacy md")
        self.meta["sha256"]={"report.html":"0"*64}
        self.save()
        self.assertEqual(collect_matches(self.reviews)[0]["match_id"],"123")
    def test_private_scope_rejected(self):
        self.meta["publication_scope"]="private"
        self.save()
        with self.assertRaisesRegex(ValueError,"publication scope"): collect_matches(self.reviews)
    def test_identity_rejected(self):
        self.metrics["match_id"]="456"
        self.save()
        with self.assertRaisesRegex(ValueError,"identity"): collect_matches(self.reviews)
    def test_incomplete_ignored(self):
        (self.folder/"metadata.json").unlink()
        self.assertEqual(collect_matches(self.reviews),[])
    def test_studio_page_built_linked_and_safely_escaped(self):
        import re
        (self.assets/"studio.css").write_text(".studio-main{}")
        (self.assets/"studio.js").write_text("// studio")
        (self.assets/"favicon.svg").write_text("<svg/>")
        weekly=self.root/"weekly"/"2026-27"/"2026-W51"
        weekly.mkdir(parents=True)
        metrics={
            "source_revision":"a"*40,"cutoff_exclusive":"2026-12-14",
            "official_standings":[
                {"position":1,"team":"MOVE </script><b>HS3</b>","played":7,"wins":4,"losses":3,"points":19,"sets_won":16,"sets_lost":14,"rally_for":651,"rally_against":611,"recent_form":["W","L"]},
                {"position":2,"team":"Spaarnestad HS 11","played":8,"wins":3,"losses":5,"points":18,"sets_won":16,"sets_lost":19,"rally_for":739,"rally_against":747,"recent_form":["L","W"]},
            ],
            "hs11_fixtures":[{"home":"Spaarnestad HS 11","away":"MOVE </script><b>HS3</b>","date":"2026-12-18T19:15:00+01:00","venue":"Hall"}],
            "fixtures":[{"home":"Spaarnestad HS 11","away":"MOVE </script><b>HS3</b>","date":"2026-12-18T19:15:00+01:00","venue":"Hall"}],
            "teams":{
                "Spaarnestad HS 11":{
                    "reconstructed_position":2,"season":{"points":18,"points_per_match":2.25},
                    "by_set":[{"number":1,"wins":3,"played":8,"win_ratio":0.375}],
                    "matches":[{"date":"2026-11-20","opponent":"Shared Rival","won":3,"lost":1,"home":False,"points":4,"rally_for":93,"rally_against":88}],
                },
                "MOVE </script><b>HS3</b>":{
                    "season":{"points":19,"points_per_match":2.71},"home":{"wins":4,"losses":1},"away":{"wins":0,"losses":2},
                    "by_set":[{"number":1,"wins":6,"played":7,"win_ratio":0.8571}],
                    "matches":[{"date":"2026-11-13","opponent":"Shared Rival","won":3,"lost":1,"home":True,"points":4,"rally_for":100,"rally_against":86}],
                },
            },
        }
        (weekly/"metrics.json").write_text(json.dumps(metrics))
        (weekly/"report.html").write_text("<html>W51</html>")
        (weekly/"metadata.json").write_text(json.dumps({"week":"2026-W51","source_revision":"a"*40}))
        output=self.root/"out-studio"
        build(self.root/"weekly",output,self.assets,self.reviews)
        idx=(output/"index.html").read_text()
        self.assertIn('href="studio.html"',idx)
        self.assertIn("studio-strip",idx)
        self.assertIn('href="studio.html#locker"',idx)
        self.assertIn('href="studio.html#practice"',idx)
        self.assertRegex(idx,r'href="favicon\.svg\?v=[0-9a-f]{8}"')
        studio=(output/"studio.html").read_text()
        self.assertRegex(studio,r'href="studio\.css\?v=[0-9a-f]{8}"')
        self.assertRegex(studio,r'src="studio\.js\?v=[0-9a-f]{8}"')
        self.assertRegex(studio,r'href="favicon\.svg\?v=[0-9a-f]{8}"')
        self.assertIn('class="hs11-tab" aria-current="page"',studio)
        self.assertIn("Studio",studio)
        self.assertIn("Студия",studio)
        m=re.search(r'<script id="hs11-studio-data" type="application/json">(.*?)</script>',studio,re.S)
        self.assertIsNotNone(m)
        payload=json.loads(m.group(1))
        self.assertEqual(payload["standings"][0]["home_record"],"4-1")
        self.assertEqual(payload["standings"][0]["away_record"],"0-2")
        self.assertEqual(payload["upcoming_fixtures"][0]["kind"],"FIRST MEETING")
        self.assertEqual(payload["hs11_by_set"][0]["wins"],3)
        self.assertEqual(payload["upcoming_fixtures"][0]["common_opponents"][0]["opponent"],"Shared Rival")
        self.assertIn("дек",payload["meta"]["date_range_ru"])
    def test_studio_uses_compact_archive_metrics_when_current_products_missing(self):
        weekly = self.root / "weekly" / "2026-27" / "2026-W51"
        weekly.mkdir(parents=True)
        team = "Spaarnestad HS 11"
        metrics = {
            "source_revision": "a" * 40, "cutoff_exclusive": "2026-12-14",
            "teams": {team: {"reconstructed_position": 2, "season": {"played": 8, "points": 18, "points_per_match": 2.25}}},
        }
        (weekly / "metadata.json").write_text(json.dumps({"week": "2026-W51", "source_revision": "a" * 40}))
        (weekly / "metrics.json").write_text(json.dumps(metrics))
        (weekly / "report.html").write_text("<html>Weekly</html>")
        data = self.root / "data"
        data.mkdir()
        (data / "layout.json").write_text("{}")
        reports = collect(self.root / "weekly", compact=True)
        reviews = collect_matches(self.reviews, compact=True)
        self.assertIsNone(reports[0]["metrics"])
        self.assertIsNone(reviews[0]["metrics"])

        payload = build_studio_payload(reports, reviews, data_root=data)
        self.assertEqual(payload["meta"]["hs11_pts"], 18)
        self.assertEqual(payload["standings"][0]["team"], team)
        self.assertEqual(payload["matches"][0]["match_id"], "123")
        self.assertEqual(payload["matches"][0]["report_href"], "matches/2026-27/123/report.html")
        self.assertIsNone(reports[0]["metrics"])
        self.assertIsNone(reviews[0]["metrics"])

    def test_studio_uses_compact_match_metrics_when_video_product_missing(self):
        data = self.root / "data"
        data.mkdir()
        (data / "layout.json").write_text("{}")
        reviews = collect_matches(self.reviews, compact=True)
        payload = build_studio_payload([], reviews, data_root=data)
        self.assertEqual(payload["matches"][0]["match_id"], "123")
        self.assertIsNone(reviews[0]["metrics"])

    def test_studio_live_standings_can_omit_hs11(self):
        data = self.root / "data"
        history = data / "analytics" / "history" / "2026-27"
        history.mkdir(parents=True)
        (history / "2026-W51.json").write_text("{}")
        league = {"official_standings": [{"team": "Other", "position": 1, "played": 8, "points": 18}]}
        (data / "analytics" / "current.json").write_text(json.dumps(league))

        payload = build_studio_payload([], [], data_root=data)
        self.assertEqual(payload["meta"]["week"], "2026-W51")
        self.assertEqual(payload["standings"][0]["team"], "Other")
        for field in ("hs11_pos", "hs11_pts", "hs11_ppm"):
            self.assertIsNone(payload["meta"][field])

    def test_studio_live_matches_do_not_require_published_reviews(self):
        repository = Path(__file__).resolve().parent.parent
        data = repository / "data"
        current = json.loads((data / "analytics" / "video" / "current.json").read_text())
        payload = build_studio_payload([], [], data_root=data,
                                       recordings_root=repository / "recordings",
                                       profile_path=repository / "team-profile.md")
        self.assertEqual({m["match_id"] for m in payload["matches"]},
                         {m["match_id"] for m in current["matches"]})
        self.assertTrue(payload["standings"])
        self.assertTrue(payload["players"])
        self.assertTrue(payload["season_benchmarks"])
        self.assertTrue(all(m["report_href"] is None for m in payload["matches"]))
        self.assertIsNone(payload["meta"]["latest_weekly_href"])

    def test_studio_omits_stale_player_analysis_and_keeps_team(self):
        import shutil
        from build_site import _studio_matches
        data = self.root / "data"
        rel = Path("2026-27/matches/2017479")
        shutil.copytree(Path(__file__).resolve().parents[1] / "data" / rel, data / rel)
        (data / "layout.json").write_text("{}")
        current = {"matches": [{"match_id": "2017479", "season": "2026-27"}]}
        before, = _studio_matches(data, [], current)
        self.assertIn("player_analysis", before["metrics"])
        (data / rel / "player-actions.json").unlink()
        after, = _studio_matches(data, [], current)
        self.assertNotIn("player_analysis", after["metrics"])
        self.assertEqual(after["score"], before["score"])

    def test_studio_payload_from_rematch_and_player_evidence(self):
        weekly=self.root/"weekly"/"2026-27"/"2026-W51"
        weekly.mkdir(parents=True)
        metrics={
            "source_revision":"a"*40,"cutoff_exclusive":"2026-12-14",
            "official_standings":[
                {"position":1,"team":"Test & opponent","played":8,"wins":5,"losses":3,"points":24,"sets_won":20,"sets_lost":15,"rally_for":800,"rally_against":760,"recent_form":["W"]},
                {"position":2,"team":"Spaarnestad HS 11","played":8,"wins":3,"losses":5,"points":18,"sets_won":16,"sets_lost":19,"rally_for":739,"rally_against":747,"recent_form":["L"]},
            ],
            "hs11_fixtures":[{"home":"Test & opponent","away":"Spaarnestad HS 11","date":"2027-01-15T20:00:00+01:00","venue":"Away Hall"}],
            "teams":{
                "Spaarnestad HS 11":{"season":{"points":18,"points_per_match":2.25},"matches":[{"date":"2026-12-04","opponent":"Test & opponent","won":1,"lost":3,"home":True,"points":1,"rally_for":74,"rally_against":96}]},
                "Test & opponent":{"season":{"points":24,"points_per_match":3.0},"home":{"wins":3,"losses":1},"away":{"wins":2,"losses":2},"matches":[]},
            },
        }
        (weekly/"metrics.json").write_text(json.dumps(metrics))
        (weekly/"report.html").write_text("<html>W51</html>")
        (weekly/"metadata.json").write_text(json.dumps({"week":"2026-W51","source_revision":"a"*40}))
        profile=self.root/"team-profile.md"
        profile.write_text("| # | Role |\n|---|---|\n| 243 | setter |\n")
        self.metrics["analytical_eligibility"]={"score_flow":True,"technical_observations":True,"season_rate_aggregation":True}
        self.metrics["recording_sha256"]={"manifest.json":"b"*64,"rallies.csv":"c"*64}
        self.meta["recording_sha256"]=self.metrics["recording_sha256"]
        self.metrics["player_analysis"]={
            "players":{"match_id":"123","season":"2026-27","team":"Spaarnestad HS 11","scope":"private_scored_rally_observed_sample","performance_allowed":True,"source_sha256":{"manifest.json":"b"*64,"rallies.csv":"c"*64,"match.json":"d"*64},"players":[{"number":243,"on_court":{"points_for":6,"points_against":6,"rallies":12},"skills":{"serve":{"eligible_attempts":9,"observed_attempts":10,"outcomes":{"in_play":9}}}}]},
            "rotations":{"match_id":"123","eligibility":{"rates_allowed":True},"inputs":{"rallies_sha256":"c"*64,"match_json_sha256":"d"*64},"per_rotation":{"R1":{"receive_won":9,"receive_attempts":26,"receive_rate":0.3462,"serve_won":5,"serve_attempts":14,"serve_rate":0.3571}}},
            "calculator_sha256":"e"*64,"evidence_directory":"x","evidence_revision":"a"*40,
        }
        self.meta["publication_scope"]="team_and_hs11_players"
        self.save()
        output=self.root/"out-rematch"
        build(self.root/"weekly",output,self.assets,self.reviews,profile_path=profile)
        studio=(output/"studio.html").read_text()
        import re
        payload=json.loads(re.search(r'<script id="hs11-studio-data" type="application/json">(.*?)</script>',studio,re.S).group(1))
        self.assertEqual(payload["upcoming_fixtures"][0]["kind"],"REMATCH")
        self.assertEqual(payload["upcoming_fixtures"][0]["leg1"]["won"],1)
        self.assertEqual(payload["players"][0]["role"],"Setter")
        self.assertEqual(payload["rotations"]["source"]["match_id"],"123")
    def test_responsive_report_receives_cache_busted_base_assets(self):
        import re
        (self.assets/"report-base.css").write_text(":root{--bg:#f8fafc}")
        (self.assets/"report-base.js").write_text("// base")
        (self.assets/"report-nav.css").write_text(".hs11-app-header{}")
        weekly=self.root/"weekly"/"2026-27"/"2026-W51"
        weekly.mkdir(parents=True)
        (weekly/"metrics.json").write_text(json.dumps({
            "source_revision":"a"*40,"cutoff_exclusive":"2026-12-14",
            "teams":{"Spaarnestad HS 11":{"reconstructed_position":7,"season":{"points":18,"points_per_match":2.25}}}
        }))
        minimal_weekly='<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="hs11-layout" content="responsive"><meta name="hs11-i18n" content="en ru"><title>W51</title></head><body><main class="wrap"><section class="hero-card"><h1>W51</h1></section></main></body></html>'
        minimal_match='<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="hs11-layout" content="responsive"><meta name="hs11-i18n" content="en ru"><title>M123</title></head><body><main class="wrap"><section class="hero-card"><h1>M123</h1></section></main></body></html>'
        (weekly/"report.html").write_text(minimal_weekly)
        (weekly/"metadata.json").write_text(json.dumps({"week":"2026-W51","source_revision":"a"*40}))
        self.report_html=minimal_match
        self.save()
        output=self.root/"out-base"
        build(self.root/"weekly",output,self.assets,self.reviews)
        self.assertTrue((output/"report-base.css").is_file())
        self.assertTrue((output/"report-base.js").is_file())
        for rel in ("reports/2026-27/2026-W51/report.html","matches/2026-27/123/report.html"):
            page=(output/rel).read_text()
            self.assertRegex(page,r'<link rel="stylesheet" href="\.\./\.\./\.\./report-base\.css\?v=[0-9a-f]{8}">')
            self.assertRegex(page,r'<link rel="stylesheet" href="\.\./\.\./\.\./report-nav\.css\?v=[0-9a-f]{8}" media="screen">')
            self.assertRegex(page,r'<script src="\.\./\.\./\.\./report-base\.js\?v=[0-9a-f]{8}" defer></script>')
            self.assertLess(page.index("report-base.css"),page.index("report-nav.css"))
            self.assertNotIn("report-screen.css",page)
        self.assertEqual((weekly/"report.html").read_text(),minimal_weekly)
        self.assertEqual((self.folder/"report.html").read_text(),minimal_match)

if __name__=="__main__": unittest.main()
