#!/usr/bin/env python3
"""Build the validated JSON view model that the Astro website renders.

Every data rule of the website lives here (docs/decisions/0006). Components
only format what this file emits. Standard library only.

Two sources never mix:
- published reports use their own metrics and inputs pinned at source_revision;
- season pages (home, league, team, players) use the current data products.
"""
import argparse
import datetime as dt
import json
import math
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import player_stats
import report_facts as facts
import report_storage
import roster as roster_mod
import storage
import team_sheet
from report_verify import verify_match, verify_week
from score_flow_insights import PHASES as SCORE_PHASE_LIMITS, insights as compute_insights

TEAM = "Spaarnestad HS 11"
SCHEMA_VERSION = 1
ZONE = ZoneInfo("Europe/Amsterdam")
CLOSE_SET_MARGIN = 3
# A trend needs both rates to move by this many percentage points in one direction.
TREND_STEP = 2
SCORE_PHASES = ("opening", "middle", "closing")
# A reason for a lost set is shown only when it is this large (docs/report-guide.md, section 2).
REASON_POINTS = 3  # points below our usual number on receive or serve
REASON_RUN = 4  # points in a row
REASON_ROTATION = 4  # points lost minus points won
REASON_COVERAGE = 0.85  # logged share of a set that a receive, serve or rotation reason needs
FIRST_TO = 8
ROTATIONS = ("R1", "R2", "R3", "R4", "R5", "R6")
ROLE_KEYWORDS = (("setter", "setter"), ("outside hitter", "outside"), ("mid blocker", "middle"),
                 ("diagonal", "opposite"), ("libero", "libero"))
# Published rate names grouped into the three dots of the design. A skill that
# is not listed (block) has observed contacts only and never a rate.
SKILL_BUCKETS = {
    "serve": (("ace",), ("in_play",), ("error",)),
    "reception": (("positive",), ("difficult",), ("error",)),
    "attack": (("kill",), ("continued",), ("error", "blocked_terminal")),
    "set": (("playable",), ("limited",), ("error",)),
    "dig": (("controlled",), ("difficult",), ("error",)),
    "block": ((), (), ()),
}
# Skills whose tags are mostly the contacts that ended a rally: shown as counts of all tagged contacts, never as a rate.
COUNTED = {"attack": (("kill",), ("continued",), ("error", "blocked_terminal")), "block": (("point",), ("touch",), ("error",))}
# Row labels of the target table in weekly reports. Other rows are shown in the report only.
TARGET_LABELS = {"sideout": r"side-out$", "recovery": r"immediate recovery\b", "breakpoint": r"break-point$",
                 "run": r"(?:max(?:imum)? )?conceded run\b"}
# Fields that must never appear for a match without season_rate_aggregation.
RATE_FIELDS = ("rates", "phases", "opponent_serve_turns", "rotations")
_MD_LINK = re.compile(r"(\[[^\]]+\]\()([^)\s]+)(\))")
_VIDEO = re.compile(r"https://www\.youtube\.com/watch\?v=[\w-]{11}")
_ROW = re.compile(r"^\|(.+)\|\s*$")


class SiteModelError(ValueError):
    """The inputs cannot be published; the message names the match, week or file."""


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SiteModelError(f"Cannot read {path}: {exc}") from exc


NO_RESULT = "no_result"  # our own status: Nevobo says played, but gives no usable result


def match_id_of(row):
    mid = str(row.get("url") or "").rstrip("/").rsplit("/", 1)[-1]
    if not mid.isdecimal():
        raise SiteModelError(f"Nevobo row without a match id: {row.get('title') or row}")
    return mid


# --- inputs -----------------------------------------------------------------

def table_rows(text, heading, path):
    """Body rows of the first Markdown table below a heading."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(rf"#+\s+{re.escape(heading)}", line)), None)
    if start is None:
        raise SiteModelError(f"{path}: section {heading!r} is missing")
    rows = []
    for line in lines[start + 1:]:
        found = _ROW.match(line.strip())
        if found:
            rows.append([c.strip() for c in found.group(1).split("|")])
        elif rows or line.startswith("#"):
            break
    if len(rows) < 3:
        raise SiteModelError(f"{path}: section {heading!r} has no table")
    return rows[2:]


def parse_profile(path):
    """The player list. One table row is one player, also with several shirts ("45, 54")."""
    players, seen = [], set()
    for row in table_rows(Path(path).read_text(encoding="utf-8"), "Shirt numbers and positions", path):
        if len(row) < 2 or not re.fullmatch(r"\d+(\s*,\s*\d+)*", row[0]):
            raise SiteModelError(f"{path}: cannot read shirt numbers {row[0]!r}")
        numbers = [int(n) for n in row[0].split(",")]
        repeated = [n for n in numbers if n in seen or numbers.count(n) > 1]
        if repeated:
            raise SiteModelError(f"{path}: shirt {repeated[0]} is listed twice")
        seen.update(numbers)
        # Notes after ";" or "(" describe exceptions, not the position.
        role_text = re.split(r"[;(]", row[1].lower())[0]
        role = next((key for word, key in ROLE_KEYWORDS if word in role_text), "unlisted")
        players.append({"numbers": numbers, "role": role, "captain": "captain" in row[1].lower()})
    return players


def player_index(players):
    return {n: i for i, p in enumerate(players) for n in p["numbers"]}


def parse_formations(path):
    """Receive and serve coordinates from the owner-confirmed rotation reference."""
    text = Path(path).read_text(encoding="utf-8")
    out = {}
    for key, heading in (("receive", "Receive"), ("serve", "Serve")):
        for name, cells in table_rows(text, heading, path):
            spots = [{"role": role, "x": int(x), "y": int(y)}
                     for role, x, y in re.findall(r"([A-Z]+\d?)\s*\((\d+)\s*,\s*(\d+)\)", cells)]
            if len(spots) != 6:
                raise SiteModelError(f"{path}: {heading} {name} must place 6 roles, found {len(spots)}")
            out.setdefault(name, {})[key] = spots
    if set(out) != set(ROTATIONS) or any(set(v) != {"receive", "serve"} for v in out.values()):
        raise SiteModelError(f"{path}: expected receive and serve formations for R1-R6")
    return out


def pinned_file(root, revision, *paths):
    """Bytes of the first path that exists at a report's source_revision, else None."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True)
    if git("cat-file", "-e", f"{revision}^{{commit}}").returncode:
        raise SiteModelError(f"source_revision {revision} is not in this clone; use the full git history")
    for path in paths:
        found = git("show", f"{revision}:{path}")
        if found.returncode == 0:
            return found.stdout
    return None


# --- links in frozen report text ---------------------------------------------

_OLD_PAGES = (
    (re.compile(r"/reports/\d{4}-\d{2}/(\d{4})-W(\d{2})/report\.html"), r"/weeks/\1-w\2/"),
    (re.compile(r"/(?:matches|match-reviews)/\d{4}-\d{2}/(\d+)/report\.html"), r"/matches/\1/"),
    (re.compile(r"/(?:index|studio)\.html|/"), "/"),
    # Addresses of this site pass through. Pages that do not exist lose the link when rendered.
    (re.compile(r"/((?:weeks|matches|team)(?:/[\w-]+)?|train|league|card)"), r"/\1/"),
)


