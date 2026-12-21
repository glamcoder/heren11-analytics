"""Facts derived from a report's own pinned metrics. No rendering. Standard library only."""
import datetime as dt

TEAM = "Spaarnestad HS 11"


def nevobo_points(hs11_sets, opp_sets):
    """Official Nevobo league points awarded to HS11 for a set score."""
    return {(4, 0): 5, (3, 1): 4, (3, 2): 3, (2, 3): 2, (1, 3): 1, (0, 4): 0}.get((hs11_sets, opp_sets))


def week_dates(week_str):
    y, w = map(int, week_str.split("-W"))
    monday = dt.date.fromisocalendar(y, w, 1)
    return monday, monday + dt.timedelta(days=6)


def short_venue(venue):
    if not venue:
        return ""
    return venue.split(",")[0].strip()


def next_hs11_fixture(metrics, opponent=None):
    fixtures = metrics.get("hs11_fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        fixtures = [
            f for f in (metrics.get("fixtures") or [])
            if isinstance(f, dict) and TEAM in (f.get("home"), f.get("away"))
        ]
    candidates = [f for f in (fixtures or []) if isinstance(f, dict)]
    if opponent:
        for f in candidates:
            if opponent in (f.get("home"), f.get("away")):
                return f
    return candidates[0] if candidates else None


def fixture_info(fixture):
    if not fixture:
        return None
    home_team = fixture.get("home", "")
    away_team = fixture.get("away", "")
    is_home = home_team == TEAM
    opponent = away_team if is_home else home_team
    url = str(fixture.get("url") or "")
    match_id = url.rstrip("/").split("/")[-1] if url else ""
    return {
        "opponent": str(opponent),
        "home": is_home,
        "home_team": str(home_team),
        "away_team": str(away_team),
        "date": str(fixture.get("date") or ""),
        "venue": str(fixture.get("venue") or ""),
        "short_venue": short_venue(str(fixture.get("venue") or "")),
        "match_id": match_id,
        "url": url,
    }


def standings_rows(metrics, next_opp=None):
    teams = metrics.get("teams") or {}
    changes = metrics.get("weekly_changes") or {}
    official = metrics.get("official_standings")
    raw_rows = []
    if isinstance(official, list) and official:
        for entry in official:
            if not isinstance(entry, dict) or "team" not in entry:
                continue
            name = str(entry["team"])
            t = teams.get(name, {})
            season = t.get("season", {}) if isinstance(t, dict) else {}
            ppm = float(entry.get("points_per_match") if entry.get("points_per_match") is not None else (season.get("points_per_match") or 0.0))
            played = int(entry.get("played") if entry.get("played") is not None else (season.get("played") or 0))
            wins = int(entry.get("wins") if entry.get("wins") is not None else (season.get("wins") or 0))
            losses = int(entry.get("losses") if entry.get("losses") is not None else (season.get("losses") or 0))
            sets_won = int(entry.get("sets_won") if entry.get("sets_won") is not None else (season.get("sets_won") or 0))
            sets_lost = int(entry.get("sets_lost") if entry.get("sets_lost") is not None else (season.get("sets_lost") or 0))
            set_diff = int(entry.get("set_diff") if entry.get("set_diff") is not None else (sets_won - sets_lost))
            r_for = int(entry.get("rally_for") if entry.get("rally_for") is not None else (season.get("rally_for") or 0))
            r_ag = int(entry.get("rally_against") if entry.get("rally_against") is not None else (season.get("rally_against") or 0))
            r_diff = int(entry.get("rally_diff") if entry.get("rally_diff") is not None else (r_for - r_ag))
            form = list(entry.get("recent_form") or season.get("recent_form") or [])
            ch = changes.get(name, {}) if isinstance(changes, dict) else {}
            raw_rows.append({
                "pos": int(entry.get("position") or 0),
                "pos_delta": int(ch.get("position_delta") or 0),
                "pts_delta": int(ch.get("points_delta") or 0),
                "rally_delta": int(ch.get("rally_diff_delta") or 0),
                "team": name,
                "played": played,
                "wins": wins,
                "losses": losses,
                "points": int(entry.get("points") if entry.get("points") is not None else (season.get("points") or 0)),
                "ppm": ppm,
                "sets_won": sets_won,
                "sets_lost": sets_lost,
                "set_diff": set_diff,
                "rally_for": r_for,
                "rally_against": r_ag,
                "rally_diff": r_diff,
                "heavy_losses": int(season.get("heavy_set_losses") or 0),
                "form": form,
                "is_ours": name == TEAM,
                "is_opp": bool(next_opp and name == next_opp),
            })
    else:
        ranking = metrics.get("reconstructed_ranking") or list(teams.keys())
        for idx, name in enumerate(ranking, start=1):
            t = teams.get(name, {})
            season = t.get("season", {}) if isinstance(t, dict) else {}
            ch = changes.get(name, {}) if isinstance(changes, dict) else {}
            raw_rows.append({
                "pos": int(t.get("reconstructed_position") or idx),
                "pos_delta": int(ch.get("position_delta") or 0),
                "pts_delta": int(ch.get("points_delta") or 0),
                "rally_delta": int(ch.get("rally_diff_delta") or 0),
                "team": str(name),
                "played": int(season.get("played") or 0),
                "wins": int(season.get("wins") or 0),
                "losses": int(season.get("losses") or 0),
                "points": int(season.get("points") or 0),
                "ppm": float(season.get("points_per_match") or 0.0),
                "sets_won": int(season.get("sets_won") or 0),
                "sets_lost": int(season.get("sets_lost") or 0),
                "set_diff": int(season.get("set_diff") or 0),
                "rally_for": int(season.get("rally_for") or 0),
                "rally_against": int(season.get("rally_against") or 0),
                "rally_diff": int(season.get("rally_diff") or 0),
                "heavy_losses": int(season.get("heavy_set_losses") or 0),
                "form": list(season.get("recent_form") or []),
                "is_ours": name == TEAM,
                "is_opp": bool(next_opp and name == next_opp),
            })
    ppm_sorted = sorted(raw_rows, key=lambda r: (-round(r["ppm"], 4), -r["points"], -r["set_diff"], -r["rally_diff"], r["pos"]))
    for rank, row in enumerate(ppm_sorted, start=1):
        row["ppm_rank"] = rank
    return raw_rows


