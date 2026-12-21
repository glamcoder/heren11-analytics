"""Fetch official HS11 match rosters from the Nevobo DWF (Digitaal Wedstrijdformulier).

DWF is the authoritative source for who was on each team's match form: shirt numbers,
libero and captain flags. It is NOT used for scores: scoresheets are usually filled
in after the match (set scores only, or batch-tapped points), so scores keep coming
from Nevobo RSS and the scoreboard API.

Public output (tracked, public repo) is built from an explicit allowlist:
  data/<season>/matches/<match_id>/roster.json (legacy layout: data/rosters/<season>/<match_id>.json)
    hs11:     shirt numbers + libero/captain/marked_played/approval   (allowed: public-data-policy)
    opponent: team name + counts only                                  (no opponent player attribution)
Names never leave the process unless --private-out points at a gitignored directory.

Credentials: DWF_USERNAME / DWF_PASSWORD (GitHub secrets in CI). Without them the
script exits 0 and does nothing, so forks and local syncs keep working.
"""
from __future__ import annotations

import argparse
import datetime
import http.cookiejar
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from sync import write_json

DWF = "https://dwf.nevobo.nl"
LOGIN_CHECK = "https://login.nevobo.nl/nl/login_check"
TEAM_CODE = "clk5c5a-hs-11"
CLUB_CODE = "CLK5C5A"
HS11 = "Spaarnestad HS 11"
SCHEMA_VERSION = 1
UA = "heren11-analytics-roster-sync/1"

Q_RESULTS = """
query($t: String!) { lookupResultsByTeam(teamId: $t) {
  id status reference timestamp
  teams { id clubCode name }
} }"""
Q_MATCH = """
fragment person on PersonOutput {
  ... on BackendPerson { first last name }
  ... on CustomPerson { first last name }
}
query($m: String!) { findMatch(id: $m) {
  id status reference timestamp
  teams { id clubCode name
    players { number isLibero isCaptain status hasPlayed person { ...person } } }
} }"""


class DwfError(RuntimeError):
    pass


class Client:
    def __init__(self) -> None:
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.opener.addheaders = [("User-Agent", UA)]

    def login(self, username: str, password: str) -> None:
        # DWF /login -> login.nevobo.nl OAuth authorize -> login form (sets the SSO session cookie).
        self.opener.open(f"{DWF}/login", timeout=30).read()
        body = urllib.parse.urlencode({"_username": username, "_password": password}).encode()
        # Successful form login redirects back through OAuth to dwf.nevobo.nl/login?code=..., which sets tokens.
        self.opener.open(urllib.request.Request(LOGIN_CHECK, data=body), timeout=30).read()
        if not any(c.name == "accessToken" and c.value and c.domain.endswith("dwf.nevobo.nl") for c in self.jar):
            raise DwfError("DWF login failed (no access token); check DWF_USERNAME/DWF_PASSWORD")

    def query(self, query: str, variables: dict) -> dict:
        req = urllib.request.Request(
            f"{DWF}/graphql",
            data=json.dumps({"query": query, "variables": variables}).encode(),
            headers={"Content-Type": "application/json", "Origin": DWF},
        )
        try:
            payload = json.loads(self.opener.open(req, timeout=60).read())
        except urllib.error.HTTPError as e:
            raise DwfError(f"DWF GraphQL HTTP {e.code}") from None
        if payload.get("errors"):
            # Error messages are server text about access/validation; they never contain roster data.
            raise DwfError("DWF GraphQL error: " + "; ".join(str(e.get("message"))[:200] for e in payload["errors"]))
        return payload.get("data") or {}


# ---------- pure helpers (unit tested) ----------