def new_href(href, old_page):
    """Address on this site for a link in report text. External links and #anchors stay."""
    parts = urlsplit(href)
    if parts.scheme or parts.netloc or not parts.path:
        return href
    path = posixpath.normpath(posixpath.join(posixpath.dirname(old_page), parts.path))
    tail = (f"?{parts.query}" if parts.query else "") + (f"#{parts.fragment}" if parts.fragment else "")
    for pattern, target in _OLD_PAGES:
        found = pattern.fullmatch(path)
        if found:
            return found.expand(target) + tail
    raise SiteModelError(f"{old_page}: link {href!r} has no page on the new site")


def translate_links(value, old_page):
    if isinstance(value, dict):
        return {k: new_href(v, old_page) if k == "href" else translate_links(v, old_page) for k, v in value.items()}
    if isinstance(value, list):
        return [translate_links(v, old_page) for v in value]
    if isinstance(value, str):
        return _MD_LINK.sub(lambda m: m[1] + new_href(m[2], old_page) + m[3], value)
    return value


# --- players in one match -----------------------------------------------------

def check_one_shirt(numbers, index, label):
    """Two shirts of one player in one match is a data error, never two players."""
    worn = {}
    for n in sorted(set(numbers)):
        if n in index:
            worn.setdefault(index[n], []).append(n)
    for shirts in worn.values():
        if len(shirts) > 1:
            raise SiteModelError(f"{label}: shirts {' and '.join(map(str, shirts))} belong to one player "
                                 "in team-profile.md but are both in this match")


def skill_view(skill, name, allowed):
    """Rate-eligible counts only. Outcome counts also hold ineligible contacts."""
    observed = skill.get("observed_attempts") or 0
    # Block outcomes are never rated on the site, also when the source has rates for them.
    rates = skill.get("rates") if allowed and any(SKILL_BUCKETS[name]) else None
    # A frozen review can lack an outcome that was added later.
    count = lambda k: rates[k]["numerator"] if k in rates else 0  # noqa: E731
    good, play, bad = (sum(map(count, keys)) if rates else 0 for keys in SKILL_BUCKETS[name])
    rated = (skill.get("eligible_attempts") or 0) if rates else 0
    if good + play + bad != rated:
        raise SiteModelError(f"{name}: outcomes {good + play + bad} do not add up to {rated} rated actions")
    detail = {k: count(k) for keys in SKILL_BUCKETS[name] for k in keys if k in rates} if rates else {}
    view = {"observed": observed, "rated": rated, "good": good, "play": play, "bad": bad, "outcomes": detail}
    if name in COUNTED:
        view["counted"] = [sum((skill.get("outcomes") or {}).get(k, 0) for k in keys) for keys in COUNTED[name]]
    return view


def match_players(analysis, index, label):
    """Listed players of one match. Substitutes are dropped here and counted nowhere."""
    if not analysis:
        return None
    data = analysis["players"]
    check_one_shirt([p["number"] for p in data["players"]], index, label)
    out = []
    for p in sorted(data["players"], key=lambda p: p["number"]):
        if p["number"] not in index:
            continue
        unknown = set(p["skills"]) - set(SKILL_BUCKETS)
        if unknown:
            raise SiteModelError(f"{label}: unknown skill {sorted(unknown)[0]!r} for shirt {p['number']}")
        try:
            skills = {k: skill_view(v, k, data["performance_allowed"]) for k, v in p["skills"].items()}
        except SiteModelError as exc:
            raise SiteModelError(f"{label}, shirt {p['number']}: {exc}") from exc
        skills = {k: v for k, v in skills.items() if v["observed"]}
        out.append({"number": p["number"], "skills": skills, "rated": sum(v["rated"] for v in skills.values()),
                    "observed": sum(v["observed"] for v in skills.values())})
    return {"list": out, "rated_actions": sum(p["rated"] for p in out)}


def roster_view(doc, index, label):
    """Registered players in the team profile; the match form itself may list more."""
    if doc is None:
        return None
    listed = roster_mod.by_number(doc)
    check_one_shirt(listed, index, label)
    return [{"number": n, "libero": e["libero"], "captain": e["captain"]}
            for n, e in sorted(listed.items()) if n in index]


# --- one match ----------------------------------------------------------------

def rate(value):
    return {"won": value["won"], "attempts": value["attempts"]} if value else None


def rates_view(m):
    return {"sideout": rate(m.get("sideout")), "breakpoint": rate(m.get("breakpoint")),
            "recovery": rate(m.get("next_sideout_after_lost_serve"))}


def phases_view(phases):
    return {name: {k: rate(phases[name][k]) for k in ("sideout", "breakpoint")} for name in SCORE_PHASES}


def board_paths(events):
    """Scoreboard scores as recorded, cut at every correction or skipped point. Nothing is joined."""
    paths = []
    for score in events:
        last = paths[-1][-1] if paths else None
        if last and sorted([score[0] - last[0], score[1] - last[1]]) == [0, 1]:
            paths[-1].append(score)
        else:
            paths.append([score])
    return paths


def set_flow(raw, card):
    """Score path as drawn: one segment per stretch of logged rallies, starting at its score
    before the first rally. `board` holds what the scoreboard showed across unlogged stretches.
    It is never bent towards the reference score: a different ending stays visible as such."""
    segments, last = [], None
    for r in raw["score_timeline"]:
        if last is None or sum(r["before"]) != sum(last):
            segments.append([r["before"]])
        segments[-1].append(r["after"])
        last = r["after"]
    final, gaps = raw.get("observed_score", raw["official_score"]), []
    bounds = [[0, 0], *(p for s in segments for p in (s[0], s[-1])), final]
    events = [e["after"] for e in card["timeline"]] if card else []
    for i in range(0, len(bounds), 2):
        start, end = bounds[i], bounds[i + 1]
        if sum(end) <= sum(start):
            continue
        # The last stretch keeps every later board entry, also beyond the reference score.
        open_end = i + 2 == len(bounds)
        inside = [e for e in events if sum(e) >= sum(start) and (open_end or sum(e) <= sum(end))]
        gaps.append({"from": start, "to": end, "board": board_paths(inside)})
    return {"segments": segments, "unlogged": gaps}


def set_view(raw, ins, eligible, rotations=None):
    rotation = {row[0]: row[2] for row in (rotations or {}).get("rows", [])}
    out = {
        "number": raw["set"], "nevobo": raw["official_score"],
        "score": raw.get("observed_score", raw["official_score"]),
        "logged": raw["logged_rallies"], "expected": raw["logged_rallies"] + raw["missing_rallies"],
        "flow": set_flow(raw, ins.get("scorecard")),
        "board_final": (ins.get("scorecard") or {}).get("scorecard_final"),
        # [rally, us, them, who serves, who wins, our rotation]
        "rallies": [[r["rally"], *r["after"], r["serving"], r["winner"], rotation.get(r["rally"])]
                    for r in raw["score_timeline"]],
        "runs": [{k: r[k] for k in ("side", "length", "lower_bound", "from_rally", "to_rally", "before", "after")}
                 for r in ins["runs"]],
    }
    if eligible:
        out["rates"] = rates_view(raw)
        out["phases"] = phases_view(ins["by_score_phase"])
        out["opponent_serve_turns"] = ins["opponent_serve_turns"]
    return out


