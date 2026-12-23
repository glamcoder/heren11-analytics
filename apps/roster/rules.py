"""Squad rules and the steps that turn what DWF has into what someone asked for. No network here.

A draft is {"players": [{"person", "number", "captain", "libero"}], "coach": person id or None}
and lists only the people who play.
"""
from __future__ import annotations

import hashlib
import json
import uuid

# What Nevobo's own match configuration allows: (regular players, liberos). Used if a match doesn't say.
SQUADS = {(5, 0)} | {(r, n) for r in range(6, 13) for n in (0, 1, 2)} - {(12, 1)}


class DraftError(ValueError):
    pass


class UnknownPerson(DraftError):
    def __init__(self, person: str) -> None:
        super().__init__("One person you added has to be looked up again. They were taken off; add them again.")
        self.person = person


def read_draft(raw) -> dict:
    """Check the shape of a draft from the browser and drop everything unknown."""
    if not isinstance(raw, dict) or not isinstance(raw.get("players"), list) or len(raw["players"]) > 40:
        raise DraftError("The roster is incomplete. Reload the page.")
    players = []
    for p in raw["players"]:
        if not isinstance(p, dict) or not isinstance(p.get("person"), str) or not 0 < len(p["person"]) <= 100:
            raise DraftError("The roster is incomplete. Reload the page.")
        number = p.get("number")
        if number is not None and (type(number) is not int or not 1 <= number <= 999):
            raise DraftError("Shirt numbers go from 1 to 999.")
        players.append({"person": p["person"], "number": number,
                        "captain": p.get("captain") is True, "libero": p.get("libero") is True})
    if len({p["person"] for p in players}) != len(players):
        raise DraftError("Someone is on the roster twice. Reload the page.")
    coach = raw.get("coach")
    if coach is not None and (not isinstance(coach, str) or not 0 < len(coach) <= 100):
        raise DraftError("The coach is not valid. Reload the page.")
    return {"players": players, "coach": coach}


def check_draft(draft: dict, squads=SQUADS) -> None:
    players = draft["players"]
    numbers = [p["number"] for p in players]
    if None in numbers:
        raise DraftError("A shirt number is missing.")
    twice = sorted({n for n in numbers if numbers.count(n) > 1})
    if twice:
        raise DraftError(f"Two players have number {twice[0]}.")
    if sum(p["captain"] for p in players) != 1:
        raise DraftError("Choose one captain.")
    liberos = sum(p["libero"] for p in players)
    if (len(players) - liberos, liberos) not in squads:
        raise DraftError(f"Nevobo doesn't allow {len(players) - liberos} players plus {liberos} "
                         f"libero{'' if liberos == 1 else 's'}.")


def squads_of(match: dict) -> set:
    rows = (match.get("configuration") or {}).get("playersMax") or []
    return {(r["regular"], r["libero"]) for r in rows} or SQUADS


def person_id(entry: dict) -> str:
    return entry["person"]["id"]


def first_name(entry: dict) -> str:
    p = entry["person"]
    return p.get("first") or p.get("name") or "Unknown"


def _number(value) -> int | None:
    return int(value) if value is not None else None


def _wanted(p: dict) -> tuple:
    return p["number"], p["captain"], p["libero"]


def _current(p: dict) -> tuple:
    return _number(p.get("number")), bool(p.get("isCaptain")), bool(p.get("isLibero"))


def _describe(name: str, before: tuple, after: tuple) -> str:
    out = []
    if before[0] != after[0]:
        out.append(f"number {after[0]}")
    for i, role in ((1, "captain"), (2, "libero")):
        if before[i] != after[i]:
            out.append(role if after[i] else f"no longer {role}")
    return f"{name}: {', '.join(out)}"


def _step(key: str, text: str, mutation: str, **variables) -> dict:
    return {"key": key, "text": text, "mutation": mutation, "variables": variables}


def _need(people: dict, pid: str) -> dict:
    if pid not in people:
        raise UnknownPerson(pid)
    return people[pid]


def match_steps(match_id: str, team: dict, draft: dict, people: dict, one_coach: bool = False) -> list[dict]:
    """Mutations that make this match's roster equal the draft. Empty when it already does.

    one_coach: the coach is being changed, so any other coach must go, even if the right one is shown.
    """
    at = {"matchId": match_id, "teamId": team["id"]}
    want = {p["person"]: p for p in draft["players"]}
    have = {person_id(p): p for p in team["players"]}
    steps = [_step(f"p:{pid}", f"{first_name(p)} not playing", "preparation_removePlayer", playerId=p["id"], **at)
             for pid, p in have.items() if pid not in want]
    changes = []
    for pid, p in have.items():
        if pid not in want or _current(p) == _wanted(want[pid]):
            continue
        number, captain, libero = _wanted(want[pid])
        player = {"id": p["id"], "isCaptain": captain, "isLibero": libero, "number": number}
        kind = "Backend"
        if p["person"].get("__typename") == "CustomPerson":  # someone without a Nevobo membership
            kind = "Custom"
            player["person"] = {k: p["person"].get(k) for k in ("birthDate", "first", "id", "last")}
        changes.append((captain, _step(f"p:{pid}", _describe(first_name(p), _current(p), _wanted(want[pid])),
                                       f"preparation_modify{kind}Player", player=player, **at)))
    # The old captain steps down before the new one is named.
    steps += [s for _, s in sorted(changes, key=lambda c: c[0])]
    for pid, p in want.items():
        if pid in have:
            continue
        person = _need(people, pid)
        steps.append(_step(f"p:{pid}", f"{person.get('first') or person.get('name')} playing",
                           "preparation_addBackendPlayer", **at, player={
                               "id": str(uuid.uuid4()), "isCaptain": p["captain"], "isLibero": p["libero"],
                               "number": p["number"], "person": _signed(person)}))
    return steps + _match_coach(team, draft["coach"], people, at, one_coach)


