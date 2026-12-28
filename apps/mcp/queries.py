"""The answers behind the MCP tools: plain functions over the database of store.py. Standard library only.

Every function returns a dict ready for JSON. `Problem` carries a message the LLM can act on.
Results name their own limits (`notes`), because an LLM repeats a bare number as if it were complete.
"""
from __future__ import annotations

import datetime as dt
import itertools
import json
import re
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path

import store  # adds scripts/ to the import path
import analyze  # noqa: E402
import site_model  # noqa: E402
from report_facts import nevobo_points  # noqa: E402

TEAM = store.TEAM
ROTATIONS = ("R1", "R2", "R3", "R4", "R5", "R6")
OUTCOMES = ("ace", "kill", "block", "serve_error", "reception_error", "attack_error", "ball_handling", "net_fault",
            "line_fault", "rotation_fault", "other_error", "unknown")
SKILLS = {"serve": ("ace", "error", "in_play"), "reception": ("positive", "difficult", "error"),
          "attack": ("kill", "error", "blocked_terminal", "continued"), "block": ("point", "touch", "error", "no_touch"),
          "dig": ("controlled", "difficult", "error"), "set": ("playable", "limited", "error")}
# People are grouped by their main shirt number; a guest has only the shirt they wore.
GROUPS = {  # name -> (columns to show, needs our line-up)
    "match": ("r.match_id, substr(m.date, 1, 10) AS date, m.opponent", False), "opponent": ("m.opponent", False),
    "set": ("r.set_no", False), "rotation": ("r.rotation", False), "serving": ("r.serving", False),
    "outcome": ("r.winner, r.outcome", False), "server": ("coalesce((SELECT s.player FROM shirts s WHERE s.shirt = r.server), r.server) AS server", False),
    "score_phase": ("CASE WHEN max(r.us_before, r.them_before) < 8 THEN 'opening' WHEN max(r.us_before, r.them_before) < 16 "
                    "THEN 'middle' ELSE 'closing' END AS score_phase", False),
    "player": ("coalesce(c.player, c.shirt) AS player", True), "lineup": ("l.six", True)}
SQL_ROWS, SQL_SECONDS, SQL_CHARS, SQL_MEMORY = 200, 5, 60_000, 256 * 1024 * 1024
_SQL_SLOTS = threading.Semaphore(2)  # queries at the same time

GLOSSARY = {
    "us / them": "us is Spaarnestad HS 11 (HS11), them is the opponent",
    "rotation": "R1..R6: where our setter stands. R1 = setter in zone 1, R2 = 6, R3 = 5, R4 = 4, R5 = 3, R6 = 2. "
                "In Russian the team says расстановка №1..№6; that is the rotation, not the line-up",
    "side-out": "a rally won when the opponent serves", "break point": "a rally won on our own serve",
    "score_phase": "opening = both teams below 8 points, middle = below 16, closing = 16 or more",
    "outcome": "how a rally ended. ace, kill and block belong to the winner; errors and faults to the loser",
    "league points": "4-0 gives 5, 3-1 gives 4, 3-2 gives 3, 2-3 gives 2, 1-3 gives 1, 0-4 gives 0",
}
ALWAYS = [
    "Players are shirt numbers; names are not in this data. Never guess a name.",
    "#200 is the libero shirt. Different people wear it, so the data does not say who the libero was as a person.",
    "Contacts (serves, passes, attacks, blocks, digs) are tagged by hand or AI and incomplete. Give them as tagged counts, "
    "not as shares of everything a player did. Attack percentages would mislead.",
    "How a rally ended can come from an AI tag that nobody has checked yet. The data does not mark which ones.",
    "Official Nevobo scores decide results and standings. Rally data follows the scoreboard, which can differ slightly.",
    "There is no data on single players of other teams.",
]


class Problem(ValueError):
    """A request that can't be answered as asked; the text says what to change."""


def need(ok, message):
    if not ok:
        raise Problem(message)


def _day(value, name):
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        raise Problem(f"{name} must be a date like 2026-12-18") from None


def _share(won, total):
    return round(100 * won / total, 1) if total else None