def rotation_context(rotations):
    """How each set started and where the rotation was confirmed. Descriptive: no wins, no attempts."""
    if not rotations:
        return None
    provenance, coverage = rotations["anchor_provenance"], rotations["coverage"]
    return {"known": coverage["known_rotation"], "rallies": coverage["official_rallies"], "sets": [{
        "number": int(n), "first_server": (provenance[n].get("first_server") or {}).get("team"),
        "start": (provenance[n].get("start_rotation") or {}).get("label"),
        "checkpoints": [{"rotation": c["label"], "rally": c["rally"]} for c in provenance[n].get("checkpoints") or []],
    } for n in sorted(provenance, key=int)]}


def analysis_view(m, ins, player_analysis, index, label):
    """Video analysis of one match. Withheld rates are absent, not flagged."""
    eligible = m["analytical_eligibility"]["season_rate_aggregation"] is True
    by_set = {s["set"]: s for s in ins["sets"]}
    rotations = (player_analysis or {}).get("rotations") if eligible else None
    sets = [set_view(s, by_set[s["set"]], eligible, (rotations or {}).get("sets", {}).get(str(s["set"])))
            for s in m["sets"]]
    conceded = [{"set": s["number"], **r} for s in sets for r in s["runs"] if r["side"] == "them"]
    out = {
        "restricted": not eligible, "logged": m["logged_rallies"], "expected": m["expected_rallies"],
        "sets": sets, "longest_conceded_run": max(conceded, key=lambda r: r["length"], default=None),
        "players": match_players(player_analysis, index, label),
        "rotation_context": rotation_context((player_analysis or {}).get("rotations")),
    }
    if eligible:
        out["rates"] = rates_view(m)
        out["phases"] = phases_view(ins["by_score_phase"])
        if rotations and rotations["eligibility"]["rates_allowed"]:
            out["rotations"] = {name: {
                "sideout": {"won": r["receive_won"], "attempts": r["receive_attempts"]},
                "breakpoint": {"won": r["serve_won"], "attempts": r["serve_attempts"]},
            } if r else None for name, r in rotations["per_rotation"].items()}
    return out


def pinned_insights(root, metrics, revision):
    """Score-flow facts with the scoreboard log the report's author had."""
    gid = metrics.get("overlay_game_id")
    raw = pinned_file(root, revision, f"data/overlay/game-{gid}.json") if type(gid) is int else None
    if raw is None:
        return compute_insights(metrics)
    with tempfile.TemporaryDirectory(prefix="hs11-overlay-") as temp:
        (Path(temp) / f"game-{gid}.json").write_bytes(raw)
        return compute_insights(metrics, overlay_dir=Path(temp))


def stats_view(read, analysis, index, roles, label):
    """Counts per set, or None when an input is missing or belongs to other statistics.

    read(name) gives the bytes of a match file, so a review uses the files it was written from."""
    raw = {name: read(name) for name in ("rallies.csv", "player-actions.json", "team-sheet.json", "anchors.json")}
    if not raw["rallies.csv"] or not raw["player-actions.json"]:
        return None
    sheet, anchors = (json.loads(raw[n]) if raw[n] else None for n in ("team-sheet.json", "anchors.json"))
    try:
        if sheet:
            team_sheet.validate(sheet)
        return player_stats.match_stats(raw["rallies.csv"], raw["player-actions.json"], sheet, anchors, analysis, index, roles)
    except team_sheet.SheetError as exc:
        raise SiteModelError(f"{label}: {exc}") from exc


def review_view(root, folder, index, roles):
    """A published review: frozen metrics, frozen inputs, current link targets."""
    meta, season, mid = read_json(folder / "metadata.json"), folder.parent.name, folder.name
    metrics = verify_match(folder, meta)
    editorial, revision = read_json(folder / "editorial.json"), meta["source_revision"]
    label = f"review {mid}"
    raw = pinned_file(root, revision, f"data/{season}/matches/{mid}/roster.json", f"data/rosters/{season}/{mid}.json")
    editorial = translate_links(editorial, f"/matches/{season}/{mid}/report.html")
    if "players" in editorial:
        notes = editorial["players"]["notes"]
        editorial["players"]["notes"] = {n: v for n, v in notes.items() if int(n) in index}
    analysis = analysis_view(metrics, pinned_insights(root, metrics, revision), metrics.get("player_analysis"), index, label)
    return {
        "stats": None if analysis["restricted"] else stats_view(
            lambda name: pinned_file(root, revision, f"data/{season}/matches/{mid}/{name}"),
            metrics.get("player_analysis"), index, roles, label),
        "metrics": metrics, "roster": roster_view(roster_mod.validate(json.loads(raw), mid), index, label) if raw else None,
        "analysis": analysis,
        "view": {"edition": meta.get("edition", "original"), "source_revision": revision,
                 "evidence_cutoff": meta.get("evidence_cutoff"), "editorial": editorial},
    }


def match_video(folder):
    """The public recording on YouTube, from the accepted export."""
    path = folder / "manifest.json"
    url = read_json(path).get("youtube_url") if path.is_file() else None
    if url and not _VIDEO.fullmatch(url):
        raise SiteModelError(f"{path}: youtube_url must look like https://www.youtube.com/watch?v=...")
    return url


def current_match(root, season, mid, index, roles, warnings):
    """Match form, current published statistics and counts per set; None where there is no video."""
    folder = root / "data" / season / "matches" / mid
    form = roster_view(roster_mod.load_path(folder / "roster.json", mid), index, f"match {mid}")
    if not (folder / "statistics.json").is_file():
        return form, None, None, None
    doc = read_json(folder / "statistics.json")
    team, players = doc["team"], doc["player_analysis"]
    if team["match_id"] != mid or team["season"] != season:
        raise SiteModelError(f"{folder}/statistics.json belongs to another match")
    if players and storage.player_inputs_stale(folder, doc):
        warnings.append(f"match {mid}: player statistics are older than their inputs and are left out")
        players = None
    ins = compute_insights(team, overlay_dir=root / "data/overlay")
    analysis = analysis_view(team, ins, players, index, f"match {mid}")

    def read(name):
        return (folder / name).read_bytes() if (folder / name).is_file() else None
    stats = None if analysis["restricted"] else stats_view(read, players, index, roles, f"match {mid}")
    return form, team, analysis, stats


def usable_feeds(normalized, warnings):
    """Nevobo rows the site can show. One odd row must never stop every later deploy."""
    def raw_id(row):
        return str(row.get("url") or "").rstrip("/").rsplit("/", 1)[-1]

    out, seen = dict(normalized), set()
    league = {raw_id(row) for name in ("results", "fixtures") for row in normalized[name]}
    for name in ("results", "fixtures", "hs11_results", "hs11_fixtures"):
        out[name] = []
        for row in normalized[name]:
            problem, mid = None, raw_id(row)
            if mid not in league:  # friendlies and cup matches are not on the site
                continue
            if not mid.isdecimal():
                problem, mid = "has no match id and is left out", row.get("title")
            elif not row.get("home") or not row.get("away"):
                problem = "has no readable teams and is left out"
            else:
                if row["status"] == "gespeeld" and facts.nevobo_points(row.get("home_sets"), row.get("away_sets")) is None:
                    problem = f"has no possible result ({row.get('home_sets')}-{row.get('away_sets')}) and waits for one"
                    row = {k: v for k, v in row.items() if k not in ("home_sets", "away_sets", "set_scores")}
                    row["status"] = NO_RESULT
                out[name].append(row)
            if problem and (mid, problem) not in seen:
                seen.add((mid, problem))
                warnings.append(f"match {mid}: the Nevobo row {problem}")
    return out


