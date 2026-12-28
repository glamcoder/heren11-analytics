#!/usr/bin/env python3
"""HS11 MCP server: lets an LLM answer questions about our matches. See docs/mcp-server.md.

Read-only. Sign-in is Cloudflare Access with Managed OAuth; this server checks the signed pass
that Access adds to every request, as the tagger does.

Settings (environment):
  MCP_HOST, MCP_PORT    where to listen (default 127.0.0.1:8768)
  MCP_ACCESS_DOMAIN     <team>.cloudflareaccess.com
  MCP_ACCESS_AUD        audience tag of the Access application. Without both, the server answers
                        nobody, unless it listens on this computer only (development)
  MCP_ORIGIN            public https address
  MCP_DATA_DIR          folder for match data pulled from GitHub. Empty: only the data in this checkout
  MCP_REFRESH_MINUTES   how often to look for new data (default 15)
  MCP_VIDEOS_DIR        recordings/work, read for the YouTube alignment of the tagger (videos.json)
  GITHUB_REPO           owner/name (default glamcoder/heren11-analytics)
"""
from __future__ import annotations

import contextlib
import ipaddress
import json
import os
import re
import sys
import tempfile
import threading
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

import anyio.to_thread
import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from starlette.responses import PlainTextResponse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import queries  # noqa: E402
import store  # noqa: E402
import access  # noqa: E402  (apps/tagger)
import tagger_update  # noqa: E402  (apps/tagger)

DEFAULT_REPO = "glamcoder/heren11-analytics"
INSTRUCTIONS = """Statistics of the volleyball team Spaarnestad HS 11 (HS11, "we", "us"): league, matches, rallies, line-ups,
player counts and published reports. Start with get_overview: it explains the terms and what the data can't say.
Prefer the named tools; they apply the team's counting rules. Use query_data for anything they don't cover.
Pass on the limits in `notes` when they affect the answer. Players are shirt numbers: never guess names.
Answer in the language of the question."""


def log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


class Source:
    """The current data. Looks for newer data in the background and swaps it in whole."""

    def __init__(self, repo: Path, updater=None, videos: Path | None = None) -> None:
        self.repo, self.updater, self.videos = Path(repo), updater, videos
        self._folder = Path(tempfile.mkdtemp(prefix="hs11-mcp-"))
        self._built, self._files, self._seen = 0, [], None
        self.current: queries.Analytics | None = None

    def _where(self):
        root, info = self.updater.current() if self.updater else (None, None)
        return root or self.repo, info or tagger_update.deployed_revision(self.repo)

    def _state(self, root, info):
        files = sorted(self.videos.glob("*/tagging/videos.json")) if self.videos else []
        return str(root), info.get("sha"), tuple((str(f), f.stat().st_mtime_ns) for f in files)

    def load(self) -> bool:
        """Build a new version if something changed. If that fails, the version in use stays."""
        root, info = self._where()
        state = self._state(root, info)
        if state == self._seen:
            return False
        try:
            fresh = self._build(root, info)
        except Exception as exc:  # any data problem: keep answering with what works
            # Not marked as seen: the cause can be a full disk, so the next round tries again.
            log(f"data {info.get('sha') or root}: not usable ({type(exc).__name__}: {exc})")
            state = None
            if self.current or Path(root) == self.repo:
                return False
            fresh = self._build(self.repo, tagger_update.deployed_revision(self.repo))
        self.current, self._seen = fresh, state
        for old in self._files[:-2]:  # an answer may still be reading the version before
            old.unlink(missing_ok=True)
        self._files = self._files[-2:]
        log(f"data {fresh.revision.get('sha') or 'of this checkout'} loaded" + "".join(f"\n  {w}" for w in fresh.warnings))
        return True

    def _build(self, root, info):
        self._built += 1
        target = self._folder / f"{self._built}.db"
        warnings = store.build(root, target, self.videos)
        self._files.append(target)
        return queries.Analytics(target, root, {k: info.get(k) for k in ("sha", "date")}, warnings)

    def refresh(self) -> None:
        if self.updater:
            status = self.updater.start(background=False)
            if status["state"] == "failed":
                log(f"pull from GitHub failed: {status.get('error')}")
        self.load()

    def watch(self, minutes: float, stop: threading.Event) -> None:
        while True:
            try:
                self.refresh()
            except Exception as exc:  # the next round tries again
                log(f"refresh failed: {type(exc).__name__}: {exc}")
            if stop.wait(minutes * 60):
                return


