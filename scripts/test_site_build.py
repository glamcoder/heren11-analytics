"""The real build with an invented week and match: new data gets pages without a code change.

Needs `npm ci --prefix website`. CI installs it before the tests, so a missing install fails there.
"""
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import check_site
import report_facts as facts
import site_model as sm

REPO = Path(__file__).resolve().parent.parent
MODULES = REPO / "website/node_modules"
MATCH, WEEK, PLAYER = "9999999", "2027-W03", 999
PLAN = "Call who takes the ball"
EVIL = "Safe **<img src=x onerror=alert(1)>** & `a < b`"
NOW = "2027-01-23T12:00:00+01:00"
FILES = ("data", "reports", "schemas", "scripts", "website", "docs/hs11-rotation-reference.md", "team-profile.md")


# Report text that the site shows in another form, by its place in `editorial`.
REPLACED = re.compile("|".join((
    r"\.hero\.title$", r"\.next_match\.title$",  # without the week number and "Next match briefing"
    r"\.coaching\..*cards\[\d+\]\.title$",  # without its own number: the panel counts
    r"\.columns\[\d+\]$",  # rule tables say "If" and "Then"
    r"\.overview_blocks\[\d+\]\.title$",  # title of the video, which is a button
    r"\.(?:overview|analysis)\S*\.(?:summary|meta)$", r"\.analysis\.subtitle$",  # names of charts with a fixed place
)))


