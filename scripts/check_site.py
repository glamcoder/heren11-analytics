#!/usr/bin/env python3
"""Check the built team site and public site before they are published. Standard library only.

CI and the Pages workflow run this on the same build; any problem stops both deploys
and the live sites stay as they are. Usage: check_site.py [_site [_site_public]]
"""
import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from site_model import SiteModelError, parse_profile

REPO = Path(__file__).resolve().parent.parent
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BROKEN = re.compile(r"\b(?:NaN|undefined|null|Infinity)\b|\[object ")
CYRILLIC = re.compile(r"[А-Яа-яЁё]")
# Attributes a visitor sees or hears.
SPOKEN = ("aria-label", "title", "alt", "placeholder")
# All that the public site may hold, and the only other sites it links to.
PUBLIC_PAGES = {"index.html", "404.html"}
PUBLIC_FILES = {".nojekyll", "robots.txt", "favicon.svg"}
PUBLIC_ASSETS = {".css", ".woff", ".woff2"}
PUBLIC_LINKS = {"team.heren11.nl", "www.volleybal.nl", "www.youtube.com"}


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.assets, self.texts, self.styles, self.spoken = set(), [], [], [], [], []
        self.shirts, self.rates, self.redirect = set(), 0, None
        self.robots, self.languages, self._stack = "", {"ru": 0, "en": 0}, []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        classes = a.get("class", "").split()
        language = next((c for c in ("ru", "en") if c in classes), None)
        if language:
            self.languages[language] += 1
        if tag not in VOID:
            self._stack.append((tag, language))
        self.ids.update(a[k] for k in ("id", "name") if a.get(k) and (k == "id" or tag == "a"))
        if "data-shirt" in a:
            self.shirts.add(a["data-shirt"])
        self.rates += "data-rates" in a
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
        elif tag == "link" and "href" in a:
            self.assets.append(a["href"])
        elif tag in ("script", "img", "source") and "src" in a:
            self.assets.append(a["src"])
        if tag == "meta" and a.get("name") == "robots":
            self.robots = a.get("content", "")
        if tag == "meta" and a.get("http-equiv") == "refresh":
            self.redirect = a.get("content", "").partition("url=")[2]
            self.links.append(self.redirect)
        self.styles.append(a.get("style", ""))
        for key in SPOKEN:
            if a.get(key):
                self.spoken.append((a[key], bool(a.get("data-label-ru") and a.get("data-label-en"))))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                return

    def handle_data(self, data):
        if data.strip() and not any(t in ("script", "style", "title") for t, _ in self._stack):
            language = next((lang for _, lang in reversed(self._stack) if lang), None)
            self.texts.append((language, " ".join(data.split())))


def target_file(site, page_url, link):
    """File and anchor behind an internal link, or None for an external one."""
    parts = urlsplit(urljoin("https://site.invalid" + page_url, link))
    if parts.netloc != "site.invalid" or parts.scheme != "https":
        return None
    path = site / unquote(parts.path).lstrip("/")
    return (path / "index.html" if parts.path.endswith("/") or path.is_dir() else path), unquote(parts.fragment)


def check_bilingual(page):
    problems = []
    if not page.languages["ru"] or page.languages["ru"] != page.languages["en"]:
        problems.append(f"{page.languages['ru']} Russian and {page.languages['en']} English texts, expected pairs")
    for language, text in page.texts:
        if language != "ru" and CYRILLIC.search(text):
            problems.append(f"Russian text without an English version: {text[:80]!r}")
    for text, translated in page.spoken:
        if CYRILLIC.search(text) and not translated:
            problems.append(f"label without an English version: {text[:80]!r}")
    return problems


def check_matches(site, pages, listed, restricted):
    """Independent look at two rules of the model: substitutes and restricted matches."""
    problems = []
    for path, page in pages.items():
        url = "/" + path.relative_to(site).as_posix()
        extra = sorted(page.shirts - {str(n) for n in listed})
        if extra:
            problems.append(f"{url}: player {extra[0]} is not in team-profile.md")
        if page.rates and path.parent.name in restricted and path.parent.parent.name == "matches":
            problems.append(f"{url}: team rates on a restricted match")
    return problems


