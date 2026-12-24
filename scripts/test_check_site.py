"""Each site check must pass on a good page and catch its own kind of damage."""
import tempfile
import unittest
from pathlib import Path

import check_site

GOOD = """<!doctype html><html><head><meta name="robots" content="noindex,nofollow">
<link rel="stylesheet" href="/a.css"></head><body><nav aria-label="Разделы" data-label-ru="Разделы" data-label-en="Sections">
<a href="/#top">HS 11</a><a href="old.html#set1">x</a></nav>
<h1 id="top"><span class="ru">Дома</span><span class="en">Home</span></h1><i style="left:10%"></i>
<script>const x = null;</script>{extra}</body></html>"""
OLD = ('<html><head><meta name="robots" content="noindex"><meta http-equiv="refresh" content="0;url=/"></head><body><p id="set1">'
       '<span class="ru">Да</span><span class="en">Yes</span></p></body></html>')


class CheckSiteTest(unittest.TestCase):
    def check(self, extra="", *, page=GOOD, old=OLD, files=(".nojekyll", "a.css"), urls=("/old.html",)):
        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp)
            for name in files:
                (site / name).touch()
            if old is not None:
                (site / "old.html").write_text(old, encoding="utf-8")
            (site / "index.html").write_text(page.replace("{extra}", extra), encoding="utf-8")
            return check_site.check_site(site, urls)

    def assertProblem(self, text, problems):
        self.assertTrue(any(text in p for p in problems), problems)

    def test_good_site_has_no_problems(self):
        self.assertEqual(self.check(), [])

    def test_links_and_anchors(self):
        self.assertProblem("missing page: /team/", self.check('<a href="/team/">1</a>'))
        self.assertProblem("missing anchor: /old.html#set9", self.check('<a href="/old.html#set9">1</a>'))
        self.assertProblem("missing anchor: #nope", self.check('<a href="#nope">1</a>'))
        self.assertProblem("missing page: /a.css", self.check(files=(".nojekyll",)))
        self.assertEqual(self.check('<a href="https://api.nevobo.nl/x">1</a><a href="mailto:a@b.c">2</a>'), [])

    def test_old_addresses_must_lead_to_a_page(self):
        self.assertProblem("does not lead", self.check(old=OLD.replace('http-equiv="refresh"', "")))
        self.assertProblem("missing page: /gone/", self.check(old=OLD.replace("url=/", "url=/gone/")))
        self.assertProblem("/reports/x.html: published address is gone", self.check(urls=("/reports/x.html",)))

    def test_broken_values(self):
        for value in ("NaN%", "undefined", "null", "[object Object]"):
            with self.subTest(value=value):
                self.assertProblem("broken value in text", self.check(f"<p>{value}</p>"))
        self.assertProblem("broken value in style", self.check('<i style="left:NaN%"></i>'))
        self.assertEqual(self.check("<p>Nullify the annulled set</p>"), [])

    def test_both_languages(self):
        self.assertProblem("expected pairs", self.check('<span class="ru">Дома</span>'))
        self.assertProblem("without an English version", self.check("<p>Дома</p>"))
        self.assertProblem("without an English version", self.check('<span class="ru">а</span><span class="en">Дома</span>'))
        self.assertProblem("label without an English version", self.check('<a href="#top" aria-label="Наверх">1</a>'))

    def test_noindex_and_nojekyll(self):
        self.assertProblem("/old.html: noindex", self.check(old=OLD.replace("noindex", "all")))
        self.assertProblem(".nojekyll", self.check(files=("a.css",)))

    def test_substitutes_and_restricted_matches(self):
        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp)
            page = site / "matches/7/index.html"
            page.parent.mkdir(parents=True)
            page.write_text('<i data-shirt="54"></i><i data-shirt="102"></i><div data-rates></div>', encoding="utf-8")
            pages = {page: check_site.Page(page.read_text(encoding="utf-8"))}
            problems = check_site.check_matches(site, pages, [45, 54], {"7"})
            self.assertProblem("player 102 is not in team-profile.md", problems)
            self.assertProblem("team rates on a restricted match", problems)
            self.assertEqual(check_site.check_matches(site, pages, [54, 102], {"8"}), [])

    def test_restricted_matches_are_read_from_the_data(self):
        self.assertLessEqual({"2017335", "2017564"}, check_site.restricted_matches(check_site.REPO))

    def public(self, extra="", *, more=(), pages=("index.html", "404.html")):
        page = GOOD.replace("/a.css", "/_astro/a.css").replace("old.html#set1", "/")
        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp)
            for name in (".nojekyll", "_astro/a.css", *more):
                (site / name).parent.mkdir(parents=True, exist_ok=True)
                (site / name).touch()
            for name in pages:
                (site / name).write_text(page.replace("{extra}", extra), encoding="utf-8")
            return check_site.check_public(site)

    def test_public_site_holds_nothing_from_the_team_site(self):
        self.assertEqual(self.public('<a href="https://team.heren11.nl/">1</a><a href="https://www.volleybal.nl/x">2</a>'), [])
        self.assertProblem("/404.html: public page is missing", self.public(pages=("index.html",)))
        self.assertProblem("/train/index.html: does not belong", self.public(more=("train/index.html",)))
        self.assertProblem("/_astro/model.json: does not belong", self.public(more=("_astro/model.json",)))
        self.assertProblem("players or team rates", self.public('<b data-shirt="45">45</b>'))
        self.assertProblem("players or team rates", self.public("<p data-rates>1</p>"))
        self.assertProblem("must not link to dwf.heren11.nl", self.public('<a href="https://dwf.heren11.nl">1</a>'))
        self.assertProblem("missing page: /matches/", self.public('<a href="/matches/">1</a>'))

    def test_no_files_from_other_sites(self):
        self.assertProblem("another site", self.check('<script src="https://cdn.example/x.js"></script>'))


if __name__ == "__main__":
    unittest.main()