# ---------------------------------------------------------------- parameters
MatchIds = Annotated[list[str] | None, Field(description="Match ids from list_matches")]
Opponent = Annotated[str | None, Field(description="Team name or a clear part of it, for example 'Jonas'")]
DateFrom = Annotated[str | None, Field(description="First day, YYYY-MM-DD")]
DateTo = Annotated[str | None, Field(description="Last day, YYYY-MM-DD")]
LastMatches = Annotated[int | None, Field(description="Only the newest N analysed matches of the selection", ge=1)]
Home = Annotated[bool | None, Field(description="true = home matches, false = away matches")]
Sets = Annotated[list[int] | None, Field(description="Set numbers 1..5")]
OnCourt = Annotated[list[int] | None, Field(description="Only rallies with all these players on court (shirt numbers)")]
OffCourt = Annotated[list[int] | None, Field(description="Only rallies with none of these players on court")]
Rotations = Annotated[list[Literal["R1", "R2", "R3", "R4", "R5", "R6"]] | None, Field(description="Our rotations")]
Side = Literal["us", "them"]
Serving = Annotated[Side | None, Field(description="Who serves. them = we receive (side-out)")]
Winner = Annotated[Side | None, Field(description="Who won the rally")]
Outcomes = Annotated[list[Literal[queries.OUTCOMES]] | None, Field(description="How the rally ended; combine with winner")]
MaxDifference = Annotated[int | None, Field(description="Score difference before the rally at most this, for close moments", ge=0)]
MinScore = Annotated[int | None, Field(description="The leading team has at least this many points before the rally", ge=0)]
ContactPlayer = Annotated[int | None, Field(description="Only rallies with a tagged contact by this player")]
ContactSkill = Annotated[Literal[tuple(queries.SKILLS)] | None, Field(description="Skill of that contact")]
ContactResult = Annotated[str | None, Field(description="Its result, for example kill, ace, error, positive. Needs contact_skill")]


class Result(BaseModel):
    """One assumed result, home team first. Give match_id, or both teams."""
    match_id: str | None = None
    home: str | None = None
    away: str | None = None
    home_sets: int
    away_sets: int


