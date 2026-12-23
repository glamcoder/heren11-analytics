"""Client for the Nevobo DWF (Digitaal Wedstrijdformulier) GraphQL API, one instance per signed-in person.

The API is unofficial: queries and mutations are the ones DWF's own web app sends.
Writing is off unless the instance is created with writes=True; `mutate` is the only
way to change anything, and it refuses first and talks to DWF second.
"""
from __future__ import annotations

import http.client
import http.cookiejar
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

DWF_URL = "https://dwf.nevobo.nl"
LOGIN_URL = "https://login.nevobo.nl"
UA = "hs11-roster-app/1"
MAX_RESPONSE = 8 * 1024 * 1024

PERSON = """person { __typename
  ... on BackendPerson { id name first last picture hash }
  ... on CustomPerson { id name birthDate first last } }"""
TEAM = f"""teams {{ id name teamLoaded
  players {{ id number isLibero isCaptain {PERSON} }}
  teamOfficials {{ id role {PERSON} }}
  issues {{ type }} }}"""
Q_WHOAMI = "query whoami { whoami { userId givenName familyName clubs } }"
Q_MATCHES = """query lookupMatchesByTeam($teamId: String!) { lookupMatchesByTeam(teamId: $teamId) {
  id status reference timestamp teams { id name } } }"""
Q_MATCH = f"""query findMatch($matchId: String!) {{ findMatch(id: $matchId) {{
  id status reference timestamp location {{ name city }}
  configuration {{ playersMax {{ regular libero }} }}
  isEditableIn {{ teams }}
  {TEAM}
  scoresheets {{ id isDemo }} }} }}"""
Q_DEFAULTS = """query findTeam($teamId: String!) { findTeam(teamId: $teamId) {
  id name isCompositionEditable
  players { number isLibero isCaptain isDefault person { id name first last picture hash } }
  teamOfficials { role isDefault person { id name first last picture hash } } } }"""
Q_PERSON = """query lookupPerson($query: String!, $matchId: String, $teamId: String, $officialId: String) {
  lookupPerson(query: $query, matchId: $matchId, teamId: $teamId, officialId: $officialId) {
    id name first last picture hash } }"""


def _prep(name: str, arg: str = "", kind: str = "", ident: str = "") -> str:
    """A preparation_* mutation: one input object or one id, plus team, match and device."""
    var = f"${arg}: {kind}!, " if arg else f"${ident}: String!, "
    use = f"{arg}: ${arg}, " if arg else f"{ident}: ${ident}, "
    return (f"mutation {name}({var}$teamId: String!, $matchId: String!, $deviceId: String!) {{ "
            f"{name}({use}teamId: $teamId, matchId: $matchId, deviceId: $deviceId) {{ teams {{ id }} }} }}")


_DEF_PLAYER = ("($number: Float, $personId: String!, $teamId: String!, $isLibero: Boolean!, "
               "$isCaptain: Boolean!, $isDefault: Boolean!)")
_DEF_PLAYER_ARGS = ("(number: $number, personId: $personId, teamId: $teamId, isLibero: $isLibero, "
                    "isCaptain: $isCaptain, isDefault: $isDefault)")