def build_matches(root, season, normalized, reviews, index, roles, now, warnings):
    """League matches, oldest first. Results and league points come from Nevobo.

    Also returns the reviews whose result is no longer in the Nevobo data."""
    league_results = {match_id_of(r) for r in normalized["results"]}
    league_fixtures = {match_id_of(f) for f in normalized["fixtures"]}
    rows = {}
    for kind, ids in (("fixtures", league_fixtures), ("results", league_results)):
        for row in normalized[f"hs11_{kind}"]:
            if match_id_of(row) in ids:  # friendlies and cup matches are not league matches
                previous = rows.get(match_id_of(row), {})
                rows[match_id_of(row)] = {**previous, **row}
    out, current, withdrawn = [], {}, {}
    for mid, row in sorted(rows.items(), key=lambda x: (x[1]["date"], x[0])):
        home = row["home"] == TEAM
        played = row["status"] == "gespeeld" and type(row.get("home_sets")) is int
        match = {"id": mid, "season": season, "date": row["date"], "home": home,
                 "opponent": row["away"] if home else row["home"], "hall": facts.short_venue(row.get("venue")) or None,
                 "address": row.get("venue"), "preview": None,
                 "nevobo_url": row["url"], "result": None, "nevobo_sets": None, "sets": None, "season_sets": None,
                 "league_points": None, "roster": None, "analysis": None, "review": None, "newer_data": False, "lost_sets": [],
                 "result_corrected": False, "withdrawn": False, "stats": None,
                 "video": match_video(root / "data" / season / "matches" / mid)}
        if played:
            result = [row["home_sets"], row["away_sets"]]
            sets = row.get("set_scores") or []
            match["result"] = result if home else result[::-1]
            match["nevobo_sets"] = [s if home else s[::-1] for s in sets]
            match["league_points"] = facts.nevobo_points(*match["result"])
        form, team, analysis, stats = current_match(root, season, mid, index, roles, warnings)
        review = reviews.pop(mid, None)
        if review and not played:
            withdrawn[mid] = review
            continue
        if analysis and not played:
            warnings.append(f"match {mid}: there are statistics but no Nevobo result; they are left out")
            team = analysis = stats = None
        # A later Nevobo correction must not block every other page. The result follows
        # Nevobo, and work based on the old result is withheld or marked until it is redone.
        if team and team["official_result"] != match["result"]:
            warnings.append(f"match {mid}: statistics have result {team['official_result']}, Nevobo has "
                            f"{match['result']}; the statistics are left out until they are regenerated")
            team = analysis = stats = None
        if review and review["metrics"]["official_result"] != match["result"]:
            warnings.append(f"match {mid}: the review has result {review['metrics']['official_result']}, "
                            f"Nevobo has {match['result']}; revise the review")
            match["result_corrected"] = True
        # Season pages use the current set scores, a published review its own.
        sets_now = (team or {}).get("observed_set_scores") or match["nevobo_sets"]
        current[mid] = {"form": form, "analysis": analysis, "sets": sets_now, "stats": stats}
        match["sets"] = match["season_sets"] = sets_now
        match["roster"], match["analysis"], match["stats"] = form, analysis, stats
        if review:
            match.update(roster=review["roster"], analysis=review["analysis"], review=review["view"],
                         stats=review["stats"], sets=review_sets(review["metrics"]))
            match["newer_data"] = analysis is not None and (
                analysis != review["analysis"] or sets_now != match["sets"])
        shown = match["analysis"]
        match["state"] = (
            ("postponed" if row["status"] not in ("gepland", NO_RESULT) else
             "upcoming" if dt.datetime.fromisoformat(row["date"]) > now else "awaiting_result") if not played
            else "score_only" if shown is None else "restricted" if shown["restricted"] else "analysed")
        out.append(match)
    withdrawn.update(reviews)
    for mid in sorted(withdrawn):
        warnings.append(f"match {mid}: Nevobo has no result for this reviewed match; "
                        "its page stays, the season numbers leave it out")
    return out, current, withdrawn


def review_sets(metrics):
    return metrics.get("observed_set_scores") or metrics["official_set_scores"]


def archived_match(mid, review, withdrawn=False):
    """A published review keeps its page after Nevobo drops the match or its result."""
    m = review["metrics"]
    return {"id": mid, "season": m["season"], "date": m["match_date"], "home": m["home"], "opponent": m["opponent"],
            "hall": None, "address": None, "preview": None, "nevobo_url": m.get("official_url"), "result": m["official_result"],
            "nevobo_sets": m["official_set_scores"], "sets": review_sets(m), "season_sets": review_sets(m),
            "league_points": facts.nevobo_points(*m["official_result"]), "roster": review["roster"],
            "analysis": review["analysis"], "review": review["view"], "stats": review["stats"], "video": None, "newer_data": False, "lost_sets": [],
            "result_corrected": False, "withdrawn": withdrawn,
            "state": "restricted" if review["analysis"]["restricted"] else "analysed"}


# --- season pages (current data) ----------------------------------------------

def add(rates):
    rates = [r for r in rates if r]
    return {"won": sum(r["won"] for r in rates), "attempts": sum(r["attempts"] for r in rates)}


def record_view(matches, current):
    sets = [s for m in matches for s in current[m["id"]]["sets"]]
    close = [a > b for a, b in sets if abs(a - b) <= CLOSE_SET_MARGIN]
    return {"match_ids": [m["id"] for m in matches],
            "wins": sum(m["result"][0] > m["result"][1] for m in matches),
            "losses": sum(m["result"][0] < m["result"][1] for m in matches),
            "league_points": sum(m["league_points"] for m in matches),
            "points": [sum(a for a, _ in sets), sum(b for _, b in sets)],
            "close_sets": [sum(close), len(close) - sum(close)]}