def report_texts(value, path=""):
    """(place, text) for every bilingual text of a report."""
    if isinstance(value, dict) and set(value) == {"en", "ru"}:
        yield from ((path, text) for text in value.values())
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from report_texts(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from report_texts(item, f"{path}[{i}]")


def squeeze(text):
    return re.sub(r"\s+", "", text)


def change(path, edit):
    doc = json.loads(path.read_text(encoding="utf-8"))
    edit(doc)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


@unittest.skipUnless(MODULES.is_dir() or os.environ.get("CI"), "website dependencies are not installed")
class SiteBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name) / "repo"
        subprocess.run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(REPO), str(root)], check=True)
        for name in FILES:
            source, target = REPO / name, root / name
            target.parent.mkdir(exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target, ignore=shutil.ignore_patterns("node_modules", ".astro", "__pycache__"))
            else:
                shutil.copy(source, target)
        (root / "website/node_modules").symlink_to(MODULES)
        cls.invent(root)
        result = subprocess.run(["npm", "run", "build", "--prefix", "website"], cwd=root, capture_output=True, text=True,
                                env={**os.environ, "HS11_SITE_NOW": NOW, "HS11_SITE_OUTPUT": "_site"})
        if result.returncode:
            raise AssertionError(f"Build failed:\n{(result.stdout + result.stderr)[-4000:]}")
        cls.root, cls.site, cls.public = root, root / "_site", root / "_site_public"

    @staticmethod
    def invent(root):
        """A played match with a review, a weekly report and a new player, made from published ones."""
        played = {"home": sm.TEAM, "away": "MOVE HS 3", "date": "2027-01-22T20:00:00+01:00", "status": "gespeeld",
                  "url": f"https://api.nevobo.nl/permalink/wedstrijd/{MATCH}"}

        def add_result(doc):
            review = json.loads((root / "reports/2026-27/matches/2017479.json").read_text(encoding="utf-8"))["metrics"]
            row = {**next(r for r in doc["hs11_results"]), **played, "set_scores": review["official_set_scores"],
                   "home_sets": review["official_result"][0], "away_sets": review["official_result"][1]}
            for key in ("results", "hs11_results"):
                doc[key].append(row)
        change(root / "data/normalized.json", add_result)

        text = (root / "reports/2026-27/matches/2017479.json").read_text(encoding="utf-8").replace("2017479", MATCH)
        target = root / f"reports/2026-27/matches/{MATCH}.json"
        target.write_text(text, encoding="utf-8")

        def thin(doc):
            """No known server, a set without rallies, and coaching without cards: all are valid."""
            metrics, coaching = doc["metrics"], doc["editorial"]["coaching"]
            metrics.update(match_date=played["date"][:10], opponent="MOVE HS 3")
            first = metrics["sets"][0]
            first.update(score_timeline=[], logged_rallies=0, missing_rallies=sum(first["official_score"]),
                         gaps=[[1, sum(first["official_score"])]])
            for part in (metrics, *metrics["sets"]):
                for name in ("sideout", "breakpoint", "next_sideout_after_lost_serve"):
                    part[name] = {**part[name], "won": 0, "attempts": 0}
            coaching["blocks"] = [b for b in coaching["blocks"] if b["type"] != "card_grid"]
        change(target, thin)

        latest = max((root / "reports/2026-27/weeks").glob("*.json"))
        target = latest.with_name(f"{WEEK}.json")
        target.write_text(latest.read_text(encoding="utf-8").replace(latest.stem, WEEK), encoding="utf-8")
        monday = facts.week_dates(WEEK)[0].isoformat()
        change(target, lambda doc: doc["metrics"].update(cutoff_exclusive=monday))
        change(target, lambda doc: doc["editorial"]["hero"].update(lede={"en": EVIL, "ru": EVIL}))
        change(target, lambda doc: doc["editorial"].update(plan=[{"action": {"en": PLAN, "ru": "Назвать принимающего"},
                                                                  "why": {"en": "We lost 0–6", "ru": "Отдали 0–6"}}]))
        profile = root / "team-profile.md"
        profile.write_text(profile.read_text(encoding="utf-8").replace("| 277 | mid blocker |", f"| 277 | mid blocker |\n| {PLAYER} | setter |"),
                           encoding="utf-8")

    def page(self, path):
        return (self.site / path / "index.html").read_text(encoding="utf-8")

    def test_new_match_week_and_player_have_pages_and_links(self):
        self.assertIn("Croonenburg", self.page("matches/2017479"))
        self.assertIn("MOVE 3", self.page(f"matches/{MATCH}"))
        self.assertIn('id="coaching"', self.page(f"matches/{MATCH}"))
        self.assertIn("data-replay", self.page(f"matches/{MATCH}"))
        self.assertIn('id="next-match"', self.page(f"weeks/{WEEK.lower()}"))
        self.assertIn(f'data-shirt="{PLAYER}"', self.page(f"team/{PLAYER}"))
        for path, link in (("matches", f"/matches/{MATCH}/"), ("weeks", f"/weeks/{WEEK.lower()}/"),
                           ("team", f"/team/{PLAYER}/"), ("", f"/weeks/{WEEK.lower()}/")):
            self.assertIn(f'href="{link}"', self.page(path), path or "home")

    def test_a_short_plan_leads_train_and_stays_off_home(self):
        train, home = self.page("train"), self.page("")
        self.assertIn(PLAN, train)
        self.assertLess(train.index(PLAN), train.index("More detail: drills, targets and rules"))
        self.assertIn(PLAN, self.page(f"weeks/{WEEK.lower()}"))
        self.assertNotIn(PLAN, home)
        self.assertNotIn('class="act', home)
        self.assertIn('href="/train/"', home)

    def test_lost_sets_are_explained_before_the_charts(self):
        page = self.page("matches/2017479")
        self.assertIn('id="lost-sets" data-rates', page)
        self.assertLess(page.index("We started the set 0–9."), page.index('<div class="fw"'))
        self.assertIn("This set is not on the video.", self.page(f"matches/{MATCH}"))
        self.assertNotIn("data-rates", self.page("matches/2017335"))

    def follow(self, address):
        """Where the script of a redirect page sends a visitor."""
        path = re.split(r"[?#]", address)[0]
        page = (self.site / path.lstrip("/")).read_text(encoding="utf-8")
        program = (f"const location=new URL({json.dumps('https://team.heren11.nl' + address)});"
                   f"location.replace=to=>console.log(to);{re.search(r'<script>(.*?)</script>', page, re.S)[1]}")
        return subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True).stdout.strip()

    def test_old_links_keep_their_query_and_anchor(self):
        for old, new in (
                ("/studio.html", "/"), ("/studio.html?lang=en", "/?lang=en"),
                ("/studio.html?lang=en#squad", "/team/?lang=en#players"), ("/studio.html?lang=en#practice", "/train/?lang=en"),
                ("/reports/2026-27/2026-W52/report.html?lang=en#next-match", "/weeks/2026-w52/?lang=en#next-match"),
                ("/matches/2026-27/2017479/report.html#player-243", "/matches/2017479/#player-243"),
                ("/team/45/index.html?lang=en", "/team/54/?lang=en")):
            with self.subTest(old=old):
                self.assertEqual(self.follow(old), new)

    def test_no_text_of_a_published_report_is_lost(self):
        listed = {str(n) for p in sm.parse_profile(self.root / "team-profile.md") for n in p["numbers"]}
        for path in sorted((self.root / "reports").glob("*/*/*.json")):
            page = re.sub(r"<(script|style)\b.*?</\1>", "", self.page(f"{path.parent.name}/{path.stem.lower()}"), flags=re.S)
            page = squeeze(html.unescape(re.sub(r"<[^>]+>", "", page)))
            editorial = json.loads(path.read_text(encoding="utf-8"))["editorial"]
            notes = (editorial.get("players") or {}).get("notes") or {}
            for shirt in set(notes) - listed:
                del notes[shirt]  # substitutes have no notes on the site
            for place, text in report_texts(editorial):
                plain = re.sub(r"`([^`]+)`|\[([^\]]+)\]\([^)\s]+\)|\*\*(.+?)\*\*", lambda m: m[1] or m[2] or m[3], text)
                if not REPLACED.search(place):
                    self.assertIn(squeeze(plain.replace("`", "")), page.replace("`", ""), f"{path.name}{place}")

    def test_report_text_is_escaped(self):
        page = self.page(f"weeks/{WEEK.lower()}")
        self.assertNotIn("<img", page)
        self.assertIn("<strong>&lt;img src=x onerror=alert(1)&gt;</strong> &amp; <b class=\"n\">a &lt; b</b>", page)

    def test_the_site_passes_every_site_check(self):
        players = sm.parse_profile(self.root / "team-profile.md")
        problems = check_site.check_site(self.site, (REPO / "website/legacy-urls.txt").read_text().split(),
                                         listed=[n for p in players for n in p["numbers"]],
                                         restricted=check_site.restricted_matches(self.root))
        self.assertEqual(problems, [])

    def test_the_public_site_shows_results_and_nothing_private(self):
        self.assertEqual(check_site.check_public(self.public), [])
        page = (self.public / "index.html").read_text(encoding="utf-8")
        for shown in ("Zaanstad HS 6", "MOVE 3", "https://team.heren11.nl/"):
            self.assertIn(shown, page)
        files = "".join(p.read_text(encoding="utf-8") for p in self.public.rglob("*") if p.suffix in (".html", ".css", ".txt"))
        for private in (PLAN, "onerror", "side-out", "youtu", f">{PLAYER}<"):
            self.assertNotIn(private, files)

    def follow_public(self, address):
        """Where the 404 page of the public site sends a visitor, or nothing."""
        page = (self.public / "404.html").read_text(encoding="utf-8")
        script = next(s for s in re.findall(r"<script>(.*?)</script>", page, re.S) if "location.replace" in s)
        program = (f"const location=new URL({json.dumps('https://heren11.nl' + address)});"
                   f"location.replace=to=>console.log(to);{script}")
        return subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True).stdout.strip()

    def test_shared_links_to_moved_pages_go_to_the_team_site(self):
        for address in ("/weeks/2026-w52/?lang=en#next-match", "/matches/2017479/#player-243", "/train/", "/card",
                        "/studio.html?lang=en#squad", "/reports/2026-27/2026-W52/report.html"):
            with self.subTest(address=address):
                self.assertEqual(self.follow_public(address), "https://team.heren11.nl" + address)
        for address in ("/nothing/", "/teams.php", "//example.org/"):
            self.assertEqual(self.follow_public(address), "")


if __name__ == "__main__":
    unittest.main()
