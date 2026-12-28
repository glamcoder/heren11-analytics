"""The real build with an invented week and match: new data gets pages without a code change.

Needs `npm ci --prefix website`. CI installs it before the tests, so a missing install fails there.
"""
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
BARE = "999999998"
PLAN = "Call who takes the ball"
EVIL = "Safe **<img src=x onerror=alert(1)>** & `a < b`"
NOW = "2027-01-23T12:00:00+01:00"
FILES = ("data", "reports", "schemas", "scripts", "website", "docs/hs11-rotation-reference.md", "team-profile.md")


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
        played = {"home": sm.TEAM, "away": "MOVE HS 3", "date": "2027-01-22T20:00:00+01:00", "status": "gespeeld",
                  "url": f"https://api.nevobo.nl/permalink/wedstrijd/{MATCH}"}

        def add_result(doc):
            review = json.loads((root / "reports/2026-27/matches/2017479.json").read_text(encoding="utf-8"))["metrics"]
            row = {**next(r for r in doc["hs11_results"]), **played, "set_scores": review["official_set_scores"],
                   "home_sets": review["official_result"][0], "away_sets": review["official_result"][1]}
            # The newest result has no set scores and no video yet.
            bare = {**row, "date": "2027-01-23T20:00:00+01:00", "url": row["url"].replace(MATCH, BARE), "set_scores": [],
                    "home_sets": 3, "away_sets": 2}
            for key in ("results", "hs11_results"):
                doc[key] += [row, bare]
        change(root / "data/normalized.json", add_result)

        text = (root / "reports/2026-27/matches/2017479.json").read_text(encoding="utf-8").replace("2017479", MATCH)
        target = root / f"reports/2026-27/matches/{MATCH}.json"
        target.write_text(text, encoding="utf-8")

        def thin(doc):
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

    def follow(self, address):
        path = re.split(r"[?#]", address)[0]
        page = (self.site / path.lstrip("/")).read_text(encoding="utf-8")
        program = (f"const location=new URL({json.dumps('https://team.heren11.nl' + address)});"
                   f"location.replace=to=>console.log(to);{re.search(r'<script>(.*?)</script>', page, re.S)[1]}")
        return subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True).stdout.strip()

    def follow_public(self, address):
        page = (self.public / "404.html").read_text(encoding="utf-8")
        script = next(s for s in re.findall(r"<script>(.*?)</script>", page, re.S) if "location.replace" in s)
        program = (f"const location=new URL({json.dumps('https://heren11.nl' + address)});"
                   f"location.replace=to=>console.log(to);{script}")
        return subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True).stdout.strip()

    def test_team_site_build_checks_xss_and_legacy_redirects(self):
        self.assertIn("MOVE 3", self.page(f"matches/{MATCH}"))
        self.assertIn(f'data-shirt="{PLAYER}"', self.page(f"team/{PLAYER}"))
        for path, link in (("matches", f"/matches/{MATCH}/"), ("weeks", f"/weeks/{WEEK.lower()}/"),
                           ("team", f"/team/{PLAYER}/"), ("", f"/weeks/{WEEK.lower()}/")):
            self.assertIn(f'href="{link}"', self.page(path), path or "home")
        self.assertIn('href="/matches/2017474/poster/"', self.page("matches/2017474"))
        self.assertFalse((self.site / f"matches/{MATCH}/poster").exists())  # no stored contacts, no picture
        self.assertIn(f'href="/matches/{BARE}/"', self.page(""))
        self.assertNotIn(f"/matches/{BARE}/poster/", self.page(""))
        self.assertNotIn("102", re.findall(r'data-shirt="(\d+)"', self.page("matches/2017474")))
        # Later matches do not change the review of the first half.
        self.assertNotIn("MOVE 3, 22", self.page("half-season"))
        week_page = self.page(f"weeks/{WEEK.lower()}")
        self.assertNotIn("<img", week_page)
        self.assertIn("<strong>&lt;img src=x onerror=alert(1)&gt;</strong> &amp; <b class=\"n\">a &lt; b</b>", week_page)

        for old, new in (
                ("/studio.html?lang=en#squad", "/team/?lang=en#players"),
                ("/reports/2026-27/2026-W52/report.html?lang=en#next-match", "/weeks/2026-w52/?lang=en#next-match"),
                ("/matches/2026-27/2017479/report.html#player-243", "/matches/2017479/#player-243"),
                ("/team/45/index.html?lang=en", "/team/54/?lang=en")):
            with self.subTest(old=old):
                self.assertEqual(self.follow(old), new)

        players = sm.parse_profile(self.root / "team-profile.md")
        problems = check_site.check_site(self.site, (REPO / "website/legacy-urls.txt").read_text().split(),
                                         listed=[n for p in players for n in p["numbers"]],
                                         restricted=check_site.restricted_matches(self.root))
        self.assertEqual(problems, [])

    def test_public_site_zero_private_leaks_and_safe_404_redirects(self):
        self.assertEqual(check_site.check_public(self.public), [])
        page = (self.public / "index.html").read_text(encoding="utf-8")
        for shown in ("Zaanstad HS 6", "MOVE 3", "https://team.heren11.nl/"):
            self.assertIn(shown, page)
        self.assertIn("Победа 3–2: MOVE 3", page)
        files = "".join(p.read_text(encoding="utf-8") for p in self.public.rglob("*") if p.suffix in (".html", ".css", ".txt"))
        self.assertIn('href="https://www.youtube.com/watch?v=GFtkDHZ07lw"', page)
        self.assertNotIn("<iframe", page)  # nothing loads from YouTube before a tap
        for private in (PLAN, "onerror", "side-out", f">{PLAYER}<"):
            self.assertNotIn(private, files)
        for address in ("/weeks/2026-w52/?lang=en#next-match", "/matches/2017479/#player-243", "/train/", "/card", "/coach/", "/half-season/"):
            with self.subTest(address=address):
                self.assertEqual(self.follow_public(address), "https://team.heren11.nl" + address)
        for address in ("/nothing/", "/teams.php", "//example.org/"):
            self.assertEqual(self.follow_public(address), "")


if __name__ == "__main__":
    unittest.main()