def build_trend(rated):
    """First against last fully recorded matches of the season; None below four matches."""
    size = min(3, len(rated) // 2)
    if size < 2:
        return None
    first, last = ({"match_ids": [mid for mid, _ in part],
                    **{k: add(a["rates"][k] for _, a in part) for k in ("sideout", "breakpoint")}}
                   for part in (rated[:size], rated[-size:]))
    if not all(part[k]["attempts"] for part in (first, last) for k in ("sideout", "breakpoint")):
        return None
    steps = [100 * (last[k]["won"] / last[k]["attempts"] - first[k]["won"] / first[k]["attempts"])
             for k in ("sideout", "breakpoint")]
    direction = "up" if min(steps) >= TREND_STEP else "down" if max(steps) <= -TREND_STEP else "unclear"
    return {"direction": direction, "first": first, "last": last}


def rotation_reason(rallies):
    """The one or two rotations with the worst balance in a set. None when it is small or three share it."""
    totals = {}
    for _, _, _, serving, winner, name in rallies:
        if name in ROTATIONS and serving in ("us", "them"):
            won, lost = totals.get(name, (0, 0))
            totals[name] = (won + (winner == "us"), lost + (winner == "them"))
    worst = max((lost - won for won, lost in totals.values()), default=0)
    names = [n for n in ROTATIONS if n in totals and totals[n][1] - totals[n][0] == worst]
    if worst < REASON_ROTATION or len(names) > 2:
        return None
    return {"kind": "rotation", "deficit": worst,
            "rotations": [{"name": n, "won": totals[n][0], "lost": totals[n][1]} for n in names]}


def set_reasons(s, usual):
    """Up to three facts about a lost set: receive or serve, the longest run, the weakest rotation.

    They look at the same points from three sides, so they never add up. `usual` holds the season
    rates, or None for a restricted match: then only the score itself may speak."""
    reasons = []
    rated = usual is not None and s["logged"] >= REASON_COVERAGE * s["expected"]
    if rated:
        short = []
        for kind, name in (("receive", "sideout"), ("serve", "breakpoint")):
            ours, season = s["rates"][name], usual[name]
            if ours["attempts"] and season["attempts"]:
                expected = ours["attempts"] * season["won"] / season["attempts"]
                short.append((expected - ours["won"], {"kind": kind, "won": ours["won"], "attempts": ours["attempts"],
                                                       "usual": round(expected)}))
        gap, reason = max(short, key=lambda x: x[0], default=(0, None))
        if gap >= REASON_POINTS:
            reasons.append(reason)
    theirs = [r for r in s["runs"] if r["side"] == "them" and r["length"] >= REASON_RUN]
    if theirs:
        longest = max(r["length"] for r in theirs)
        reasons.append({"kind": "run", "length": longest, "runs": [
            {k: r[k] for k in ("before", "after", "lower_bound")}
            for r in sorted(theirs, key=lambda r: r["from_rally"]) if r["length"] == longest]})
    rotation = rotation_reason(s["rallies"]) if rated else None
    if rotation:
        reasons.append(rotation)
    return {"number": s["number"], "score": s["score"], "reasons": reasons,
            "video": "none" if not s["logged"] else "full" if rated else "partial"}


def add_lost_sets(matches, rates):
    """Why we lost each set, on every match with video. `rates` are the season totals."""
    for m in matches:
        a = m["analysis"]
        m["lost_sets"] = [set_reasons(s, None if a["restricted"] else rates) for s in a["sets"]
                          if s["score"][0] < s["score"][1]] if a else []


def first_to(sets, points=FIRST_TO):
    """Sets won after we, or they, were first to `points`. A gap before that moment leaves the set out."""
    out = {"us": {"won": 0, "attempts": 0}, "them": {"won": 0, "attempts": 0}}
    for s in sets:
        for i, (_, us, them, *_) in enumerate(s["rallies"], 1):
            if us + them != i:
                break
            if max(us, them) >= points:
                side = out["us" if us > them else "them"]
                side["attempts"] += 1
                side["won"] += s["score"][0] > s["score"][1]
                break
    return out


def points_by_result(sets):
    """Share of points won at the start, middle and end, apart for sets we won and lost."""
    limits = {name: hi for name, _, hi in SCORE_PHASE_LIMITS}
    out = {side: {p: {"won": 0, "attempts": 0} for p in SCORE_PHASES} for side in ("won", "lost")}
    for s in sets:
        side = out["won" if s["score"][0] > s["score"][1] else "lost"]
        for _, us, them, _, winner, _ in s["rallies"]:
            lead = max(us - (winner == "us"), them - (winner == "them"))
            cell = side[next((p for p in SCORE_PHASES if lead <= limits[p]), SCORE_PHASES[-1])]
            cell["attempts"] += 1
            cell["won"] += winner == "us"
    return out


def build_team(matches, current):
    """Season totals. Rates pool only matches with season_rate_aggregation."""
    played = [m for m in matches if m["result"]]
    rated = [(m["id"], current[m["id"]]["analysis"]) for m in played
             if current[m["id"]]["analysis"] and not current[m["id"]]["analysis"]["restricted"]]
    set_scores = [current[m["id"]]["sets"] for m in played]
    recorded = [s for m in played for s in (current[m["id"]]["analysis"] or {"sets": []})["sets"]]
    numbers = range(1, max(map(len, set_scores), default=0) + 1)
    by_set = []
    for n in numbers:
        pairs = [sets[n - 1] for sets in set_scores if len(sets) >= n]
        by_set.append({"number": n, "wins": sum(a > b for a, b in pairs), "played": len(pairs)})
    return {
        "records": {"all": record_view(played, current), "home": record_view([m for m in played if m["home"]], current),
                    "away": record_view([m for m in played if not m["home"]], current), "last5": record_view(played[-5:], current)},
        "by_set": by_set, "trend": build_trend(rated), "rated_match_ids": [mid for mid, _ in rated],
        "form_match_ids": [m["id"] for m in played if current[m["id"]]["form"]],
        "tagged_match_ids": [m["id"] for m in played if (current[m["id"]]["analysis"] or {}).get("players")],
        "rates": {k: add(a["rates"][k] for _, a in rated) for k in ("sideout", "breakpoint", "recovery")},
        "phases": {p: {k: add(a["phases"][p][k] for _, a in rated) for k in ("sideout", "breakpoint")}
                   for p in SCORE_PHASES},
        # Who reached 8 first is score flow, allowed for every recording. Shares of points are team rates.
        "first_to_8": first_to(recorded),
        "points_by_result": points_by_result([s for _, a in rated for s in a["sets"]]),
        "rates_by_match": {mid: a["rates"] for mid, a in rated},
        "rotations_by_match": {mid: a["rotations"] for mid, a in rated if a.get("rotations")},
        "conceded_runs": {m["id"]: {
            **a["longest_conceded_run"], "incomplete": a["logged"] < a["expected"],
        } for m in played for a in [current[m["id"]]["analysis"]] if a and a["longest_conceded_run"]},
    }


def build_players(profile, matches, current):
    """One entry per person. The page uses the shirt worn in most matches."""
    out = []
    for person in profile:
        shirts, appearances = person["numbers"], []
        for m in matches:
            form, analysis = current[m["id"]]["form"], current[m["id"]]["analysis"]
            entry = next((e for e in form or [] if e["number"] in shirts), None)
            seen = next((p for p in ((analysis or {}).get("players") or {}).get("list", [])
                         if p["number"] in shirts), None)
            if entry or seen:
                appearances.append({"match_id": m["id"], "number": (entry or seen)["number"], "on_form": bool(entry),
                                    "libero": bool(entry and entry["libero"]),
                                    "captain": bool(entry and entry["captain"]),
                                    "skills": seen["skills"] if seen else {}, "rated": seen["rated"] if seen else 0})
        worn = [a["number"] for a in appearances]
        # Most matches; a tie goes to the shirt worn last, then to profile order.
        main = max(shirts, key=lambda n: (worn.count(n), max((i for i, w in enumerate(worn) if w == n), default=-1),
                                          -shirts.index(n)))
        totals = {}
        for a in appearances:
            for name, s in a["skills"].items():
                t = totals.setdefault(name, {"observed": 0, "rated": 0, "good": 0, "play": 0, "bad": 0, "outcomes": {}})
                for k in ("observed", "rated", "good", "play", "bad"):
                    t[k] += s[k]
                for k, v in s["outcomes"].items():
                    t["outcomes"][k] = t["outcomes"].get(k, 0) + v
                if "counted" in s:
                    t["counted"] = [a + b for a, b in zip(t.get("counted", [0, 0, 0]), s["counted"])]
        out.append({"number": main, "also": [n for n in shirts if n != main], "role": person["role"],
                    "captain": person["captain"], "matches_on_form": sum(a["on_form"] for a in appearances),
                    "rated": sum(a["rated"] for a in appearances), "skills": totals, "appearances": appearances})
    return out


def build_stats(players, matches, current):
    """Counts of every recorded match of the season, set by set, one line per person."""
    main = {str(n): str(p["number"]) for p in players for n in (p["number"], *p["also"])}
    season = [(m, [{**s, "players": {main[n]: line for n, line in s["players"].items()}} for s in current[m["id"]]["stats"]])
              for m in matches if m["result"] and current[m["id"]]["stats"]]
    counted = [(m["id"], sets) for m, sets in season]
    for p in players:
        p["focus"] = player_stats.focus(p["number"], counted)
    # The winter break splits the season at New Year.
    years = sorted({int(m["season"][:4]) for m, _ in season})
    first = [m["id"] for m, _ in season if int(m["date"][:4]) == years[0]]
    ids = [mid for mid, _ in counted]
    periods = {"season": ids, "first_half": first, "second_half": [i for i in ids if i not in first], "last3": ids[-3:]}
    return {"matches": [{"id": mid, "sets": sets} for mid, sets in counted], "periods": periods}


def place_after(points, team, change):
    """Best and worst place after a result if nobody else plays. Level points share places."""
    new = {t: p + change.get(t, 0) for t, p in points.items()}
    return [1 + sum(p > new[team] for p in new.values()), sum(p >= new[team] for p in new.values())]


def build_previews(matches, analytics, normalized):
    """League facts for the page of a match that is still to be played."""
    points = {r["team"]: r["points"] for r in facts.standings_rows(analytics)}
    results = [r for r in normalized["results"] if r["status"] == "gespeeld"]

    def against(team, other):
        return [[r["home_sets"], r["away_sets"]] if r["home"] == team else [r["away_sets"], r["home_sets"]]
                for r in sorted(results, key=lambda r: r["date"]) if {r["home"], r["away"]} == {team, other}]
    for m in matches:
        opponent = m["opponent"]
        if m["result"] or opponent not in points:
            continue
        outcomes = []
        for us, them in ((4, 0), (3, 1), (3, 2), (2, 3), (1, 3), (0, 4)):
            ours, theirs = facts.nevobo_points(us, them), facts.nevobo_points(them, us)
            outcomes.append({"result": [us, them], "points": [points[TEAM] + ours, points[opponent] + theirs],
                             "place": place_after(points, TEAM, {TEAM: ours, opponent: theirs})})
        shared = [{"team": t, "us": against(TEAM, t), "them": against(opponent, t)}
                  for t in points if t not in (TEAM, opponent)]
        m["preview"] = {
            "outcomes": outcomes, "common": [s for s in shared if s["us"] and s["them"]],
            "opponent_by_set": [{k: s[k] for k in ("number", "wins", "played")}
                                for s in analytics["teams"][opponent]["by_set"]]}


def standings_view(metrics):
    keep = ("pos", "pos_delta", "team", "played", "wins", "losses", "points", "ppm", "sets_won", "sets_lost",
            "rally_for", "rally_against", "rally_diff", "form", "is_ours", "ppm_rank")
    return [{k: r[k] for k in keep} for r in facts.standings_rows(metrics)]


def build_league(analytics, normalized, matches):
    standings = standings_view(analytics)
    if TEAM not in {r["team"] for r in standings}:
        raise SiteModelError(f"{TEAM} is not in the Nevobo standings")
    meetings = {}
    for m in matches:
        meetings.setdefault(m["opponent"], []).append(m["id"])
    results = [r for r in normalized["results"] if r["status"] == "gespeeld"]
    # Every team meets every other team twice.
    season = 2 * (len(standings) - 1)
    projected = {r["team"]: round(r["points"] + max(season - r["played"], 0) * r["points"] / r["played"], 1)
                 if r["played"] else r["points"] for r in standings}
    return {
        "standings": standings, "projected": projected, "matches_per_team": season, "matches_played": len(results), "matches_total": len(results) + len(
            {match_id_of(f) for f in normalized["fixtures"]} - {match_id_of(r) for r in results}),
        "results": [{"id": match_id_of(r), "date": r["date"], "home": r["home"], "away": r["away"],
                     "sets": [r["home_sets"], r["away_sets"]]} for r in sorted(results, key=lambda r: (r["date"], r["url"]))],
        "opponents": {r["team"]: {"meetings": meetings.get(r["team"], []),
                                  "difficulty": (analytics["difficulty"].get(r["team"]) or {}).get("score")}
                      for r in standings if not r["is_ours"]},
    }


# --- weekly reports -------------------------------------------------------------

def widget_data(block, ctx):
    """Numbers for one weekly widget, from the report's own metrics or pinned bundle."""
    name, params, metrics = block["widget"], block.get("params") or {}, ctx["metrics"]
    label = f"week {ctx['week']}, widget {name}"
    rows = {r["team"]: r for r in ctx["rows"]}
    opponent = params.get("opponent") or (ctx["next"] or {}).get("opponent")
    if name in ("set_win_curve", "team_comparison", "set_conversion_table", "point_scenarios"):
        if opponent not in rows or opponent not in metrics["teams"]:
            raise SiteModelError(f"{label}: opponent {opponent!r} is not in the report metrics")
        teams = {"us": TEAM, "them": opponent}
        out = {"opponent": opponent}
        if name in ("set_win_curve", "set_conversion_table"):
            out["sets"] = {side: [{k: s[k] for k in ("number", "wins", "played")} for s in metrics["teams"][t]["by_set"]]
                           for side, t in teams.items()}
        elif name == "point_scenarios":
            out["points"] = {side: rows[t]["points"] for side, t in teams.items()}
        else:
            day = dt.datetime.fromisoformat(ctx["next"]["date"]).date() if ctx["next"] else ctx["monday"]
            split = ("wins", "losses", "rally_diff")
            out["teams"] = {side: {
                **{k: rows[t][k] for k in ("pos", "ppm_rank", "played", "wins", "points", "ppm", "sets_won", "sets_lost",
                                           "rally_for", "rally_against", "rally_diff", "form", "heavy_losses")},
                "home": {k: metrics["teams"][t]["home"][k] for k in split},
                "away": {k: metrics["teams"][t]["away"][k] for k in split},
                "last5_ppm": metrics["teams"][t]["last5"]["points_per_match"],
                "days_since_last": facts.days_since_last(metrics, t, day)[0],
            } for side, t in teams.items()}
        return out
    if name == "rally_diff_chart":
        return {"rows": [{"team": r["team"], "rally_diff": r["rally_diff"], "is_ours": r["is_ours"]} for r in ctx["rows"]]}
    if name == "opponent_challenge_table":
        return {"rows": [{"team": t, "score": d["score"], "delta": d.get("delta"), "points": rows[t]["points"],
                          "ppm": rows[t]["ppm"]}
                         for t, d in sorted(metrics["difficulty"].items(), key=lambda x: (-x[1]["score"], x[0]))]}
    if name == "pooled_score_phases":
        season = ((metrics.get("recording_analytics") or {}).get("seasons") or {}).get(ctx["season"]) or {}
        if not season.get("by_score_phase"):
            raise SiteModelError(f"{label}: the report metrics have no pooled score phases")
        return {"phases": phases_view(season["by_score_phase"])}
    if name == "scorecard_fallback":
        if ctx["bundle"] is None:
            raise SiteModelError(f"{label}: no authoring bundle at source_revision {ctx['revision']}; "
                                 "a newer bundle is never used")
        wanted, figures = params.get("sets"), []
        for mid, item in sorted((ctx["bundle"].get("match_insights") or {}).items()):
            if params.get("match_id") and mid != str(params["match_id"]):
                continue
            for s in (item.get("insights") or {}).get("sets") or []:
                card = s.get("scorecard")
                if card and (not wanted or s["set"] in wanted):
                    figures.append({
                        "match_id": mid, "set": s["set"], "final": card["scorecard_final"],
                        "reference": card["chronological_reference_final"], "corrections": card["corrections"],
                        "video": [card["video_logged"], card["video_expected"]], "runs": card["runs"],
                        # One entry per board event. The report calls the axis "event number", so it stays one.
                        "events": [[e["event"], *e["after"], e["type"]] for e in card["timeline"]]})
        if not figures:
            raise SiteModelError(f"{label}: the pinned bundle has no matching scoreboard sets")
        return {"figures": figures}
    raise SiteModelError(f"{label}: unknown widget; add its data to scripts/site_model.py")


def with_widget_data(value, ctx):
    if isinstance(value, dict):
        out = {k: with_widget_data(v, ctx) for k, v in value.items()}
        return {**out, "data": widget_data(value, ctx)} if value.get("type") == "widget" else out
    return [with_widget_data(v, ctx) for v in value] if isinstance(value, list) else value


def opponent_notes(blocks, teams):
    """Report cards about one opponent. A card counts when its title names the team in full,
    or starts with a club that has one team in the league. Anything else stays unassigned."""
    def club(team):
        return re.sub(r"\s+HS\s+\d+$", "", team)
    clubs, notes = [club(t) for t in teams], {}
    for grid in find_blocks(blocks, "card_grid"):
        for card in grid["cards"]:
            title = card["title"]["en"] if isinstance(card["title"], dict) else card["title"]
            title = title.replace("\u2019", "'")
            for team in teams:
                full = re.search(re.escape(team) + r"(?!\d)", title)
                alone = clubs.count(club(team)) == 1 and re.match(re.escape(club(team)) + r"\s*·", title)
                if full or alone:
                    notes.setdefault(team, card)
    return notes


def week_plan(editorial):
    """Priorities and opponent outlook of a report, read by card accent and never by wording."""
    grids = [b["cards"] for b in (editorial.get("next_match") or {}).get("blocks", []) if b["type"] == "card_grid"]
    outlook = [c for cards in grids for c in cards if c.get("accent") in ("warn", "bad", "good")]
    plain = next((cards for cards in grids if all(c.get("accent", "none") in ("none", "plan") for c in cards)), [])
    return {"priorities": [{"title": c["title"], "body": c["body"]} for c in plain if c.get("title") and c.get("body")],
            "outlook": outlook, "simple": editorial.get("plan") or []}


def week_view(root, folder):
    meta, season, week = read_json(folder / "metadata.json"), folder.parent.name, folder.name
    metrics = verify_week(folder, meta)
    monday, sunday = facts.week_dates(week)
    raw = pinned_file(root, meta["source_revision"], f"data/authoring/{season}/{week}.json")
    upcoming = facts.fixture_info(facts.next_hs11_fixture(metrics))
    ctx = {"metrics": metrics, "season": season, "week": week, "monday": monday, "revision": meta["source_revision"],
           "rows": facts.standings_rows(metrics), "next": upcoming, "bundle": json.loads(raw) if raw else None}
    editorial = translate_links(read_json(folder / "editorial.json"), f"/reports/{season}/{week}/report.html")
    return {
        "week": week, "slug": week.lower(), "season": season, "monday": monday.isoformat(), "sunday": sunday.isoformat(),
        "edition": meta.get("edition", "original"), "source_revision": meta["source_revision"],
        "knowledge_cutoff": meta.get("knowledge_cutoff"), "standings": standings_view(metrics),
        "results": [{"date": r["date"], "home": r["home"], "away": r["away"], "sets": [r["home_sets"], r["away_sets"]],
                     "set_scores": r["scores"], "is_ours": r["is_ours"]} for r in facts.last_week_matches(metrics, monday)],
        "fixtures": [{k: f[k] for k in ("date", "home", "away", "venue", "match_id", "is_ours")}
                     for f in facts.week_fixtures(metrics, monday)],
        "next_match": upcoming, "plan": week_plan(editorial),
        "opponent_notes": opponent_notes(editorial.get("opponents_blocks") or [],
                                         [r["team"] for r in ctx["rows"] if r["team"] != TEAM]),
        "editorial": with_widget_data(editorial, ctx),
    }


def find_blocks(value, kind):
    if isinstance(value, dict):
        if value.get("type") == kind:
            yield value
        value = list(value.values())
    if isinstance(value, list):
        for v in value:
            yield from find_blocks(v, kind)


def report_targets(editorial):
    """Targets a report sets, read from a table whose last column is called a target."""
    def english(cell):
        return (cell["en"] if isinstance(cell, dict) else cell).strip()
    found = {}
    for table in find_blocks(editorial, "table"):
        if not re.search(r"\btarget\b", english(table["columns"][-1]), re.I):
            continue
        for row in table["rows"]:
            cells = row if isinstance(row, list) else row["cells"]
            unit = {"run": r"[≤<]?\s*(\d+)$"}
            for key, label in TARGET_LABELS.items():
                value = re.match(unit.get(key, r"[≥>]?\s*(\d+(?:\.\d+)?)\s*%$"), english(cells[-1]))
                if value and re.match(label, english(cells[0]), re.I):
                    found.setdefault(key, float(value[1]))
    return found


def build_training(weeks, warnings):
    """Newest report with a side-out target. An older one is named by its week on the page."""
    for week in reversed(weeks):
        targets = report_targets(week["editorial"])
        if "sideout" in targets:
            if week is not weeks[-1]:
                warnings.append(f"week {weeks[-1]['week']}: no side-out target found; targets come from {week['week']}")
            return {"week": week["slug"], "targets": targets}
    return None


def build_card(weeks, matches):
    """Courtside card of the newest report: weekly first, else the last review."""
    played = [m for m in matches if m["result"]]
    upcoming = next((m for m in matches if m["state"] == "upcoming"), None)
    sources = [(w["editorial"], {"week": w["slug"]}, w) for w in reversed(weeks)]
    sources += [(m["review"]["editorial"], {"match_id": m["id"]}, None) for m in reversed(played) if m["review"]]
    for editorial, source, week in sources:
        block = next(find_blocks(editorial, "courtside_card"), None)
        if block:
            return {"items": block["items"], "tag": block.get("tag"), "source": source,
                    "for_next_match": bool(week and upcoming and week["monday"] <= upcoming["date"][:10] <= week["sunday"])}
    return None


def build_home(matches, weeks, today):
    upcoming = next((m for m in matches if m["state"] == "upcoming"), None)
    last = next((m for m in reversed(matches) if m["result"]), None)

    def this_week(match):
        return bool(match) and dt.date.fromisoformat(match["date"][:10]).isocalendar()[:2] == today.isocalendar()[:2]
    return {"week_number": today.isocalendar()[1], "match_week": this_week(upcoming), "played_this_week": this_week(last),
            "next_match_id": upcoming and upcoming["id"], "last_match_id": last and last["id"],
            "latest_week": weeks[-1]["slug"] if weeks else None}


# --- assembly and validation ------------------------------------------------------

def validate_model(model):
    """Last gate before rendering: the rules hold whatever produced the model."""
    def walk(value, path):
        if isinstance(value, float) and not math.isfinite(value):
            raise SiteModelError(f"{path}: not a finite number")
        items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
        for k, v in items:
            walk(v, f"{path}.{k}")
    walk(model, "model")
    listed = {n for p in model["players"] for n in [p["number"], *p["also"]]}
    ids = [m["id"] for m in model["matches"]]
    for label, keys in (("match", ids), ("week", [w["slug"] for w in model["weeks"]])):
        repeated = {k for k in keys if keys.count(k) > 1}
        if repeated:
            raise SiteModelError(f"Duplicate {label} {sorted(repeated)[0]}")
    restricted = set()
    for m in model["matches"]:
        a = m["analysis"] or {}
        shirts = [p["number"] for p in (a.get("players") or {}).get("list", [])] + [r["number"] for r in m["roster"] or []]
        shirts += [int(n) for n in ((m["review"] or {}).get("editorial", {}).get("players") or {}).get("notes", {})]
        shirts += [int(n) for s in m["stats"] or [] for n in s["players"]]
        if set(shirts) - listed:
            raise SiteModelError(f"match {m['id']}: shirt {min(set(shirts) - listed)} is not in team-profile.md")
        if a.get("restricted"):
            restricted.add(m["id"])
            if m["stats"]:
                raise SiteModelError(f"match {m['id']}: stats must not be published for a restricted match")
            for part in [a, *a["sets"]]:
                shown = [f for f in RATE_FIELDS if f in part]
                if shown:
                    raise SiteModelError(f"match {m['id']}: {shown[0]} must not be published for a restricted match")
            if any(r["kind"] != "run" for s in m.get("lost_sets", []) for r in s["reasons"]):
                raise SiteModelError(f"match {m['id']}: a restricted match may only name runs as reasons")
    return model


def build_model(root, now=None):
    root = Path(root).resolve()
    now = (now or dt.datetime.now(ZONE)).astimezone(ZONE)
    season = read_json(root / "data/layout.json")["season"]
    normalized, analytics = read_json(root / "data/normalized.json"), read_json(root / "data/analytics/current.json")
    readiness = read_json(root / "data/readiness.json")
    profile = parse_profile(root / "team-profile.md")
    index, warnings = player_index(profile), []
    roles = {n: p["role"] for p in profile for n in p["numbers"]}
    with tempfile.TemporaryDirectory(prefix="hs11-reports-") as temp:
        archive = report_storage.materialize(root, Path(temp))
        reviews = {f.name: review_view(root, f, index, roles) for f in report_storage.legacy_folders(archive) if f.parent.parent.name == "match-reviews"}
        weeks = [week_view(root, f) for f in report_storage.legacy_folders(archive) if f.parent.parent.name == "reports"]
        weeks.sort(key=lambda w: w["week"])
    older = {mid: r for mid, r in reviews.items() if r["metrics"]["season"] != season}
    normalized = usable_feeds(normalized, warnings)
    matches, current, withdrawn = build_matches(root, season, normalized, {k: v for k, v in reviews.items() if k not in older},
                                                index, roles, now, warnings)
    archived = sorted([archived_match(mid, r) for mid, r in older.items()]
                      + [archived_match(mid, r, withdrawn=True) for mid, r in withdrawn.items()],
                      key=lambda m: (m["date"], m["id"]))
    build_previews(matches, analytics, normalized)
    season_analysis = build_team(matches, current)
    add_lost_sets(matches, season_analysis["rates"])
    players = build_players(profile, matches, current)
    # The rates of this season say nothing about an older one.
    add_lost_sets(archived, {k: {"won": 0, "attempts": 0} for k in ("sideout", "breakpoint")})
    return validate_model({
        "schema_version": SCHEMA_VERSION, "team": TEAM, "season": season, "today": now.date().isoformat(),
        "data_as_of": readiness["last_successful_fetch_at"],
        "home": build_home(matches, weeks, now.date()), "card": build_card(weeks, matches),
        "training": build_training(weeks, warnings),
        "matches": archived + matches, "league": build_league(analytics, normalized, matches),
        "season_analysis": season_analysis, "players": players,
        "stats": build_stats(players, matches, current),
        "weeks": weeks, "formations": parse_formations(root / "docs/hs11-rotation-reference.md"), "warnings": warnings,
    })


PUBLIC_TEAM = ("pos", "team", "played", "points", "sets_won", "sets_lost", "rally_for", "rally_against", "is_ours")
PUBLIC_MATCH = ("id", "season", "date", "home", "opponent", "address", "result", "nevobo_sets", "video")


def public_model(model):
    """What the public site may show: Nevobo facts and our public videos, named field by field (docs/decisions/0007).

    The public pages are built from this file alone, so nothing else can reach them."""
    return {
        **{k: model[k] for k in ("schema_version", "team", "season", "data_as_of")},
        "league": {"standings": [{k: r[k] for k in PUBLIC_TEAM} for r in model["league"]["standings"]]},
        # A match state such as "analysed" says what we recorded, so played matches get none.
        "matches": [{**{k: m[k] for k in PUBLIC_MATCH}, "state": "played" if m["result"] else m["state"]}
                    for m in model["matches"] if m["season"] == model["season"] and not m["withdrawn"]],
    }


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8")


def parse_now(text):
    value = dt.datetime.fromisoformat(text)
    return value if value.tzinfo else value.replace(tzinfo=ZONE)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--public-output", type=Path, help="also write the model of the public site")
    p.add_argument("--now", type=parse_now, default=os.environ.get("HS11_SITE_NOW") or None,
                   help="build time for tests, ISO 8601 (default: now, or HS11_SITE_NOW)")
    a = p.parse_args(argv)
    try:
        model = build_model(a.root, a.now)
    except ValueError as exc:  # report and roster validators raise ValueError subclasses
        print(f"SITE_MODEL_ERROR: {exc}", file=sys.stderr)
        return 1
    for warning in model["warnings"]:
        print(f"SITE_MODEL_WARNING: {warning}", file=sys.stderr)
    write_json(a.output, model)
    if a.public_output:
        write_json(a.public_output, public_model(model))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