def parse_instant(value: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(datetime.timezone.utc)


def season_for(instant: datetime.datetime) -> str:
    start = instant.year if instant.month >= 7 else instant.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def nevobo_index(normalized: dict) -> dict[tuple[str, str, datetime.datetime], str]:
    """(home, away, kickoff UTC) -> Nevobo match id, for HS11 results and fixtures."""
    index = {}
    for row in (normalized.get("hs11_results") or []) + (normalized.get("hs11_fixtures") or []):
        m = re.search(r"/wedstrijd/(\d+)", row.get("url") or "")
        if m and row.get("date") and row.get("home") and row.get("away"):
            index[(row["home"], row["away"], parse_instant(row["date"]))] = m.group(1)
    return index


def resolve_match_id(match: dict, index: dict) -> str | None:
    teams = [t.get("name") for t in match.get("teams") or []]
    if len(teams) != 2 or not match.get("timestamp"):
        return None
    return index.get((teams[0], teams[1], parse_instant(match["timestamp"])))


def _int_number(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def public_roster(match: dict, match_id: str) -> dict:
    """Allowlisted public record. Never copies person fields."""
    teams = match.get("teams") or []
    ours = [t for t in teams if (t.get("clubCode") or "").upper() == CLUB_CODE and t.get("name") == HS11]
    theirs = [t for t in teams if t not in ours]
    if len(ours) != 1 or len(theirs) != 1:
        raise DwfError(f"match {match_id}: expected exactly one {HS11} team and one opponent")
    hs11, opp = ours[0], theirs[0]
    players = sorted(
        ({
            "number": _int_number(p.get("number")),
            "libero": bool(p.get("isLibero")),
            "captain": bool(p.get("isCaptain")),
            "marked_played": bool(p.get("hasPlayed")),
            "approval": str(p.get("status") or "").lower() or None,
        } for p in hs11.get("players") or []),
        key=lambda p: (p["number"] is None, p["number"] or 0),
    )
    opp_players = opp.get("players") or []
    return {
        "schema_version": SCHEMA_VERSION,
        "source": "nevobo-dwf",
        "match_id": match_id,
        "dwf_reference": match.get("reference"),
        "kickoff": parse_instant(match["timestamp"]).isoformat(),
        "home": teams[0].get("name"),
        "away": teams[1].get("name"),
        "hs11": {
            "team": HS11,
            "roster_size": len(players),
            "numbers": [p["number"] for p in players if p["number"] is not None],
            "players": players,
        },
        "opponent": {
            "team": opp.get("name"),
            "roster_size": len(opp_players),
            "libero_count": sum(1 for p in opp_players if p.get("isLibero")),
        },
    }


def private_roster(match: dict, match_id: str) -> dict:
    """Full roster with names, for gitignored local use only."""
    out = {"match_id": match_id, "dwf_reference": match.get("reference"), "kickoff": match.get("timestamp"), "teams": []}
    for t in match.get("teams") or []:
        out["teams"].append({
            "team": t.get("name"),
            "players": [{
                "number": _int_number(p.get("number")),
                "first": (p.get("person") or {}).get("first"),
                "last": (p.get("person") or {}).get("last"),
                "name": (p.get("person") or {}).get("name"),
                "libero": bool(p.get("isLibero")),
                "captain": bool(p.get("isCaptain")),
            } for p in t.get("players") or []],
        })
    return out


def assert_gitignored(path: pathlib.Path, repo: pathlib.Path) -> None:
    probe = path / "probe.json"
    result = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", str(probe)], check=False)
    if result.returncode != 0:
        raise DwfError(f"--private-out {path} is not gitignored; refusing to write names there")


# ---------- main ----------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent.parent)
    ap.add_argument("--private-out", type=pathlib.Path, help="also write name rosters here (must be gitignored)")
    args = ap.parse_args(argv)

    username, password = os.environ.get("DWF_USERNAME"), os.environ.get("DWF_PASSWORD")
    if not username or not password:
        print("DWF_USERNAME/DWF_PASSWORD not set; skipping DWF roster sync.")
        return 0
    repo = args.repo.resolve()
    if args.private_out:
        assert_gitignored(args.private_out.resolve(), repo)

    index = nevobo_index(json.loads((repo / "data/normalized.json").read_text(encoding="utf-8")))
    client = Client()
    client.login(username, password)
    results = client.query(Q_RESULTS, {"t": TEAM_CODE}).get("lookupResultsByTeam") or []

    written = unchanged = skipped = 0
    for ref in sorted(results, key=lambda m: m.get("timestamp") or ""):
        if ref.get("status") != "FINISHED":
            skipped += 1
            continue
        match_id = resolve_match_id(ref, index)
        if match_id is None:
            print(f"  skip {ref.get('reference')}: no matching Nevobo HS11 result")
            skipped += 1
            continue
        match = client.query(Q_MATCH, {"m": ref["id"]}).get("findMatch")
        if not match:
            print(f"  skip {match_id}: match not readable")
            skipped += 1
            continue
        record = public_roster(match, match_id)
        from roster import data_roster_path
        target = data_roster_path(repo / "data", season_for(parse_instant(match["timestamp"])), match_id, for_write=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        if write_json(target, record):
            written += 1
        else:
            unchanged += 1
        if args.private_out:
            args.private_out.mkdir(parents=True, exist_ok=True)
            write_json(args.private_out / f"{match_id}.json", private_roster(match, match_id))
        print(f"  {match_id} {record['dwf_reference']}: HS11 roster {record['hs11']['roster_size']}, "
              f"opponent roster {record['opponent']['roster_size']}")
    print(f"DWF rosters: {written} written, {unchanged} unchanged, {skipped} skipped")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except DwfError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