class Analytics:
    """One version of the data. A refresh makes a new object, so a running answer never mixes two."""

    def __init__(self, database: Path, root: Path, revision: dict | None = None, warnings=()) -> None:
        self.database, self.revision, self.warnings = Path(database), revision or {}, list(warnings)
        self.league = json.loads((Path(root) / "data/normalized.json").read_text(encoding="utf-8"))
        readiness = Path(root) / "data/readiness.json"
        self.fetched = json.loads(readiness.read_text(encoding="utf-8")).get("last_successful_fetch_at") if readiness.is_file() else None
        self.season = json.loads((Path(root) / "data/layout.json").read_text(encoding="utf-8"))["season"]

    # ------------------------------------------------------------ helpers
    def _open(self):
        db = sqlite3.connect(f"{self.database.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
        db.row_factory = sqlite3.Row
        return db

    def rows(self, sql, args=()):
        with closing(self._open()) as db:
            return [dict(r) for r in db.execute(sql, args)]

    def _players(self, shirts, name="players"):
        """Main shirt numbers of the people who wear these shirts."""
        known = {r["shirt"]: r["player"] for r in self.rows("SELECT * FROM shirts")}
        missing = [s for s in shirts if s not in known]
        need(not missing, f"{name}: no HS11 player wears {', '.join(f'#{s}' for s in missing)}. "
                          f"Known shirts: {', '.join(f'#{s}' for s in sorted(known))}")
        return list(dict.fromkeys(known[s] for s in shirts))

    def _team(self, name):
        teams = [r["team"] for r in self.league["standings"]]
        others = {r["opponent"] for r in self.rows("SELECT DISTINCT opponent FROM matches")}
        every = sorted({*teams, *others})
        exact = [t for t in every if t.casefold() == name.strip().casefold()]
        found = exact or [t for t in every if name.strip().casefold() in t.casefold()]
        need(len(found) == 1, f"{name!r} matches {'no team' if not found else 'several teams'}. Use one of: {', '.join(found or every)}")
        return found[0]

    def _matches(self, match_ids=None, opponent=None, date_from=None, date_to=None, last_matches=None, home=None):
        """Ids of the analysed matches in a selection, oldest first."""
        where, args = ["has_rallies = 1", "rates_allowed = 1"], []
        if match_ids:
            known = {r["match_id"]: r for r in self.rows("SELECT * FROM matches")}
            for mid in match_ids:
                need(mid in known, f"no HS11 match has id {mid}. Use list_matches to find ids")
                need(known[mid]["has_rallies"], f"match {mid} against {known[mid]['opponent']} has no rally data"
                     + ("" if known[mid]["status"] == "played" else ": it is still to be played"))
                need(known[mid]["rates_allowed"], f"match {mid} is recorded too incompletely for statistics")
            where.append(f"match_id IN ({','.join('?' * len(match_ids))})")
            args += match_ids
        if opponent:
            where.append("opponent = ?")
            args.append(self._team(opponent))
        if date_from:
            where.append("substr(date, 1, 10) >= ?")
            args.append(_day(date_from, "date_from").isoformat())
        if date_to:
            where.append("substr(date, 1, 10) <= ?")
            args.append(_day(date_to, "date_to").isoformat())
        if home is not None:
            where.append("is_home = ?")
            args.append(int(home))
        found = [r["match_id"] for r in self.rows(f"SELECT match_id FROM matches WHERE {' AND '.join(where)} ORDER BY date", args)]
        if last_matches is not None:
            need(last_matches >= 1, "last_matches must be 1 or more")
            found = found[-last_matches:]
        need(found, "no analysed match fits this selection. list_matches shows which matches have rally data")
        return found

    def _rally_filter(self, selection, *, sets=None, on_court=None, off_court=None, rotations=None, serving=None, winner=None,
                      outcomes=None, max_point_difference=None, min_score=None, contact_player=None, contact_skill=None,
                      contact_result=None):
        """(WHERE text, arguments, whether a line-up is needed) for rallies r joined to matches m."""
        where, args = [f"r.match_id IN ({','.join('?' * len(selection))})"], list(selection)

        def one_of(column, values, allowed, name):
            wrong = [v for v in values if v not in allowed]
            need(not wrong, f"{name}: {wrong[0] if wrong else ''} is not one of {', '.join(map(str, allowed))}")
            where.append(f"{column} IN ({','.join('?' * len(values))})")
            args.extend(values)
        if sets:
            one_of("r.set_no", sets, (1, 2, 3, 4, 5), "sets")
        if rotations:
            one_of("r.rotation", rotations, ROTATIONS, "rotations")
        if serving:
            one_of("r.serving", [serving], ("us", "them"), "serving")
        if winner:
            one_of("r.winner", [winner], ("us", "them"), "winner")
        if outcomes:
            one_of("r.outcome", outcomes, OUTCOMES, "outcomes")
        if max_point_difference is not None:
            where.append("abs(r.us_before - r.them_before) <= ?")
            args.append(max_point_difference)
        if min_score is not None:
            where.append("max(r.us_before, r.them_before) >= ?")
            args.append(min_score)
        court = "EXISTS (SELECT 1 FROM on_court x WHERE x.match_id = r.match_id AND x.set_no = r.set_no AND x.rally = r.rally AND x.player = ?)"
        for shirts, text, name in ((on_court, court, "on_court"), (off_court, f"NOT {court}", "off_court")):
            for player in self._players(shirts or [], name):
                where.append(text)
                args.append(player)
        if contact_player is not None or contact_skill or contact_result:
            inner = ["k.match_id = r.match_id", "k.set_no = r.set_no", "k.rally = r.rally"]
            if contact_player is not None:
                inner.append("k.player = ?")
                args.extend(self._players([contact_player], "contact_player"))
            if contact_skill:
                need(contact_skill in SKILLS, f"contact_skill must be one of {', '.join(SKILLS)}")
                inner.append("k.skill = ?")
                args.append(contact_skill)
            if contact_result:
                need(contact_skill, "contact_result needs contact_skill")
                need(contact_result in SKILLS[contact_skill], f"contact_result of {contact_skill}: {', '.join(SKILLS[contact_skill])}")
                inner.append("k.result = ?")
                args.append(contact_result)
            where.append(f"EXISTS (SELECT 1 FROM contacts k WHERE {' AND '.join(inner)})")
        lineup = bool(on_court or off_court)
        if lineup:
            where.append("r.lineup_known = 1")
        return " AND ".join(where), args, lineup

    # -------------------------------------------------------------- tools
    def get_overview(self):
        counts = self.rows("SELECT count(*) AS logged, sum(lineup_known) AS lineup_known, sum(outcome = 'unknown') AS ending_unknown, "
                           "sum(rotation IS NULL) AS rotation_unknown FROM rallies")[0]
        full = self.rows("SELECT skill, count(*) AS rallies FROM tag_coverage WHERE state = 'complete' GROUP BY skill")
        return {"team": TEAM, "season": self.season, "league_data_fetched_at": self.fetched, "data_revision": self.revision,
                "matches": self.rows("SELECT status, competition, count(*) AS matches, sum(has_rallies) AS with_rally_data FROM matches GROUP BY 1, 2"),
                "rallies": counts, "rallies_where_every_contact_is_tagged": {r["skill"]: r["rallies"] for r in full},
                "glossary": GLOSSARY, "rules": ALWAYS, "left_out": self.warnings}

    def list_matches(self, status="all", opponent=None, date_from=None, date_to=None, home=None):
        need(status in ("all", "played", "planned"), "status must be all, played or planned")
        where, args = ["1"], []
        if status != "all":
            where.append("status = ?")
            args.append(status)
        if opponent:
            where.append("opponent = ?")
            args.append(self._team(opponent))
        if date_from:
            where.append("substr(date, 1, 10) >= ?")
            args.append(_day(date_from, "date_from").isoformat())
        if date_to:
            where.append("substr(date, 1, 10) <= ?")
            args.append(_day(date_to, "date_to").isoformat())
        if home is not None:
            where.append("is_home = ?")
            args.append(int(home))
        found = self.rows("SELECT match_id, date, opponent, is_home, status, competition, sets_us, sets_them, league_points, venue, "
                          f"youtube_url, has_rallies FROM matches WHERE {' AND '.join(where)} ORDER BY date", args)
        return {"count": len(found), "matches": found}

    def get_match(self, match_id):
        found = self.rows("SELECT * FROM matches WHERE match_id = ?", [match_id])
        need(found, f"no HS11 match has id {match_id}. Use list_matches to find ids")
        out = {"match": found[0], "official_sets": self.rows("SELECT set_no, us, them FROM official_sets WHERE match_id = ?", [match_id]),
               "match_form": self.rows("SELECT shirt, player, libero, captain FROM rosters WHERE match_id = ? ORDER BY shirt", [match_id])}
        if not found[0]["has_rallies"]:
            return {**out, "notes": ["This match has no rally data: only the official result is known."
                                     if found[0]["status"] == "played" else "This match is still to be played."]}
        out["sets_as_played"] = self.rows("SELECT set_no, us, them FROM played_sets WHERE match_id = ?", [match_id])
        if found[0]["rates_allowed"]:
            for name in ("serving", "rotation", "set"):
                out[f"by_{name}"] = self.get_rally_stats(match_ids=[match_id], group_by=[name])["groups"]
        out["endings"] = self.rows("SELECT winner, outcome, count(*) AS rallies FROM rallies WHERE match_id = ? GROUP BY 1, 2 ORDER BY 1, 3 DESC", [match_id])
        out["starting_lineups"] = [self._state(match_id, r["set_no"], 1) for r in
                                   self.rows("SELECT set_no FROM rallies WHERE match_id = ? AND rally = 1 AND lineup_known = 1", [match_id])]
        out["substitutions"] = self.rows("SELECT set_no, shirt_out, shirt_in, us, them FROM substitutions WHERE match_id = ?", [match_id])
        out["report_ids"] = [r["report_id"] for r in self.rows("SELECT report_id FROM reports WHERE report_id = ? AND language = 'en'", [f"match:{match_id}"])]
        out["notes"] = self._coverage([match_id])
        official, played = ([(s["us"], s["them"]) for s in out[k]] for k in ("official_sets", "sets_as_played"))
        if official != played:
            out["notes"].append("The scoreboard and the official Nevobo score differ. Official: result and standings. As played: everything about rallies.")
        return out

    def _coverage(self, selection):
        marks = ",".join("?" * len(selection))
        notes, counted = [], {r["match_id"] for r in self.rows("SELECT DISTINCT match_id FROM player_sets")}
        for r in self.rows("SELECT m.match_id, m.opponent, substr(m.date, 1, 10) AS day, m.rallies_played, count(*) AS logged, count(r.rotation) AS rotation, "
                           "sum(r.lineup_known) AS lineup, sum(r.outcome = 'unknown') AS unknown FROM matches m JOIN rallies r USING (match_id) "
                           f"WHERE m.match_id IN ({marks}) GROUP BY m.match_id ORDER BY m.date", selection):
            gaps = [text for text, on in ((f"{r['rallies_played'] - r['logged']} rallies not logged", r["logged"] < r["rallies_played"]),
                                          (f"line-up unknown in {r['logged'] - r['lineup']} rallies", r["lineup"] < r["logged"]),
                                          (f"ending unknown in {r['unknown']} of {r['logged']} rallies", r["unknown"])) if on]
            if r["match_id"] not in counted:
                gaps.append("player counts missing, so it adds nothing to player statistics")
            if r["rotation"] < r["logged"]:
                gaps.append(f"rotation unknown in {r['logged'] - r['rotation']} rallies")
            if gaps:
                notes.append(f"{r['day']} {r['opponent']}: {', '.join(gaps)}")
        return notes

    def get_standings(self, as_of=None, venue="all"):
        need(venue in ("all", "home", "away"), "venue must be all, home or away")
        cutoff = _day(as_of, "as_of") + dt.timedelta(days=1) if as_of else None
        if venue == "all" and not cutoff:
            data = analyze.calculate(self.league)
            table = [{**{k: r[k] for k in ("position", "team", "played", "wins", "losses", "points", "points_per_match", "sets_won",
                                           "sets_lost", "rally_for", "rally_against")},
                      "last_5_newest_first": data["teams"][r["team"]]["season"]["recent_form"]}
                     for r in sorted(self.league["standings"], key=lambda r: r["position"])]
            return {"table": table, "source": "official Nevobo table", "matches_per_team": 2 * (len(table) - 1),
                    "notes": ["Teams have played different numbers of matches: compare points_per_match too."]
                    if len({r["played"] for r in table}) > 1 else []}
        data = analyze.calculate(self.league, cutoff)
        part = {"all": "season"}.get(venue, venue)
        rows = [{"team": t, **{k: data["teams"][t][part][k] for k in ("played", "wins", "losses", "points", "points_per_match",
                 "sets_won", "sets_lost", "rally_for", "rally_against")}} for t in data["teams"]]
        rows.sort(key=lambda r: (-r["points"], r["sets_lost"] - r["sets_won"], r["rally_against"] - r["rally_for"], r["team"]))
        return {"table": [{"position": n, **r} for n, r in enumerate(rows, 1)], "as_of": as_of, "venue": venue,
                "source": "calculated from the results; the order of teams with equal points is not official", "notes": []}

    def simulate_standings(self, results):
        """results: [{match_id | home+away, home_sets, away_sets}] for matches still to be played."""
        planned = {r["match_id"]: r for r in self.rows("SELECT * FROM league_matches WHERE status = 'planned' ORDER BY date")}
        points = {r["team"]: r["points"] for r in self.league["standings"]}
        sets = {r["team"]: r["sets_won"] - r["sets_lost"] for r in self.league["standings"]}
        played = {r["team"]: r["played"] for r in self.league["standings"]}
        need(results, "give at least one result")
        used, latest = {}, None
        for item in results:
            mid = item.get("match_id")
            if mid:
                need(mid in planned, f"{mid} is not a league match still to be played")
            else:
                need(item.get("home") and item.get("away"), "each result needs a match_id, or both home and away")
                home, away = self._team(item["home"]), self._team(item["away"])
                mid = next((k for k, m in planned.items() if (m["home"], m["away"]) == (home, away)), None)
                need(mid, f"{home} - {away} is not a league match still to be played. Check which team plays at home")
            need(mid not in used, f"match {mid} is given twice")
            match, score = planned[mid], (item.get("home_sets"), item.get("away_sets"))
            need(nevobo_points(*score) is not None, "a result must be 4-0, 3-1, 3-2, 2-3, 1-3 or 0-4 (home first)")
            for team, own, other in ((match["home"], *score), (match["away"], *score[::-1])):
                points[team] += nevobo_points(own, other)
                sets[team] += own - other
                played[team] += 1
            used[mid] = {"match_id": mid, "date": match["date"], "home": match["home"], "away": match["away"], "result": f"{score[0]}-{score[1]}"}
            latest = max(latest or "", match["date"])
        before = {r["team"]: r["position"] for r in self.league["standings"]}
        table = []
        for team in sorted(points, key=lambda t: (-points[t], -sets[t], t)):
            best, worst = site_model.place_after(points, team, {})
            table.append({"place": str(best) if best == worst else f"{best}-{worst}", "team": team, "points": points[team],
                          "played": played[team], "place_now": before[team]})
        earlier = [{k: m[k] for k in ("match_id", "date", "home", "away")} for m in planned.values() if m["match_id"] not in used and m["date"] <= latest]
        notes = ["Teams with equal points share a range of places: the official order between them is decided by rules this server doesn't have."]
        if earlier:
            notes.append(f"{len(earlier)} other league matches are planned up to that date and are NOT counted. They can change the places.")
        return {"assumed_results": list(used.values()), "table": table, "not_counted_until_then": earlier, "notes": notes}

    def get_team(self, team):
        name = self._team(team)
        ours = self.rows("SELECT match_id, date, is_home, status, sets_us, sets_them FROM matches WHERE opponent = ? ORDER BY date", [name])
        data = analyze.calculate(self.league)
        if name not in data["teams"]:
            return {"team": name, "matches_against_us": ours, "notes": ["This team is not in our league: only our own match is known."]}
        t = data["teams"][name]
        keep = ("played", "wins", "losses", "points", "points_per_match", "sets_won", "sets_lost", "rally_for", "rally_against")
        rating = data["difficulty"].get(name)
        return {"team": name, "official_position": next(r["position"] for r in self.league["standings"] if r["team"] == name),
                **{k: {x: t[k][x] for x in keep} for k in ("season", "last5", "home", "away")}, "streak": t["streak"], "by_set": t["by_set"],
                "results": self.rows("SELECT match_id, date, home, away, home_sets, away_sets FROM league_matches WHERE ? IN (home, away) AND status = 'played' ORDER BY date", [name]),
                "coming": self.rows("SELECT match_id, date, home, away FROM league_matches WHERE ? IN (home, away) AND status = 'planned' ORDER BY date", [name]),
                "matches_against_us": ours if name != TEAM else [],
                "difficulty_1_to_10": rating["score"] if rating else None,
                "notes": ["difficulty is a simple formula over results (season 40%, last 5 25%, points 20%, matches with us 15%), not a probability."] if rating else []}

    def list_players(self):
        found = self.rows("""
            SELECT p.player, p.position, p.captain,
              (SELECT count(DISTINCT match_id) FROM rosters x WHERE x.player = p.player) AS matches_on_form,
              count(DISTINCT CASE WHEN s.on_rallies > 0 THEN s.match_id END) AS matches_on_court,
              count(CASE WHEN s.on_rallies > 0 THEN 1 END) AS sets_on_court,
              coalesce(sum(s.on_rallies), 0) AS rallies_on_court
            FROM players p LEFT JOIN player_sets s USING (player) GROUP BY p.player ORDER BY matches_on_court DESC, rallies_on_court DESC""")
        shirts = self.rows("SELECT * FROM shirts ORDER BY shirt")
        for p in found:
            p["shirts"] = [s["shirt"] for s in shirts if s["player"] == p["player"]]
        forms, analysed = (self.rows(q)[0]["n"] for q in ("SELECT count(DISTINCT match_id) AS n FROM rosters",
                                                          "SELECT count(DISTINCT match_id) AS n FROM player_sets"))
        guests = self.rows("SELECT shirt, count(*) AS matches FROM rosters WHERE player IS NULL GROUP BY shirt")
        return {"players": found, "guest_players": guests,
                "notes": [f"matches_on_form counts {forms} official match forms; the on_court columns count the {analysed} matches with player counts.", ALWAYS[1]]}

    def get_player_stats(self, players=None, match_ids=None, opponent=None, date_from=None, date_to=None, last_matches=None, home=None,
                         sets=None, group_by="total"):
        need(group_by in ("total", "match", "set"), "group_by must be total, match or set")
        selection = self._matches(match_ids, opponent, date_from, date_to, last_matches, home)
        where, args = [f"s.match_id IN ({','.join('?' * len(selection))})"], list(selection)
        for column, values in (("s.player", self._players(players or [])), ("s.set_no", sets or [])):
            if values:
                where.append(f"{column} IN ({','.join('?' * len(values))})")
                args += values
        total = [c for c in store.SCHEMA["player_sets"][1] if c not in ("match_id", "set_no", "player", "best_run")]
        extra = {"total": "count(DISTINCT CASE WHEN on_rallies > 0 THEN s.match_id END) AS matches_on_court, count(CASE WHEN on_rallies > 0 THEN 1 END) AS sets_on_court",
                 "match": "s.match_id, substr(m.date, 1, 10) AS date, m.opponent", "set": "s.match_id, substr(m.date, 1, 10) AS date, m.opponent, s.set_no"}[group_by]
        group = {"total": "s.player", "match": "s.player, s.match_id", "set": "s.player, s.match_id, s.set_no"}[group_by]
        found = self.rows(f"SELECT s.player, p.position, {extra}, {', '.join(f'sum(s.{c}) AS {c}' for c in total)}, max(s.best_run) AS best_run "
                          f"FROM player_sets s JOIN matches m USING (match_id) JOIN players p USING (player) WHERE {' AND '.join(where)} "
                          f"GROUP BY {group} ORDER BY {'s.player, m.date' if group_by != 'total' else 'on_rallies DESC'}{', s.set_no' if group_by == 'set' else ''}", args)
        for r in found:
            r["on_won_percent"] = _share(r["on_won"], r["on_rallies"])
        return {"players": found, "matches_included": selection,
                "columns": {c: text for c, (_, text) in store.SCHEMA["player_sets"][1].items() if text},
                "notes": [ALWAYS[2], "on_won_percent is the team's result while the player was on court, not the player's own performance.",
                          *self._coverage(selection)]}

    def get_rally_stats(self, match_ids=None, opponent=None, date_from=None, date_to=None, last_matches=None, home=None, group_by=None, **filters):
        groups = list(dict.fromkeys(group_by or []))
        wrong = [g for g in groups if g not in GROUPS]
        need(not wrong, f"group_by: {wrong[0] if wrong else ''} is not one of {', '.join(GROUPS)}")
        need(len(groups) <= 3, "group_by takes at most 3 names")
        selection = self._matches(match_ids, opponent, date_from, date_to, last_matches, home)
        where, args, lineup = self._rally_filter(selection, **filters)
        joins = "rallies r JOIN matches m USING (match_id)"
        if "player" in groups:
            joins += " JOIN on_court c ON c.match_id = r.match_id AND c.set_no = r.set_no AND c.rally = r.rally"
        if "lineup" in groups:
            joins += (" JOIN (SELECT match_id, set_no, rally, group_concat(person, ' ') AS six FROM "
                      "(SELECT *, coalesce(player, shirt) AS person FROM on_court ORDER BY person) "
                      "GROUP BY 1, 2, 3) l ON l.match_id = r.match_id AND l.set_no = r.set_no AND l.rally = r.rally")
        if any(GROUPS[g][1] for g in groups) and not lineup:
            where, lineup = f"{where} AND r.lineup_known = 1", True
        measures = ("count(*) AS rallies, " + ", ".join(f"coalesce(sum({what}), 0) AS {name}" for what, name in (
            ("r.won", "won"), ("1 - r.won", "lost"), ("r.serving = 'them'", "receive_rallies"), ("r.serving = 'them' AND r.won", "receive_won"),
            ("r.serving = 'us'", "serve_rallies"), ("r.serving = 'us' AND r.won", "serve_won"))))
        shown = ", ".join(GROUPS[g][0] for g in groups)
        columns = list(itertools.chain.from_iterable(self._columns(GROUPS[g][0]) for g in groups))
        order = "ORDER BY min(m.date), " + ", ".join(columns) if "match" in groups else f"ORDER BY {', '.join(columns)}" if groups else ""
        sql = f"SELECT {shown + ', ' if shown else ''}{measures} FROM {joins} WHERE {where} "
        with closing(self._open()) as db:
            found = [dict(r) for r in db.execute(sql + (f"GROUP BY {', '.join(str(n + 1) for n in range(len(columns)))} {order}" if groups else ""), args)]
            total = dict(db.execute(f"SELECT {measures} FROM rallies r JOIN matches m USING (match_id) WHERE {where}", args).fetchone())
        for r in (*found, total):
            r["won_percent"] = _share(r["won"], r["rallies"])
            r["receive_won_percent"] = _share(r["receive_won"], r["receive_rallies"])
            r["serve_won_percent"] = _share(r["serve_won"], r["serve_rallies"])
        notes = self._coverage(selection)
        if not total["rallies"]:
            notes.insert(0, "No logged rally fits this selection.")
        if total["receive_rallies"] + total["serve_rallies"] < total["rallies"]:
            notes.insert(0, "In some rallies it is unknown who served: receive and serve don't add up to all rallies.")
        if lineup:
            notes.insert(0, "Rallies without a known line-up are left out.")
        if "player" in groups:
            notes.insert(0, "Each rally counts once for each of the six on court, so the groups add up to six times the total.")
        if any(r["rallies"] < 15 for r in found):
            notes.insert(0, "Groups below 15 rallies are too small for conclusions.")
        if filters.get("contact_player") is not None or filters.get("contact_skill"):
            notes.insert(0, "Only rallies where this contact was tagged are counted.")
        limit = 150
        if len(found) > limit:
            notes.insert(0, f"{len(found)} groups: only the {limit} largest are shown.")
            found = sorted(found, key=lambda r: -r["rallies"])[:limit]
        return {"total": total, "groups": found if groups else [], "matches_included": selection, "notes": notes}

    @staticmethod
    def _columns(text):
        """Names of the columns in a GROUPS entry."""
        parts = re.split(r",\s*(?![^()]*\))", text)
        return [p.rsplit(" AS ", 1)[1] if " AS " in p else p.strip() for p in parts]

    def find_rallies(self, match_ids=None, opponent=None, date_from=None, date_to=None, last_matches=None, home=None, limit=20, offset=0, **filters):
        need(1 <= limit <= 100, "limit must be between 1 and 100")
        need(offset >= 0, "offset can't be negative")
        selection = self._matches(match_ids, opponent, date_from, date_to, last_matches, home)
        where, args, _ = self._rally_filter(selection, **filters)
        base = f"FROM rallies r JOIN matches m USING (match_id) WHERE {where}"
        count = self.rows(f"SELECT count(*) AS n {base}", args)[0]["n"]
        found = self.rows("SELECT r.match_id, substr(m.date, 1, 10) AS date, m.opponent, r.set_no, r.rally, r.us_before || '-' || r.them_before AS score_before, "
                          "r.serving, r.server AS our_server, r.rotation, r.winner, r.outcome, r.video_url, r.video_exact "
                          f"{base} ORDER BY m.date, r.set_no, r.rally LIMIT ? OFFSET ?", [*args, limit, offset])
        with closing(self._open()) as db:
            for r in found:
                key = (r["match_id"], r["set_no"], r["rally"])
                r["our_tagged_contacts"] = [f"#{c[0] if c[0] is not None else '?'} {c[1]} {c[2] or 'result unknown'}" for c in db.execute(
                    "SELECT shirt, skill, result FROM contacts WHERE match_id = ? AND set_no = ? AND rally = ? ORDER BY contact", key)]
        notes = []
        if any(r["video_url"] and not r["video_exact"] for r in found):
            notes.append("Links with video_exact = 0 are not aligned with the recording and can start too early or too late.")
        if any(not r["video_url"] for r in found):
            notes.append("Rallies without video_url have no link: no time is known, or the part is not on YouTube.")
        return {"found": count, "shown": len(found), "offset": offset, "rallies": found, "notes": notes}

    def _state(self, match_id, set_no, rally):
        r = self.rows("SELECT * FROM rallies WHERE match_id = ? AND set_no = ? AND rally = ?", [match_id, set_no, rally])[0]
        court = self.rows("SELECT zone, shirt, slot FROM on_court WHERE match_id = ? AND set_no = ? AND rally = ? ORDER BY zone", [match_id, set_no, rally])
        libero = [c["shirt"] for c in court if c["slot"] == "L"]
        return {"set_no": set_no, "rally": rally, "score": f"{r['us_before']}-{r['them_before']}", "serving": r["serving"],
                "our_server": r["server"], "rotation": r["rotation"], "on_court_by_zone": {str(c["zone"]): f"#{c['shirt']}" + (f" {c['slot']}" if c["slot"] else "") for c in court},
                "libero_on_court": libero[0] if libero else None}

    def get_lineup(self, match_id, set_no, score_us=None, score_them=None):
        self._matches([match_id])
        rallies = self.rows("SELECT rally, lineup_known, us_before, them_before FROM rallies WHERE match_id = ? AND set_no = ? ORDER BY rally", [match_id, set_no])
        need(rallies, f"match {match_id} has no set {set_no} in the rally data")
        need((score_us is None) == (score_them is None), "give both score_us and score_them, or neither for the start of the set")
        at = (score_us or 0, score_them or 0)
        found = [r for r in rallies if (r["us_before"], r["them_before"]) == at]
        need(found, f"set {set_no} has no rally that started at {at[0]}-{at[1]} (our points first)")
        need(found[0]["lineup_known"], f"the line-up at {at[0]}-{at[1]} is unknown: the score log has a gap before it")
        libero = self.rows("SELECT shirt, count(*) AS rallies_on_court FROM on_court WHERE match_id = ? AND set_no = ? AND slot = 'L' GROUP BY 1", [match_id, set_no])
        return {**self._state(match_id, set_no, found[0]["rally"]), "match_id": match_id, "liberos_in_this_set": libero,
                "substitutions_in_this_set": self.rows("SELECT shirt_out, shirt_in, us, them FROM substitutions WHERE match_id = ? AND set_no = ?", [match_id, set_no]),
                "notes": ["The line-up comes from the team sheet and the score, before the serve.", ALWAYS[1]]}

    def search_reports(self, query=None, report_id=None, language="en", limit=5):
        need(language in ("en", "ru"), "language must be en or ru")
        if report_id:
            found = self.rows("SELECT * FROM reports WHERE report_id = ? AND language = ?", [report_id, language])
            need(found, f"no report {report_id}. Leave report_id and query empty for a list")
            return {"report": found[0], "notes": ["Weekly reports show the league as it was at their date. Later data can differ."]}
        if not query:
            return {"reports": self.rows("SELECT report_id, date, title FROM reports WHERE language = ? ORDER BY date DESC", [language])}
        words = re.findall(r"\w+", query)
        need(words, "query needs at least one word")
        need(1 <= limit <= 20, "limit must be between 1 and 20")
        # Word starts, so that "serve" also finds "serves"; any word may match, the best first.
        match = " OR ".join(f'"{w}"*' for w in words[:12])
        found = self.rows("SELECT f.report_id, r.date, f.title, snippet(reports_fts, 3, '', '', ' … ', 40) AS excerpt FROM reports_fts f "
                          "JOIN reports r ON r.report_id = f.report_id AND r.language = f.language "
                          "WHERE reports_fts MATCH ? AND f.language = ? ORDER BY bm25(reports_fts) LIMIT ?", [match, language, limit])
        return {"reports": found, "notes": ["Read a whole report with its report_id."]}

    def query_data(self, sql):
        need(len(sql) <= 10_000, "the query is too long")
        job = {"sql": sql, "rows": SQL_ROWS, "chars": SQL_CHARS, "seconds": SQL_SECONDS, "memory": SQL_MEMORY}
        need(_SQL_SLOTS.acquire(timeout=2 * SQL_SECONDS), "too many queries are running, try again in a moment")
        try:
            done = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("sqlbox.py")), str(self.database)],
                                  input=json.dumps(job), capture_output=True, text=True, timeout=SQL_SECONDS, check=False)
        except subprocess.TimeoutExpired:
            raise Problem(f"the query took longer than {SQL_SECONDS} seconds. Join on match_id, set_no and rally") from None
        finally:
            _SQL_SLOTS.release()
        need(done.returncode == 0 and done.stdout, "the query needs too much memory or time. Aggregate, or select fewer columns")
        result = json.loads(done.stdout)
        need("error" not in result, result.get("error"))
        return {"columns": result["columns"], "rows": result["rows"],
                "notes": ["The result is cut off. Aggregate, filter, or select fewer columns."] if result["cut"] else []}