MUTATIONS = {
    "preparation_loadDefaultTeam": (
        "mutation loadDefaultTeam($teamId: String!, $matchId: String!) { "
        "preparation_loadDefaultTeam(teamId: $teamId, matchId: $matchId) { teams { id } } }"),
    "preparation_addBackendPlayer": _prep("preparation_addBackendPlayer", "player", "AddBackendPlayerInput"),
    "preparation_modifyBackendPlayer": _prep("preparation_modifyBackendPlayer", "player", "ModifyBackendPlayerInput"),
    "preparation_modifyCustomPlayer": _prep("preparation_modifyCustomPlayer", "player", "ModifyCustomPlayerInput"),
    "preparation_removePlayer": _prep("preparation_removePlayer", ident="playerId"),
    "preparation_addBackendTeamOfficial": _prep(
        "preparation_addBackendTeamOfficial", "teamOfficial", "AddBackendTeamOfficialInput"),
    "preparation_modifyBackendTeamOfficial": _prep(
        "preparation_modifyBackendTeamOfficial", "teamOfficial", "ModifyBackendTeamOfficialInput"),
    "preparation_removeTeamOfficial": _prep("preparation_removeTeamOfficial", ident="teamOfficialId"),
    "default_team_add_player": (
        f"mutation default_team_add_player{_DEF_PLAYER} {{ default_team_add_player{_DEF_PLAYER_ARGS} {{ number }} }}"),
    "default_team_update_player": (
        f"mutation default_team_update_player{_DEF_PLAYER} {{ "
        f"default_team_update_player{_DEF_PLAYER_ARGS} {{ number }} }}"),
    "default_team_add_team_official": (
        "mutation default_team_add_team_official($role: teamofficial_role!, $isDefault: Boolean!, "
        "$personId: String!, $teamId: String!) { default_team_add_team_official(role: $role, "
        "isDefault: $isDefault, personId: $personId, teamId: $teamId) { role } }"),
    "default_team_update_team_official": (
        "mutation default_team_update_team_official($originalRole: teamofficial_role!, $role: teamofficial_role!, "
        "$isDefault: Boolean!, $personId: String!, $teamId: String!) { default_team_update_team_official("
        "originalRole: $originalRole, role: $role, isDefault: $isDefault, personId: $personId, teamId: $teamId) "
        "{ role } }"),
}


class DwfError(RuntimeError):
    """DWF answered, but refused or made no sense. The text is safe to show."""


class BadLogin(DwfError):
    pass


class SessionExpired(DwfError):
    pass


class Unreachable(DwfError):
    pass