def make_server(source: Source) -> MCPServer:
    server = MCPServer("hs11-analytics", title="Spaarnestad HS 11", version="1.0", instructions=INSTRUCTIONS,
                       log_level="WARNING")  # below that the SDK logs parts of questions
    # A tool that changes something must not use this. It needs its own check of who is asking (docs/mcp-server.md).
    read_only = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

    def answer(name: str, **arguments) -> str:
        if source.current is None:
            raise ToolError("the data is still loading, try again in a minute")
        try:
            result = getattr(source.current, name)(**arguments)
        except queries.Problem as exc:
            raise ToolError(str(exc)) from None
        return json.dumps(result, ensure_ascii=False, separators=(",", ":"))

    def tool(title, description=None):
        return server.tool(title=title, description=description, annotations=read_only, structured_output=False)

    @tool("Overview")
    def get_overview() -> str:
        """What data there is, how fresh and complete it is, what the terms mean, and the rules for using it. Call this first."""
        return answer("get_overview")

    @tool("Matches")
    def list_matches(status: Literal["all", "played", "planned"] = "all", opponent: Opponent = None, date_from: DateFrom = None,
                     date_to: DateTo = None, home: Home = None) -> str:
        """Our results and coming matches, with ids for the other tools."""
        return answer("list_matches", status=status, opponent=opponent, date_from=date_from, date_to=date_to, home=home)

    @tool("One match")
    def get_match(match_id: str) -> str:
        """Everything about one of our matches: sets, win rates by serve, rotation and set, endings, line-ups, substitutions, gaps in the data."""
        return answer("get_match", match_id=match_id)

    @tool("League table")
    def get_standings(as_of: Annotated[str | None, Field(description="Table after this day, YYYY-MM-DD. Empty = the official table now")] = None,
                      venue: Literal["all", "home", "away"] = "all") -> str:
        """The league table, now or on an earlier day, over all, home or away matches."""
        return answer("get_standings", as_of=as_of, venue=venue)

    @tool("What if")
    def simulate_standings(results: Annotated[list[Result], Field(min_length=1, max_length=90)]) -> str:
        """The league table after assumed results of coming league matches of any teams. For "if we win", run 4-0, 3-1 and 3-2: they give 5, 4 and 3 points."""
        return answer("simulate_standings", results=[r.model_dump() for r in results])

    @tool("One team")
    def get_team(team: Annotated[str, Field(description="Team name or a clear part of it")]) -> str:
        """A team in the league: results, form, home and away, results per set number, matches against us. No single players."""
        return answer("get_team", team=team)

    @tool("Our players")
    def list_players() -> str:
        """Our players by shirt number: position, matches on the match form, matches, sets and rallies on court."""
        return answer("list_players")

    @tool("Player counts")
    def get_player_stats(players: Annotated[list[int] | None, Field(description="Shirt numbers. Empty = everyone")] = None,
                         match_ids: MatchIds = None, opponent: Opponent = None, date_from: DateFrom = None, date_to: DateTo = None,
                         last_matches: LastMatches = None, home: Home = None, sets: Sets = None,
                         group_by: Literal["total", "match", "set"] = "total") -> str:
        """Tagged serves, receptions, attacks and blocks per player, and rallies won and lost while on court."""
        return answer("get_player_stats", players=players, match_ids=match_ids, opponent=opponent, date_from=date_from, date_to=date_to,
                      last_matches=last_matches, home=home, sets=sets, group_by=group_by)

    @tool("Rally statistics")
    def get_rally_stats(
            group_by: Annotated[list[Literal[tuple(queries.GROUPS)]] | None, Field(
                description="Split by up to 3 of these. rotation = R1..R6 (Russian: расстановка), player = everyone on court, lineup = the six on court, server = our server", max_length=3)] = None,
            match_ids: MatchIds = None, opponent: Opponent = None, date_from: DateFrom = None, date_to: DateTo = None,
            last_matches: LastMatches = None, home: Home = None, sets: Sets = None, on_court: OnCourt = None, off_court: OffCourt = None,
            rotations: Rotations = None, serving: Serving = None, winner: Winner = None, outcomes: Outcomes = None,
            max_point_difference: MaxDifference = None, min_score: MinScore = None, contact_player: ContactPlayer = None,
            contact_skill: ContactSkill = None, contact_result: ContactResult = None) -> str:
        """Points won and lost, for any slice of the rallies. For example: points with a player on court, the best rotation of a match, results in close endings, which pair works best."""
        return answer("get_rally_stats", **{k: v for k, v in locals().items() if k != "answer"})

    @tool("Find rallies")
    def find_rallies(
            match_ids: MatchIds = None, opponent: Opponent = None, date_from: DateFrom = None, date_to: DateTo = None,
            last_matches: LastMatches = None, home: Home = None, sets: Sets = None, on_court: OnCourt = None, off_court: OffCourt = None,
            rotations: Rotations = None, serving: Serving = None, winner: Winner = None, outcomes: Outcomes = None,
            max_point_difference: MaxDifference = None, min_score: MinScore = None, contact_player: ContactPlayer = None,
            contact_skill: ContactSkill = None, contact_result: ContactResult = None,
            limit: Annotated[int, Field(ge=1, le=100)] = 20, offset: Annotated[int, Field(ge=0)] = 0) -> str:
        """The single rallies behind a number, with score, ending, our tagged contacts and a YouTube link to the moment."""
        return answer("find_rallies", **{k: v for k, v in locals().items() if k != "answer"})

    @tool("Line-up")
    def get_lineup(match_id: str, set_no: Annotated[int, Field(ge=1, le=5)],
                   score_us: Annotated[int | None, Field(description="Our points at the moment. Empty = start of the set")] = None,
                   score_them: Annotated[int | None, Field(description="Their points at the moment")] = None) -> str:
        """Who was on court at a moment of a set: positions, server, rotation, libero, and the substitutions of the set."""
        return answer("get_lineup", match_id=match_id, set_no=set_no, score_us=score_us, score_them=score_them)

    @tool("Reports")
    def search_reports(query: Annotated[str | None, Field(description="Words to look for. Empty = list all reports")] = None,
                       report_id: Annotated[str | None, Field(description="Read this whole report")] = None,
                       language: Literal["en", "ru"] = "en", limit: Annotated[int, Field(ge=1, le=20)] = 5) -> str:
        """The team's published match reviews and weekly reports: list, search, or read one. Search in the language you ask for."""
        return answer("search_reports", query=query, report_id=report_id, language=language, limit=limit)

    @tool("SQL query", f"Run one read-only SQLite SELECT for questions the other tools don't cover. At most {queries.SQL_ROWS} rows "
          f"and {queries.SQL_SECONDS} seconds.\nJoin rally tables on match_id, set_no and rally. For win rates use matches with "
          f"rates_allowed = 1. Text in brackets explains a column.\n\n{store.schema_text()}")
    def query_data(sql: str) -> str:
        return answer("query_data", sql=sql)

    return server