def _signed(person: dict) -> dict:
    return {k: person.get(k) for k in ("first", "hash", "id", "last", "picture")}


def shown_coach(officials: list[dict]) -> str | None:
    """The coach the page shows. DWF should have one at most; with more, it's the first by id."""
    return min((person_id(o) for o in officials if o["role"] == "COACH" and o.get("isDefault", True)), default=None)


def _match_coach(team: dict, coach: str | None, people: dict, at: dict, one_coach: bool) -> list[dict]:
    officials = team["teamOfficials"]
    if not one_coach and coach == shown_coach(officials):
        return []  # not changed, so a second coach is left alone
    steps = [_step(f"c:{person_id(o)}", f"{first_name(o)} no longer coach", "preparation_removeTeamOfficial",
                   teamOfficialId=o["id"], **at)
             for o in officials if o["role"] == "COACH" and person_id(o) != coach]
    if coach is None or any(o["role"] == "COACH" and person_id(o) == coach for o in officials):
        return steps
    known = next((o for o in officials if person_id(o) == coach
                  and o["person"].get("__typename") != "CustomPerson"), None)
    if known:
        return steps + [_step("coach", f"{first_name(known)} coach", "preparation_modifyBackendTeamOfficial",
                              teamOfficial={"id": known["id"], "role": "COACH"}, **at)]
    person = _need(people, coach)
    return steps + [_step("coach", f"{person.get('first') or person.get('name')} coach",
                          "preparation_addBackendTeamOfficial", **at, teamOfficial={
                              "id": str(uuid.uuid4()), "person": _signed(person), "role": "COACH"})]


def default_steps(team: dict, draft: dict, people: dict, one_coach: bool = False) -> list[dict]:
    """Mutations that make the team defaults equal the draft. Nobody is deleted, only taken off the default list.

    one_coach: see match_steps.
    """
    want = {p["person"]: p for p in draft["players"]}
    have = {person_id(p): p for p in team["players"]}
    changes, steps = [], []
    for pid, p in have.items():
        now = (*_current(p), bool(p.get("isDefault")))
        new = (*_wanted(want[pid]), True) if pid in want else (now[0], False, False, False)
        if now == new or not (now[3] or new[3]):  # leftovers on people who aren't shown are left alone
            continue
        text = (f"{first_name(p)} not playing" if not new[3] else
                f"{first_name(p)} playing" if not now[3] else _describe(first_name(p), now[:3], new[:3]))
        changes.append((new[1], _step(f"p:{pid}", text, "default_team_update_player", teamId=team["id"], personId=pid,
                                      number=new[0], isCaptain=new[1], isLibero=new[2], isDefault=new[3])))
    steps += [s for _, s in sorted(changes, key=lambda c: c[0])]
    for pid, p in want.items():
        if pid not in have:
            person = _need(people, pid)
            steps.append(_step(f"p:{pid}", f"{person.get('first') or person.get('name')} playing",
                               "default_team_add_player", teamId=team["id"], personId=pid, number=p["number"],
                               isCaptain=p["captain"], isLibero=p["libero"], isDefault=True))
    coach = draft["coach"]
    if not one_coach and coach == shown_coach(team["teamOfficials"]):
        return steps
    current = [o for o in team["teamOfficials"] if o["role"] == "COACH" and o.get("isDefault")]
    for o in current:
        if person_id(o) != coach:
            steps.append(_step(f"c:{person_id(o)}", f"{first_name(o)} no longer coach",
                               "default_team_update_team_official", teamId=team["id"], personId=person_id(o),
                               originalRole="COACH", role="COACH", isDefault=False))
    if coach and coach not in {person_id(o) for o in current}:
        mine = [o for o in team["teamOfficials"] if person_id(o) == coach]
        known = next((o for o in mine if o["role"] == "COACH"), mine[0] if mine else None)
        if known:
            steps.append(_step("coach", f"{first_name(known)} coach", "default_team_update_team_official",
                               teamId=team["id"], personId=coach, originalRole=known["role"], role="COACH",
                               isDefault=True))
        else:
            person = _need(people, coach)
            steps.append(_step("coach", f"{person.get('first') or person.get('name')} coach",
                               "default_team_add_team_official", teamId=team["id"], personId=coach, role="COACH",
                               isDefault=True))
    return steps


# ---------- what the browser gets: no photos, signatures or birth dates ----------

def _public(entry: dict) -> dict:
    p = entry["person"]
    return {"person": p["id"], "first": p.get("first") or p.get("name") or "Unknown", "last": p.get("last") or ""}


def public_team(team: dict) -> dict:
    players = [{**_public(p), "number": _number(p.get("number")), "captain": bool(p.get("isCaptain")),
                "libero": bool(p.get("isLibero")), "playing": bool(p.get("isDefault", True))}
               for p in team["players"]]
    officials = [{**_public(o), "role": o["role"], "active": bool(o.get("isDefault", True))}
                 for o in team["teamOfficials"]]
    out = {"players": sorted(players, key=lambda p: p["person"]),
           "officials": sorted(officials, key=lambda o: (o["person"], o["role"]))}
    out["rev"] = hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()[:16]
    return out