def last_week_matches(metrics, monday):
    start = monday - dt.timedelta(days=7)
    seen = {}
    for team_name, tdata in (metrics.get("teams") or {}).items():
        for m in (tdata.get("matches") or []):
            dstr = str(m.get("date") or "")
            if not dstr:
                continue
            mday = dt.datetime.fromisoformat(dstr).date()
            if not (start <= mday < monday):
                continue
            opp = str(m.get("opponent") or "")
            is_home = bool(m.get("home", True))
            scores = m.get("scores") or []
            if is_home:
                home_t, away_t = team_name, opp
                home_sets, away_sets = int(m.get("won") or 0), int(m.get("lost") or 0)
                pairs = [(int(s[0]), int(s[1])) for s in scores if len(s) == 2]
            else:
                home_t, away_t = opp, team_name
                home_sets, away_sets = int(m.get("lost") or 0), int(m.get("won") or 0)
                pairs = [(int(s[1]), int(s[0])) for s in scores if len(s) == 2]
            key = (mday.isoformat(), home_t, away_t)
            if key not in seen:
                seen[key] = {
                    "date": dstr,
                    "day": mday,
                    "home": home_t,
                    "away": away_t,
                    "home_sets": home_sets,
                    "away_sets": away_sets,
                    "scores": pairs,
                    "is_ours": TEAM in (home_t, away_t),
                }
    return sorted(seen.values(), key=lambda x: (x["date"], not x["is_ours"], x["home"]))


def week_fixtures(metrics, monday):
    sunday = monday + dt.timedelta(days=7)
    out = []
    for f in (metrics.get("fixtures") or []):
        dstr = str(f.get("date") or "")
        if not dstr:
            continue
        fdt = dt.datetime.fromisoformat(dstr)
        if monday <= fdt.date() < sunday:
            url = str(f.get("url") or "")
            mid = url.rstrip("/").split("/")[-1] if url else ""
            out.append({
                "date": dstr,
                "dt": fdt,
                "home": str(f.get("home") or ""),
                "away": str(f.get("away") or ""),
                "venue": str(f.get("venue") or ""),
                "match_id": mid,
                "is_ours": TEAM in (f.get("home"), f.get("away")),
            })
    return sorted(out, key=lambda x: (x["date"], not x["is_ours"], x["home"]))


def days_since_last(metrics, team_name, ref_date):
    matches = ((metrics.get("teams") or {}).get(team_name) or {}).get("matches") or []
    dated = []
    for m in matches:
        dstr = str(m.get("date") or "")
        if dstr:
            dated.append((dt.datetime.fromisoformat(dstr).date(), m))
    dated = [pair for pair in dated if pair[0] <= ref_date]
    if not dated:
        return None, None
    dated.sort(key=lambda x: x[0])
    last_day = dated[-1][0]
    return (ref_date - last_day).days, last_day