class ReadOnly(DwfError):
    pass


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects between DWF and the Nevobo login only, so credentials never go elsewhere."""

    def __init__(self, origins: set[str]) -> None:
        self.origins = origins

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if _origin(newurl) not in self.origins:
            raise Unreachable("DWF redirected to an unexpected address; stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _origin(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


class Client:
    def __init__(self, dwf: str = DWF_URL, login: str = LOGIN_URL, writes: bool = False) -> None:
        self.dwf, self.login_url, self.writes = dwf.rstrip("/"), login.rstrip("/"), writes
        self.device = str(uuid.uuid4())  # DWF's web app also makes up one id per browser
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar), _Redirects({_origin(self.dwf), _origin(self.login_url)}))
        self.opener.addheaders = [("User-Agent", UA)]
        self._renew_lock, self._generation = threading.Lock(), 0

    # ---------- transport ----------

    def _open(self, request, timeout: int = 30) -> bytes:
        try:
            with self.opener.open(request, timeout=timeout) as resp:
                body = resp.read(MAX_RESPONSE + 1)
        except urllib.error.HTTPError:
            raise
        except (OSError, http.client.HTTPException) as exc:
            raise Unreachable("DWF can't be reached right now. Try again in a minute.") from exc
        if len(body) > MAX_RESPONSE:
            raise DwfError("DWF sent an unexpectedly large answer.")
        return body

    def _token(self) -> str | None:
        host = urllib.parse.urlsplit(self.dwf).hostname
        return next((c.value for c in self.jar if c.name == "accessToken" and c.domain.lstrip(".") == host), None)

    def login(self, username: str, password: str) -> None:
        """Sign in the way the browser does. The password is used for one request and not kept."""
        try:
            self._open(f"{self.dwf}/login")
            body = urllib.parse.urlencode({"_username": username, "_password": password}).encode()
            self._open(urllib.request.Request(f"{self.login_url}/nl/login_check", data=body))
        except urllib.error.HTTPError as exc:
            if exc.code not in (400, 401, 403, 422):
                raise Unreachable("The Nevobo login isn't working right now. Try again in a minute.") from exc
        if not self._token():
            raise BadLogin("Nevobo didn't accept this username and password.")

    def _renew(self, seen: int) -> None:
        """Get new DWF cookies from the still-open Nevobo session, without a password."""
        with self._renew_lock:
            if self._generation != seen:
                return  # another request already did it
            old = self._token()
            for c in [c for c in self.jar if c.name == "accessToken"]:
                self.jar.clear(c.domain, c.path, c.name)
            try:
                self._open(f"{self.dwf}/login")
            except urllib.error.HTTPError as exc:
                raise SessionExpired("Your session ended. Sign in again.") from exc
            if not self._token() or self._token() == old:
                raise SessionExpired("Your session ended. Sign in again.")
            self._generation += 1

    def _post(self, document: str, variables: dict) -> dict:
        req = urllib.request.Request(
            f"{self.dwf}/graphql", data=json.dumps({"query": document, "variables": variables}).encode(),
            headers={"Content-Type": "application/json", "Origin": self.dwf})
        try:
            raw = self._open(req)
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                raise SessionExpired("Your session ended. Sign in again.") from exc
            if exc.code >= 500:
                raise Unreachable("DWF has a problem right now. Try again in a minute.") from exc
            try:
                raw = exc.read(MAX_RESPONSE)
            except (OSError, http.client.HTTPException):
                raise Unreachable("DWF can't be reached right now. Try again in a minute.") from None
            if b'"errors"' not in raw:
                raise DwfError("DWF refused this request.") from None
        try:
            payload = json.loads(raw)
        except ValueError:
            raise DwfError("DWF sent an answer this app doesn't understand.") from None
        errors = payload.get("errors") if isinstance(payload, dict) else [{}]
        if errors:
            text = " ".join(str(e.get("message")) for e in errors if isinstance(e, dict))
            codes = {(e.get("extensions") or {}).get("code") for e in errors if isinstance(e, dict)}
            if "access token" in text.lower() or "UNAUTHENTICATED" in codes:
                raise SessionExpired("Your session ended. Sign in again.")
            # Its text can repeat what we sent (names, birth dates), so only the code goes further.
            code = next((str(c)[:40] for c in codes if c), "no code")
            raise DwfError(f"DWF refused this request ({code}).")
        return payload.get("data") or {}

    def _call(self, document: str, variables: dict) -> dict:
        seen = self._generation
        try:
            return self._post(document, variables)
        except SessionExpired:  # refused before anything ran, so one repeat is safe for writes too
            self._renew(seen)
            return self._post(document, variables)

    def query(self, document: str, **variables):
        if not document.lstrip().startswith("query"):
            raise ReadOnly("not a query")
        return next(iter(self._call(document, variables).values()), None)

    def mutate(self, name: str, variables: dict) -> None:
        if not self.writes:
            raise ReadOnly("Saving is switched off.")
        if name.startswith("preparation_") and name != "preparation_loadDefaultTeam":
            variables = {**variables, "deviceId": self.device}
        if self._call(MUTATIONS[name], variables).get(name) is None:
            raise DwfError("DWF didn't confirm the change.")

    # ---------- reads ----------

    def whoami(self) -> dict:
        return self.query(Q_WHOAMI) or {}

    def matches(self, team: str) -> list[dict]:
        return self.query(Q_MATCHES, teamId=team) or []

    def match(self, match_id: str) -> dict:
        found = self.query(Q_MATCH, matchId=match_id)
        if not found:
            raise DwfError("DWF doesn't know this match.")
        return found

    def defaults(self, team: str) -> dict:
        found = self.query(Q_DEFAULTS, teamId=team)
        if not found:
            raise DwfError("DWF has no default team for HS 11.")
        return found

    def people(self, text: str, team: str, match_id: str | None) -> list[dict]:
        return self.query(Q_PERSON, query=text, teamId=team, matchId=match_id, officialId=None) or []