# ---------------------------------------------------------------- web server
class Gate:
    """Lets a request through only with a valid Cloudflare Access pass. check: None = this computer only."""

    def __init__(self, app, check: access.Access | None, open_to_all: bool = False) -> None:
        self.app, self.check, self.open = app, check, open_to_all

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.open:
            return await self.app(scope, receive, send)
        if scope["path"] == "/healthz":
            return await PlainTextResponse("ok")(scope, receive, send)
        if self.check is None:
            return await PlainTextResponse("The sign-in is not set up yet.", 503)(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        try:
            person = await anyio.to_thread.run_sync(self.check.person, headers.get("cf-access-jwt-assertion"))
        except access.Unavailable:
            return await PlainTextResponse("Cloudflare can't be reached to check sign-ins.", 503)(scope, receive, send)
        if not person:
            return await PlainTextResponse("Sign in through the public address of this server.", 401)(scope, receive, send)
        what = re.sub(r"[^\w/ -]", "?", f"{headers.get('mcp-method', '')} {headers.get('mcp-name', '')}")[:100].strip()
        log(f"{person} {scope['method']} {what}".rstrip())
        return await self.app(scope, receive, send)


def is_loopback(host: str) -> bool:
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def make_app(source: Source, host: str, check=None, origin: str = ""):
    local = is_loopback(host)
    if local:
        allowed = TransportSecuritySettings(allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
                                            allowed_origins=["http://127.0.0.1:*", "http://localhost:*"])
    else:
        # Cloudflare passes on the public name. Without a known name the pass alone decides.
        name = urlsplit(origin).hostname
        allowed = TransportSecuritySettings(allowed_hosts=[name] if name else [], validate_host=bool(name),
                                            allowed_origins=[origin] if origin else [])
    # No sessions: every request stands alone, so a restart never breaks a chat.
    app = make_server(source).streamable_http_app(streamable_http_path="/mcp", json_response=True, stateless_http=True,
                                                  transport_security=allowed, host=host, max_request_body_size=256 * 1024)
    return Gate(app, check, open_to_all=local and check is None)


def main(env=os.environ) -> int:
    host, port = env.get("MCP_HOST", "127.0.0.1"), int(env.get("MCP_PORT", "8768"))
    domain, audience = env.get("MCP_ACCESS_DOMAIN", "").strip(), env.get("MCP_ACCESS_AUD", "").strip()
    origin = env.get("MCP_ORIGIN", "").strip().rstrip("/")
    check = None
    if audience:
        if not (access.DOMAIN.fullmatch(domain) and access.AUDIENCE.fullmatch(audience)):
            log("Set MCP_ACCESS_DOMAIN to <team>.cloudflareaccess.com and MCP_ACCESS_AUD to the audience tag (64 characters).")
            return 2
        check = access.Access(domain, audience)
    if origin and not re.fullmatch(r"https://[A-Za-z0-9.-]+", origin):
        log("MCP_ORIGIN must be https://<hostname>, no path.")
        return 2
    updater = None
    if env.get("MCP_DATA_DIR"):
        updater = tagger_update.Updater(env["MCP_DATA_DIR"], env.get("GITHUB_REPO") or DEFAULT_REPO, fallback=store.REPO)
    videos = Path(env["MCP_VIDEOS_DIR"]) if env.get("MCP_VIDEOS_DIR") else store.REPO / "recordings/work"
    source = Source(store.REPO, updater, videos)
    source.load()
    stop = threading.Event()
    threading.Thread(target=source.watch, args=(float(env.get("MCP_REFRESH_MINUTES") or 15), stop), daemon=True).start()
    log(f"HS11 MCP server on http://{host}:{port}/mcp  sign-in "
        + ("Cloudflare Access" if check else "off (this computer only)" if is_loopback(host) else "NOT SET UP: nobody gets an answer"))
    with contextlib.suppress(KeyboardInterrupt):
        uvicorn.run(make_app(source, host, check, origin), host=host, port=port, log_level="warning", access_log=False,
                    server_header=False, proxy_headers=False)
    stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