def restricted_matches(root):
    """Ids without season_rate_aggregation, in current statistics or in the published review."""
    found = set()
    for path in root.glob("data/*/matches/*/statistics.json"):
        team = json.loads(path.read_text(encoding="utf-8"))["team"]
        if not (root / f"reports/{path.parts[-4]}/matches/{path.parent.name}.json").is_file() \
                and not team["analytical_eligibility"]["season_rate_aggregation"]:
            found.add(path.parent.name)
    for path in root.glob("reports/*/matches/*.json"):
        if not json.loads(path.read_text(encoding="utf-8"))["metrics"]["analytical_eligibility"]["season_rate_aggregation"]:
            found.add(path.stem)
    return found


def check_site(site, old_urls, listed=(), restricted=()):
    """All problems of a built site as "page: problem" lines."""
    site, problems = Path(site), []
    pages = {p: Page(p.read_text(encoding="utf-8")) for p in sorted(site.rglob("*.html"))}
    if not (site / ".nojekyll").is_file():
        problems.append(".nojekyll is missing")
    for url in old_urls:
        page = pages.get(site / url.lstrip("/"))
        if page is None:
            problems.append(f"{url}: published address is gone")
        elif url != "/index.html" and not page.redirect:
            problems.append(f"{url}: published address does not lead to its new page")
    for path, page in pages.items():
        url = "/" + path.relative_to(site).as_posix()
        found = []
        if "noindex" not in page.robots:
            found.append("noindex is missing")
        found += [f"broken value in text: {text[:80]!r}" for _, text in page.texts if BROKEN.search(text)]
        found += [f"broken value in style: {style[:80]!r}" for style in page.styles if BROKEN.search(style)]
        for link in page.links + page.assets:
            target = target_file(site, url, link)
            if target is None:
                continue
            file, anchor = target
            if not file.is_file():
                found.append(f"link to a missing page: {link}")
            elif anchor and file in pages and anchor not in pages[file].ids:
                found.append(f"link to a missing anchor: {link}")
        found += check_bilingual(page)
        found += [f"loads a file from another site: {a}" for a in page.assets
                  if not a.startswith("data:") and target_file(site, url, a) is None]
        problems += [f"{url}: {problem}" for problem in dict.fromkeys(found)]
    return problems + check_matches(site, pages, listed, restricted)


def check_public(site):
    """The public site passes the same checks and holds nothing from the team site."""
    site, problems = Path(site), check_site(site, ())
    for path in sorted(p for p in site.rglob("*") if p.is_file()):
        name = path.relative_to(site).as_posix()
        if name not in PUBLIC_PAGES | PUBLIC_FILES and not (name.startswith("_astro/") and path.suffix in PUBLIC_ASSETS):
            problems.append(f"/{name}: does not belong on the public site")
    for name in sorted(PUBLIC_PAGES):
        if not (site / name).is_file():
            problems.append(f"/{name}: public page is missing")
            continue
        page = Page((site / name).read_text(encoding="utf-8"))
        if page.shirts or page.rates:
            problems.append(f"/{name}: players or team rates on the public site")
        for link in page.links:
            host = urlsplit(link).netloc
            if host and host not in PUBLIC_LINKS:
                problems.append(f"/{name}: the public site must not link to {host}")
    return problems


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("site", nargs="?", type=Path, default=REPO / "_site")
    p.add_argument("public", nargs="?", type=Path, default=REPO / "_site_public")
    a = p.parse_args(argv)
    old_urls = (REPO / "website/legacy-urls.txt").read_text(encoding="utf-8").split()
    try:
        listed = [n for player in parse_profile(REPO / "team-profile.md") for n in player["numbers"]]
    except SiteModelError as exc:
        print(f"SITE_CHECK: {exc}", file=sys.stderr)
        return 1
    problems = check_site(a.site, old_urls, listed=listed, restricted=restricted_matches(REPO))
    problems += [f"public site {problem}" for problem in check_public(a.public)]
    for problem in problems:
        print(f"SITE_CHECK: {problem}", file=sys.stderr)
    pages, public = (len(list(site.rglob("*.html"))) for site in (a.site, a.public))
    print(f"SITE_CHECK: {len(problems)} problems in {pages} pages of the team site and {public} of the public site")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
