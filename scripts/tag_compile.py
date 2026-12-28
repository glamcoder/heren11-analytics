#!/usr/bin/env python3
"""Compile a private video-tagging log into a candidate recording export.

The local tagger (apps/tagger/tagger_server.py) appends one JSON event per line to
recordings/work/<id>/tagging/tags.jsonl. This module replays that log
(last write wins) and merges it into copies of the *published* match files:

  data/<season>/matches/<id>/{manifest.json,rallies.csv,observations.json,player-actions.json,anchors.json}

The result is written to recordings/work/<id>/tagging/candidate/, which has the
work-directory layout export_helper.py validate/install expect. Scores, rally
rows and serving are never changed: a tag only fills outcome, team actor,
review and timing columns, adds player actions and sets per-set anchors.

A tag the published data already contains (published-tags.json, see "Published
tags" below) is not applied again, so a later correction of the published data
stays until someone tags that rally again.

Usage:
  python3 scripts/tag_compile.py --match-id 2017474 [--season 2026-27]
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from analyze_recordings import EARNED, ERRORS, FIELDS_V11  # noqa: E402
import rally_details  # noqa: E402
import roster as roster_mod  # noqa: E402
import team_sheet  # noqa: E402

SKILLS = ("serve", "reception", "attack", "set", "block", "dig")
REVIEW = ("not_reviewed", "partial", "complete")
LABEL_BY_SETTER_ZONE = {1: "R1", 6: "R2", 5: "R3", 4: "R4", 3: "R5", 2: "R6"}
GRADES = ("positive", "difficult", "error")
# Published phases a tag may keep when it does not set one itself.
_ATTACK_PHASES = ("unknown", "first_attack", "transition")
COMPATIBLE_PHASES = {"kill": _ATTACK_PHASES, "block": _ATTACK_PHASES, "attack_error": _ATTACK_PHASES,
                     **{o: _ATTACK_PHASES + ("reception",) for o in
                        ("ball_handling", "net_fault", "line_fault", "rotation_fault", "other_error")}}
EVENT_TYPES = ("rally", "lineup", "sub", "timeout", "positions", "rotation", "winner", "remove")


class TagError(ValueError):
    pass


def need(ok, msg):
    if not ok:
        raise TagError(msg)


def _shirt(v):
    return type(v) is int and 0 <= v <= 999


def _time(v):
    return type(v) in (int, float) and v >= 0


def _opt(v, check):
    return v is None or check(v)


def validate_event(ev):
    """Shape check for one log event; raises TagError. Returns ev."""
    need(isinstance(ev, dict) and ev.get("type") in EVENT_TYPES, "unknown event type")
    # Who tagged it (initials, private: never copied into the candidate).
    need(ev.get("by") is None or (isinstance(ev["by"], str) and re.fullmatch(r"[\w.-]{1,16}|[^\s@]{1,64}@[\w.-]{1,190}", ev["by"])),
         "by must be 1-16 letters or digits, or an email address")
    t = ev["type"]
    if t == "remove":
        need(isinstance(ev.get("id"), str) and ev["id"], "remove needs id")
        return ev
    if t == "positions":  # who plays where: changes for one set, or (older) one list for the whole match
        need(isinstance(ev.get("positions"), dict), "positions must be an object")
        need(ev.get("set") is None or (type(ev["set"]) is int and 1 <= ev["set"] <= 5), "set must be 1..5")
        return ev
    need(type(ev.get("set")) is int and 1 <= ev["set"] <= 5, "set must be 1..5")
    if t == "rally":
        need(type(ev.get("rally")) is int and ev["rally"] >= 1, "rally must be >= 1")
        need(ev.get("outcome") is None or ev["outcome"] in EARNED | ERRORS, "invalid outcome")
        need(_opt(ev.get("player"), _shirt) and _opt(ev.get("server"), _shirt), "invalid shirt")
        rec = ev.get("reception")
        need(rec is None or (isinstance(rec, dict) and _shirt(rec.get("player"))
                             and rec.get("grade") in GRADES), "invalid reception")
        need(_opt(ev.get("t_serve"), _time) and _opt(ev.get("t_end"), _time), "invalid time")
        need(ev.get("t_serve") is None or ev.get("t_end") is None or ev["t_serve"] <= ev["t_end"],
             "serve after rally end")
        need(type(ev.get("unsure", False)) is bool, "unsure must be bool")
    elif t == "lineup":
        z = ev.get("zones")
        need(isinstance(z, list) and len(z) == 6 and all(_shirt(p) for p in z) and len(set(z)) == 6,
             "lineup needs 6 distinct shirts")
        need(ev.get("setter") in z, "setter must be one of the six")
        need(_opt(ev.get("libero"), _shirt) and (ev.get("libero") is None or ev["libero"] not in z),
             "libero must not be in the six")
        need(ev.get("libero_for") is None or (ev.get("libero") is not None and ev["libero_for"] in z),
             "libero replaces one of the six")
        need(ev.get("first_server") in ("us", "them"), "first_server must be us/them")
        need(isinstance(ev.get("video_id"), str) and _time(ev.get("time")), "lineup needs video time")
    elif t == "sub":
        need(isinstance(ev.get("id"), str) and type(ev.get("before_rally")) is int, "sub needs id/rally")
        need(_shirt(ev.get("out")) and _shirt(ev.get("in")) and ev["out"] != ev["in"], "invalid sub")
    elif t == "winner":  # who really won a rally that the scoreboard gave to the other team; null takes it back
        need(type(ev.get("rally")) is int and ev["rally"] >= 1, "rally must be >= 1")
        need(ev.get("winner") in ("us", "them", None), "winner must be us/them")
    elif t == "rotation":  # one player seen in a zone; null takes it back
        need(type(ev.get("rally")) is int and ev["rally"] >= 1, "rally must be >= 1")
        need((ev.get("zone") is None and ev.get("player") is None) or (
            type(ev.get("zone")) is int and 1 <= ev["zone"] <= 6 and _shirt(ev.get("player"))), "rotation needs a zone and a player")
        need(_opt(ev.get("time"), _time) and _opt(ev.get("video_id"), lambda v: isinstance(v, str)), "invalid time")
    elif t == "timeout":
        need(isinstance(ev.get("id"), str) and type(ev.get("before_rally")) is int, "timeout needs id/rally")
        need(ev.get("team") in ("us", "them"), "timeout team must be us/them")
    return ev


def with_clean_details(ev):
    """A rally tag whose optional details hold valid fields only. Bad details never make a tag invalid."""
    if "details" not in ev:
        return ev
    details, _ = rally_details.clean(ev["details"])
    ev = {k: v for k, v in ev.items() if k != "details"}
    return dict(ev, details=details) if details else ev


# ---------------------------------------------------------------- AI pre-tags
# data/<season>/matches/<id>/ai-tags.jsonl: the video-analysis skill's proposed
# tags, in the same event shape as tags.jsonl plus source/confidence/doubts.
# A human tag always wins. Where there is none, AI rally tags count, "low" ones
# provisionally: they stay marked for verification in the tagger. A "low" line-up
# waits for a human, because a wrong one shifts every rotation of the set. A rally
# the AI leaves out is untagged (needs a human).
AI_CONFIDENCE = ("high", "low")
AI_COUNTS = {"rallies": ("high", "low"), "lineups": ("high",)}
AI_DOUBT_FIELDS = {"rally": ("outcome", "player", "server", "reception", "t_serve", "t_end", "rally", "details"),
                   "lineup": ("zones", "setter", "libero", "libero_for", "first_server", "lineup")}
AI_NOTE_MAX = 300


def validate_ai_event(ev):
    """Shape check for one AI pre-tag; raises TagError. Returns ev."""
    need(isinstance(ev, dict) and ev.get("type") in AI_DOUBT_FIELDS, "AI tags are rally or lineup events")
    need(ev.get("source") == "ai", 'source must be "ai"')
    need("by" not in ev, "AI tags carry no initials (by)")
    need(ev.get("confidence") in AI_CONFIDENCE, "confidence must be high or low")
    need(ev.get("model") is None or (isinstance(ev["model"], str) and 0 < len(ev["model"]) <= 64),
         "model must be a short string")
    doubts = ev.get("doubts", [])
    need(isinstance(doubts, list), "doubts must be a list")
    for d in doubts:
        need(isinstance(d, dict) and d.get("field") in AI_DOUBT_FIELDS[ev["type"]],
             f"doubt field must be one of {', '.join(AI_DOUBT_FIELDS[ev['type']])}")
        need(isinstance(d.get("note"), str) and 0 < len(d["note"].strip()) <= AI_NOTE_MAX,
             f"doubt note must be 1-{AI_NOTE_MAX} characters")
    need(ev["confidence"] == "high" or doubts, "a low-confidence tag must say what is in doubt (doubts)")
    need(ev["confidence"] == "low" or not doubts, "a high-confidence tag has no doubts (use low)")
    if ev["type"] == "rally":
        need(ev.get("outcome") is not None, "an AI rally tag needs an outcome (leave the rally out if unknown)")
        need(not ev.get("unsure"), "use confidence low, not unsure")
    validate_event(ev)
    return ev


def load_ai_state(path, roster=None):
    """AI pre-tags as {"rallies": {"s:r": ev}, "lineups": {"s": ev}}; a later line replaces an earlier one."""
    state = {"rallies": {}, "lineups": {}}
    path = Path(path)
    if not path.is_file():
        return state
    numbers = set(roster["numbers"]) if roster else None
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            ev = validate_ai_event(json.loads(line))
            if numbers is not None:
                shirts = [ev.get("player"), ev.get("server"), (ev.get("reception") or {}).get("player"),
                          *(ev.get("zones") or []), ev.get("libero")]
                bad = sorted({x for x in shirts if x is not None and x not in numbers})
                need(not bad, f"#{', #'.join(map(str, bad))} not on the DWF match roster")
        except (ValueError, TagError) as exc:
            raise TagError(f"{path.name} line {n}: {exc}") from exc
        if ev["type"] == "rally":
            state["rallies"][f"{ev['set']}:{ev['rally']}"] = with_clean_details(ev)
        else:
            state["lineups"][str(ev["set"])] = ev
    return state


def effective_state(human, ai):
    """Human tags, plus the AI tags that count (AI_COUNTS) where no human tag exists.

    A rally a person cleared keeps no AI tag (the person rejected it). An AI's
    optional details are untested: the page shows them, but only a person's save
    publishes them. Returns
    (state, report): report lists the AI tags used, which of them are provisional
    (low confidence), and those still waiting for a human."""
    state = {k: dict(v) for k, v in human.items()}
    report = {"ai_used": [], "ai_provisional": [], "ai_pending": []}
    for kind, prefix in (("rallies", ""), ("lineups", "lineup ")):
        for key, ev in sorted(ai.get(kind, {}).items()):
            if key in human[kind] or (kind == "rallies" and key in human.get("cleared", {})):
                continue
            if kind == "rallies" and human.get("winners", {}).get(key, {}).get("winner"):
                continue  # the AI believed the scoreboard about who won it
            if ev["confidence"] in AI_COUNTS[kind]:
                state[kind][key] = {k: v for k, v in ev.items() if k != "details"}
                report["ai_used"].append(prefix + key)
                if ev["confidence"] == "low":
                    report["ai_provisional"].append(prefix + key)
            else:
                report["ai_pending"].append(prefix + key)
    return state, report


def with_sheet(human, sheet):
    """Human tags plus the team sheet's line-ups and substitutions (team_sheet.tag_events).

    A line-up a person entered in the tagger replaces the sheet's for that set,
    with its substitutions. A substitution a person also entered counts once."""
    state = {k: dict(v) for k, v in human.items()}
    for s, ev in sheet["lineups"].items():
        state["lineups"].setdefault(s, ev)
    entered = {(e["set"], e["out"], e["in"]) for e in human["subs"].values()}
    for i, ev in sheet["subs"].items():
        if str(ev["set"]) not in human["lineups"] and (ev["set"], ev["out"], ev["in"]) not in entered:
            state["subs"][i] = ev
    return state


def without_taken_back(sheet, human, marks):
    """The sheet's events without the sets that came from the tagger and whose line-up a person took back since."""
    back = {s for s in human["unlined"] if s in marks.get("sheets", {})}
    return {"lineups": {s: ev for s, ev in sheet["lineups"].items() if s not in back},
            "subs": {i: ev for i, ev in sheet["subs"].items() if str(ev["set"]) not in back}}


def entered_set(human, set_s, rows, old=None):
    """What people entered about a set as a team-sheet set, or None without a starting six.

    old: the set as the sheet has it. Its camera corner stays, and so do its six and its
    substitutions when people entered only substitutions."""
    lineup = human["lineups"].get(set_s)
    if lineup is None and old is None:
        return None
    before = {int(r["rally"]): [int(r["score_us_before"]), int(r["score_them_before"])]
              for r in rows if str(r["set"]) == set_s}
    mine = sorted((x for x in human["subs"].values() if str(x["set"]) == set_s),
                  key=lambda x: (x["before_rally"], _when(x.get("at")) or _NO_TIME))
    # No score when the rally is not in the log: the time of the substitution is then unknown.
    subs = [{"out": x["out"], "in": x["in"], "at_score": before.get(x["before_rally"])} for x in mine]
    if lineup is None:
        known = {(x["out"], x["in"]) for x in old["substitutions"]}
        subs = old["substitutions"] + [x for x in subs if (x["out"], x["in"]) not in known]
        subs.sort(key=lambda x: sum(x["at_score"]) if x["at_score"] else float("inf"))
        return dict(old, substitutions=subs)
    zones, libero = list(lineup["zones"]), lineup.get("libero")
    named = lineup.get("libero_for")
    # The libero plays for the player named and the one opposite (tagger.js: coveredByLibero).
    at = zones.index(named) if named is not None else (zones.index(lineup["setter"]) + 2) % 6
    return {"zones": zones, "setter": lineup["setter"], "libero": libero,
            "libero_for": [] if libero is None else [zones[at], zones[(at + 3) % 6]],
            "first_server": lineup["first_server"], "camera_corner": (old or {}).get("camera_corner"),
            "substitutions": subs}


def merge_sheet(text, human, rows, manifest, roster=None, marks=None, sent=None):
    """The team sheet with what people entered in the tagger: (text or None, marks per set, skipped).

    text: the published sheet. marks: per set, what it already includes; a later correction of the
    file stays until somebody changes that set in the tagger again. sent: what the open pull request
    holds (carry_over). A set that does not fit is left out and reported; it never blocks the tags."""
    marks, sent, skipped = dict((marks or {}).get("sheets", {})), sent or {}, []
    season, match_id = manifest["season"], str(manifest["nevobo_match_id"])
    try:
        doc = team_sheet.validate(json.loads(text), match_id, roster) if text else {
            "schema_version": team_sheet.VERSION, "season": season, "match_id": match_id, "source": "team",
            "confirmed_on": None, "kit": {"us": None, "libero": None, "them": None}, "sets": {}}
    except (ValueError, TypeError, KeyError) as exc:
        return text, marks, [f"the stored team sheet is not valid, so line-ups and substitutions were not added: {exc}"]
    sets, kit = dict(doc["sets"]), sent.get("kit", doc["kit"])

    def fits(s, entry):
        trial = dict(doc, confirmed_on=dt.date.today().isoformat(), kit=kit, sets={s: entry})
        team_sheet.validate(trial, match_id, roster)
        team_sheet.all_states(trial, rows)

    for s, held in sorted(sent.get("sheets", {}).items()):
        if held["id"]:
            marks[s] = held["id"]
        if held.get("entry"):
            sets[s] = held["entry"]
        elif "entry" in held:
            sets.pop(s, None)
    for s, at in sorted(human["sheet_at"].items()):
        mine = human["lineups"].get(s) or any(str(x["set"]) == s for x in human["subs"].values())
        entry = entered_set(human, s, rows, sets.get(s)) if mine else None
        new = {"at": at, "entry": entry}
        if is_published(new, marks.get(s)):
            continue
        if s in human["unlined"] and s in marks:
            sets.pop(s, None)
            marks[s] = tag_id(new)
        elif entry is not None:
            try:
                need(int(s) <= len(manifest["official_set_scores"]), "this match has fewer sets")
                fits(s, entry)
            except (team_sheet.SheetError, TagError) as exc:
                skipped.append(f"set {s}: {exc}")
                continue
            sets[s] = entry
            marks[s] = tag_id(new)
        elif mine:
            skipped.append(f"set {s}: substitutions need a starting six")
    if sets == doc["sets"] and kit == doc["kit"]:
        return text, marks, skipped
    if not sets:
        return None, marks, skipped
    doc = dict(doc, confirmed_on=dt.date.today().isoformat(), kit=kit, sets=dict(sorted(sets.items())))
    return json.dumps(doc, indent=2) + "\n", marks, skipped


_NO_TIME = dt.datetime.min.replace(tzinfo=dt.timezone.utc)


def _when(at):
    if not isinstance(at, str):
        return None
    try:
        when = dt.datetime.fromisoformat(at)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)


def _replay_key(item):
    n, ev = item
    when = _when(ev.get("at"))
    if when is None:
        return (_NO_TIME, 0, n)
    return (when, 1, json.dumps(ev, sort_keys=True, ensure_ascii=False))


def replay(lines):
    """Replay log lines into the current tag state (last write wins).

    Events apply in order of their server timestamp `at`. Ties (old logs
    have one-second stamps) break on the event's canonical JSON, never on
    file order, so two machines holding the same events in different orders
    after a sync replay to the same state. Events without `at` come first,
    in file order.
    """
    # cleared: rallies a person cleared. A clear also rejects any AI pre-tag for the
    # rally, so it stays untagged until someone tags it again, or takes the clear back
    # (a "remove" of "clear:<set>:<rally>").
    # sheet_at: per set, the last event that changed its line-up, substitutions or scores.
    # unlined: sets whose line-up a person took back.
    state = {"rallies": {}, "lineups": {}, "subs": {}, "timeouts": {}, "cleared": {},
             "positions": {}, "set_positions": {}, "rotations": {}, "winners": {}, "sheet_at": {}, "unlined": {}}
    events = []
    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        try:
            events.append((n, validate_event(json.loads(line))))
        except (ValueError, TagError) as exc:
            raise TagError(f"tags.jsonl line {n}: {exc}") from exc
    for _, ev in sorted(events, key=_replay_key):
        t = ev["type"]
        if t in ("lineup", "sub", "winner"):
            state["sheet_at"][str(ev["set"])] = ev.get("at")
        if t == "sub" and ev["id"] in state["subs"]:  # moved from another set
            state["sheet_at"][str(state["subs"][ev["id"]]["set"])] = ev.get("at")
        if t == "rally":
            key = f"{ev['set']}:{ev['rally']}"
            if ev.get("outcome") is None:
                state["rallies"].pop(key, None)
                state["cleared"][key] = ev
            else:
                state["rallies"][key] = with_clean_details(ev)
                state["cleared"].pop(key, None)
        elif t == "lineup":
            state["lineups"][str(ev["set"])] = ev
            state["unlined"].pop(str(ev["set"]), None)
        elif t in ("sub", "timeout"):
            state[t + "s"][ev["id"]] = ev
        elif t == "winner":
            key = f"{ev['set']}:{ev['rally']}"
            state["winners"][key] = ev
            state["rallies"].pop(key, None)  # how it ended was said about a point for the other team
        elif t == "rotation":
            state["rotations"][f"{ev['set']}:{ev['rally']}"] = ev
        elif t == "positions":
            cleaned = rally_details.clean_positions(ev["positions"])
            if ev.get("set") is None:
                state["positions"] = cleaned
            else:
                state["set_positions"].setdefault(str(ev["set"]), {}).update(cleaned)
        else:
            gone = state["subs"].pop(ev["id"], None)
            if gone:
                state["sheet_at"][str(gone["set"])] = ev.get("at")
            state["timeouts"].pop(ev["id"], None)
            state["cleared"].pop(ev["id"].removeprefix("clear:"), None)
            if ev["id"].startswith("lineup:"):
                s = ev["id"].removeprefix("lineup:")
                if state["lineups"].pop(s, None):
                    state["unlined"][s], state["sheet_at"][s] = ev, ev.get("at")
    return state


def load_state(path):
    path = Path(path)
    if not path.is_file():
        return replay([])
    return replay(path.read_text(encoding="utf-8").splitlines())


def our_actor(outcome, winner):
    """Team responsible for a rally outcome (analyze_recordings rule)."""
    if outcome in EARNED:
        return winner
    return "them" if winner == "us" else "us"


def needs_player(outcome, actor):
    """Which HS11 player, if any, a tag's `player` field names."""
    if actor == "us":
        return {"ace": "serve", "serve_error": "serve", "kill": "attack", "block": "block",
                "attack_error": "attack", "reception_error": "reception"}.get(outcome)
    return {"ace": "reception", "block": "attack"}.get(outcome)


def rally_parts(row, tag):
    """One rally's contacts as far as its tag knows them, in three parts:
    the serve and first reception, the earlier attacks, and the ending."""
    winner, serving = row["winner"], row["serving"]
    outcome = tag["outcome"]
    actor = our_actor(outcome, winner)
    ts, te = tag.get("t_serve"), tag.get("t_end")
    details = rally_details.measured(tag.get("details") or {}, ts, te)
    where = f"set {row['set']} rally {row['rally']}"
    serve_terminal = outcome in ("ace", "serve_error")
    need(not serve_terminal or serving in (actor, "unknown"), f"{where}: {outcome} by {actor} but {serving} served")
    if serve_terminal:
        serving = actor  # the serve that ended the rally shows who served
    rec = tag.get("reception")
    if serving == "unknown":  # the log does not say, but the person who tagged it did
        serving = (details.get("serve") or {}).get("side") or (
            "us" if tag.get("server") is not None or details.get("received") else "them" if rec else "unknown")
    need(not (rec and rec["grade"] == "error" and serving == "them")
         or (outcome == "reception_error" and actor == "us") or (outcome == "ace" and actor == "them"),
         f"{where}: reception graded as error but the point ended with {actor}'s {outcome}")
    player, server = tag.get("player"), tag.get("server")
    if serve_terminal and actor == "us" and player is not None:
        server = player
    # The receiver of a reception that ended the point (their ace, our reception
    # error) may be entered as the player or as the graded receiver: use either,
    # but never two different shirts.
    terminal_rec = (outcome == "ace" and actor == "them") or (outcome == "reception_error" and actor == "us")
    receiver = None
    if terminal_rec:
        rec_player = rec.get("player") if rec else None
        need(player is None or rec_player is None or player == rec_player,
             f"{where}: receiver #{player} and graded receiver #{rec_player} differ")
        receiver = player if player is not None else rec_player
    contact = rally_details.contact

    # 1. Serve: ours when the server is named, with or without a serve mark (unless the
    #    serve ended the rally); theirs only when it ended the rally. Either way
    #    when its type or zone was recorded.
    serve = details.get("serve") or {}
    extra = {"serve_type": serve.get("type"), "target_zone": serve.get("zone") if outcome != "serve_error" else None,
             "miss": serve.get("miss") if outcome == "serve_error" else None}
    if serve_terminal:
        head = [contact(serving, "serve", server if serving == "us" else None,
                        "ace" if outcome == "ace" else "error", ts if ts is not None else te, **extra)]
        if terminal_rec and receiver is not None:
            head.append(contact("us", "reception", receiver, "error", te))
        return head, [], []
    head = []
    known = any(v is not None for v in extra.values())
    if serving == "us" and (known or server is not None):
        head.append(contact("us", "serve", server, "in_play", ts, **extra))
    elif serving == "them" and known:
        head.append(contact("them", "serve", None, "in_play", ts, **extra))

    # 2. The first reception: ours when graded, theirs when somebody noted how it went.
    if serving == "them" and rec and not (outcome == "reception_error" and actor == "us"):
        head.append(contact("us", "reception", rec["player"], rec["grade"],
                            min(ts + 1.0, te) if ts is not None and te is not None else None))
    received = details.get("received")
    if serving == "us" and received and not (outcome == "reception_error" and actor == "them"):
        head.append(contact("them", "reception", None, "difficult" if received == "overpass" else received,
                            min(ts + 1.0, te) if ts is not None and te is not None else None,
                            overpass=True if received == "overpass" else None))
        back = details.get("received_dig")
        if received == "overpass" and back is not None:
            head.append(contact("us", "dig", back.get("player"), back.get("grade")))

    # 3. Attacks before the last one.
    middle = rally_details.earlier_contacts(details, serving)

    # 4. The action that ended the rally.
    who = player if actor == "us" else None
    end, tail = details.get("end") or {}, []
    side = {"block": "them" if actor == "us" else "us"}.get(outcome, actor)  # who attacked
    attack = lambda name: rally_details.attack_contacts(  # noqa: E731
        side, player if side == "us" else None, name, end, te, rally_details.end_phase(details, side, serving))
    if outcome == "kill":
        tail = attack("kill")
    elif outcome == "block":
        if end or details.get("all_attacks") or actor == "them" and player is not None:
            tail = attack("blocked_terminal")
        tail.append(contact(actor, "block", who, "point", te))
    elif outcome == "attack_error":
        tail = attack("error")
    elif outcome == "reception_error":
        tail = [contact(actor, "reception", receiver if actor == "us" else who, "error", te)]
    return head, middle, tail


def rally_actions(row, tag, recorded=()):
    """Player actions for one tagged rally, in contact order.

    recorded: the contacts the rally already has. A tag completes and corrects them
    (rally_details.merge), so a detailed video analysis is never lost to a short tag."""
    head, middle, tail = rally_parts(row, tag)
    te = tag.get("t_end")
    if te is None and not recorded:
        return []
    details = tag.get("details") or {}
    acts = rally_details.merge(list(recorded), head, middle, tail, tag["outcome"] in ("ace", "serve_error"),
                               bool(details.get("attacks") or details.get("all_attacks")))
    if acts and all("confidence" in c and "tagged" not in c for c in acts):  # all recorded before, none touched
        acts[0] = dict(acts[0], tagged="filled")  # says that this record holds more than its tag (recorded_contacts)
    lo, hi = tag.get("t_serve"), te
    if row.get("timing_confidence") in ("high", "medium"):  # the validators hold actions to this window
        lo = max([float(row["t_serve"] or 0)] + ([lo] if lo is not None else []))
        hi = min(([float(row["t_end"])] if row["t_end"] else []) + ([hi] if hi is not None else []), default=None)
    return rally_details.finish(acts, row["video_id"], "low" if tag.get("unsure") else "medium", lo, hi)


# What a tag wrote before contacts said so themselves (`tagged`): up to three plain contacts.
_PLAIN = set("contact side skill actor outcome video_id time visibility observation confidence".split())


def recorded_contacts(record, tagged_before):
    """The contacts of a published record that a new tag must keep."""
    acts = (record or {}).get("actions") or []
    if tagged_before and len(acts) <= 3 and all(
            set(a) == _PLAIN and a["visibility"] == "partial" and a["confidence"] in ("medium", "low") for a in acts):
        return []  # all from the rally's earlier tag, which this one replaces
    return acts


# Tags saved before this day may have been published by a tagger that dropped a named server without a serve mark.
SERVERS_WITHOUT_MARK = "2027-01-01T00:00:00+00:00"


def serve_missing(tag, row, record):
    """An older tag names our server, and the rally was published without the serve for want of a serve mark.

    A serve that is missing for another reason was taken out by hand, and stays out."""
    saved = _when(tag.get("at"))
    return (row["serving"] == "us" and tag.get("server") is not None and tag.get("t_serve") is None
            and tag.get("outcome") not in ("ace", "serve_error")
            and row["outcome"] in (EARNED | ERRORS) - {"ace", "serve_error"}  # not withdrawn or corrected to one of these
            and not (tag.get("details") or {}).get("serve")
            and saved is not None and saved < _when(SERVERS_WITHOUT_MARK)
            and not any(a["skill"] in ("serve", "reception") and a["side"] == "us"
                        for a in (record or {}).get("actions") or []))


def add_serve(record, row, tag):
    """The published rally with our serve added in front; every other contact stays as it is. None: no time is known."""
    acts = (record or {}).get("actions") or []
    if not acts:  # a fault that nobody's contact ended: until now it had no record at all
        serve = [a for a in rally_actions(row, dict(tag, details=None)) if a["skill"] == "serve"]
        if not serve:
            return None
        return {"set": tag["set"], "rally": tag["rally"], "on_court": None, **(record or {}),
                "review": max((record or {}).get("review", "partial"), "partial", key=REVIEW.index), "coverage": coverage_for(serve, row["serving"], None, record), "actions": serve}
    if not recorded_contacts(record, True):
        acts = [dict(a, tagged="new") for a in acts]  # all from this tag; the next one still replaces them
    acts = rally_details.finish([rally_details.contact("us", "serve", tag["server"], "in_play"), *acts], row["video_id"],
                                "low" if tag.get("unsure") else "medium", acts[0]["time"], acts[-1]["time"])
    return dict(record, actions=acts, coverage=dict(record["coverage"], serve="complete"))


def coverage_for(acts, serving, details=None, old=None):
    """Which skills of a rally are recorded.

    old: the record the rally had. A skill stays complete only while every contact it
    had is still there: a list that replaced them, or an earlier tag's own contacts,
    prove nothing about what this tag saw."""
    details = details or {}
    cov = {s: "not_reviewed" for s in SKILLS}
    for a in acts:
        cov[a["skill"]] = "partial"
    if any(a["skill"] == "serve" for a in acts):
        cov["serve"] = "complete"
    if serving != "us" and any(a["skill"] == "reception" and a["side"] == "us" for a in acts):
        cov["reception"] = "complete"
    if details.get("all_attacks"):
        cov["attack"] = "complete"
    was = (old or {}).get("coverage") or {}
    had = Counter((a["skill"], a["side"]) for a in (old or {}).get("actions") or [])
    kept = Counter((a["skill"], a["side"]) for a in acts if a.get("tagged") != "new")
    lost = {skill for (skill, side), n in had.items() if kept[skill, side] < n}
    if details.get("attacks"):
        lost.add("attack")  # a list counts as complete only when it says so
    for s, v in was.items():
        cov[s] = max(cov[s], min(v, "partial", key=REVIEW.index) if s in lost else v, key=REVIEW.index)
    return cov


def apply_row(row, tag, duration):
    """Return an updated copy of a rallies.csv row for a tag."""
    outcome = tag["outcome"]
    actor = our_actor(outcome, row["winner"])
    new = dict(row)
    new["outcome"] = outcome
    new["actor"] = actor
    new["outcome_confidence"] = "low" if tag.get("unsure") else "medium"
    new["review_status"] = "reviewed"
    if new["visibility"] == "score_only":
        new["visibility"] = "partial"
    phase = {"ace": "serve", "serve_error": "serve", "reception_error": "reception"}.get(outcome)
    if phase:
        new["phase"], new["phase_confidence"] = phase, new["outcome_confidence"]
    elif ((row["outcome"] not in ("unknown", outcome))
          or row["phase"] not in COMPATIBLE_PHASES.get(outcome, ("unknown",))):
        # A phase recorded for a different ending no longer describes this rally.
        new["phase"], new["phase_confidence"] = "unknown", "unknown"
    ts, te = tag.get("t_serve"), tag.get("t_end")
    if ts is not None and te is not None and te <= duration:
        new["t_serve"], new["t_end"] = f"{ts:.2f}", f"{te:.2f}"
        new["timing_confidence"] = "medium"
    return new


# Columns a reviewed score/chronology decision depends on; tags never change them.
SCORE_FIELDS = ("set", "rally", "video_id", "score_us_before", "score_them_before", "score_us_after",
                "score_them_after", "serving", "serving_source", "winner", "score_confidence", "t_score_change")


def turn_serve(record, side):
    """The record of a rally that `side` served after all: the same serve by the other team, and no reception of their own."""
    acts = []
    for a in record["actions"]:
        if a["skill"] == "serve" and a["side"] != side:
            a = dict(a, side=side, actor=None, outcome=None if a["outcome"] in ("ace", "error") else a["outcome"])
        elif a["skill"] == "reception" and a["side"] == side:
            continue
        acts.append(dict(a, contact=len(acts) + 1))
    return dict(record, actions=acts)


UNKNOWN_ENDING = {"outcome": "unknown", "actor": "unknown", "outcome_confidence": "unknown", "phase": "unknown", "phase_confidence": "unknown"}
LAST_CONTACTS = {"kill", "error", "ace", "point", "blocked_terminal"}


def forget_ending(key, by_key, records):
    """The published ending of a rally that cannot be right any more: to tag again."""
    by_key[key] = dict(by_key[key], **UNKNOWN_ENDING)
    if key in records:
        left = [a for a in records[key]["actions"] if a["outcome"] not in LAST_CONTACTS]
        records[key] = dict(records[key], actions=[dict(a, contact=i) for i, a in enumerate(left, 1)])


def served_by(key, side, source, by_key, records):
    """Rally key was served by side after all. The other team's ace or serve error, or this team's reception error, did not happen then."""
    row = by_key[key] = dict(by_key[key], serving=side, serving_source=source)
    if row["outcome"] in ("ace", "serve_error") and row["actor"] != side or row["outcome"] == "reception_error" and row["actor"] == side:
        forget_ending(key, by_key, records)
    if key in records:
        records[key] = turn_serve(records[key], side)


def correct_winners(winners, by_key, records):
    """Who really won the rallies that the scoreboard gave to the other team, as people entered it.

    The scores after such a rally, and who served the next one, are worked out again. The number of rallies stays, and
    the last logged score of the set must come out as the scoreboard has it: an operator's mistake is always put right
    later, so a set with only half of it corrected is refused. The ending of a corrected rally is unknown until somebody
    tags it again. Changes by_key and records; returns {(set, rally): the old winner}."""
    told = {_key_order(k): ev["winner"] for k, ev in winners.items() if ev["winner"]}
    out = {}
    for s in sorted({s for s, _ in told}):
        keys, off, before, impossible = sorted(k for k in by_key if k[0] == s), 0, None, None
        for key in keys:
            row = by_key[key]
            new, won = dict(row), told.get(key, row["winner"])
            score = [int(row["score_us_before"]) + off, int(row["score_them_before"]) - off]
            new.update(score_us_before=str(score[0]), score_them_before=str(score[1]), winner=won)
            off += (won == "us") - (row["winner"] == "us")
            score[won == "them"] += 1
            new.update(score_us_after=str(score[0]), score_them_after=str(score[1]))
            if min(score) < 0 or (key != keys[-1] and max(score) >= (15 if s == 5 else 25) and abs(score[0] - score[1]) >= 2):
                impossible = impossible or f"rally {key[1]} would end at {score[0]}-{score[1]}, and the set goes on"
            by_key[key] = new
            if won != row["winner"]:
                out[key] = row["winner"]
                new["score_confidence"] = "medium"
                forget_ending(key, by_key, records)
            if before in out and before[1] == key[1] - 1 and row["serving"] != by_key[before]["winner"]:
                served_by(key, by_key[before]["winner"], "inferred", by_key, records)
            before = key
        need(off == 0, f"set {s}: with the corrected winners we end {abs(off)} point{'s' if abs(off) > 1 else ''} too "
                       f"{'high' if off > 0 else 'low'}. Correct the winner of another rally in this set, or take one correction back")
        need(impossible is None, f"set {s}: with the corrected winners, {impossible}. Check which rallies were wrong")
    return out


def correct_first_serves(lineups, marks, by_key, records):
    """Who served first, as a person entered it with the starting six, corrects rally 1 in the log.

    Only for line-ups that are not published yet (marks), and never from an AI or the team sheet.
    Changes by_key and records; returns {(set, 1): what the log said} for the rallies it corrected."""
    out = {}
    for set_s, lineup in lineups.items():
        key, side = (int(set_s), 1), lineup["first_server"]
        row = by_key.get(key)
        if row is None or lineup.get("source") or row["serving"] == side or is_published(lineup, marks.get(set_s)):
            continue
        out[key] = row["serving"]
        served_by(key, side, "observed", by_key, records)
    return out


def rebind_decisions(manifest, published_csv, old_rows, new_rows, new_text, served=(), rescored=()):
    """Re-point reviewed decisions bound to the published rally log at the tagged log.

    Decisions (observed_chronology, reconciliation_decisions) are bound to the
    exact rallies.csv bytes. Tags only fill classification columns, so a
    decision that was current for the published log stays valid once the
    score-bearing columns are proven unchanged. served: the rallies whose server a
    person corrected (correct_first_serves); the score of those stays the same too. rescored: the sets where a
    person corrected who won a rally; correct_winners proved their final score unchanged.
    """
    old_hash = hashlib.sha256(published_csv.read_bytes()).hexdigest()
    new_hash = hashlib.sha256(new_text.encode("utf-8")).hexdigest()
    bound = [d for d in [manifest.get("observed_chronology"), *(manifest.get("reconciliation_decisions") or [])]
             if isinstance(d, dict) and d.get("rallies_sha256") == old_hash]
    if not bound:
        return
    score = lambda r: {k: r[k] for k in SCORE_FIELDS
                       if not (k.startswith("serving") and (int(r["set"]), int(r["rally"])) in served)}
    kept = lambda rows: [score(r) for r in rows if int(r["set"]) not in rescored]
    need(kept(old_rows) == kept(new_rows),
         "score-bearing rally columns changed; reviewed decisions cannot be rebound")
    for d in bound:
        d["rallies_sha256"] = new_hash


def recount_review_notes(manifest, rows):
    """Keep the manifest's review counters equal to the merged rows (analyze_recordings checks them)."""
    notes = manifest.get("review_notes")
    if not isinstance(notes, dict):
        return
    reviewed = sum(r["review_status"] == "reviewed" for r in rows)
    classified = sum(r["review_status"] == "reviewed" and r["outcome"] != "unknown" for r in rows)
    counts = {"reviewed_rallies": reviewed, "not_reviewed": sum(r["review_status"] == "not_reviewed" for r in rows),
              "reviewed_classified": classified, "reviewed_unclassified": reviewed - classified}
    for k, v in counts.items():
        if k in notes:
            notes[k] = v


def row_time(row):
    """A moment of this rally in its video, or None."""
    return next((float(row[k]) for k in ("t_serve", "t_score_change", "t_end") if row[k]), None)


def anchor_for(lineup, rows_in_set):
    """The set's start from its line-up, or None when the log or the video does not have the first rally."""
    first = rows_in_set.get(1)
    if first is None:
        return None
    time = lineup["time"] if lineup["video_id"] == first["video_id"] else row_time(first)  # entered later in the set
    if time is None:
        return None
    server = first["serving"] if first["serving"] in ("us", "them") else lineup["first_server"]
    need(server == lineup["first_server"],
         f"set {lineup['set']}: lineup says {lineup['first_server']} served first, log says {server}")
    label = LABEL_BY_SETTER_ZONE[lineup["zones"].index(lineup["setter"]) + 1]
    ev = {"video_id": first["video_id"], "time": round(float(time), 2), "confidence": "medium"}
    if lineup.get("source") == "sheet":  # told by the team, not seen in the video
        told = {"source": "derived", "evidence": dict(ev, basis="verified_lineup")}
        return {"first_server": {"team": server, **told}, "start_rotation": {"label": label, **told}}
    return {
        "first_server": {"team": server, "source": "observed", "evidence": dict(ev, basis="visible_first_serve")},
        "start_rotation": {"label": label, "source": "observed", "evidence": dict(ev, basis="visible_formation")},
    }


def with_rotations(state):
    """The line-ups with what was noted about the rotation later in the set, as one tag: a new note is a new line-up tag."""
    out = dict(state["lineups"])
    for ev in state.get("rotations", {}).values():
        s = str(ev["set"])
        if s not in out:
            continue
        out[s] = dict(out[s], rotations={**out[s].get("rotations", {}), str(ev["rally"]): [ev.get("zone"), ev.get("player"), ev.get("video_id"), ev.get("time")]})
        saved, noted = _when(out[s].get("at")), _when(ev.get("at"))
        if saved and noted and noted > saved:
            out[s]["at"] = ev["at"]
    return out


def add_checkpoints(anchors_doc, set_s, lineup, subs, csv_text):
    """Publish the rotations noted during a set as checkpoints of its anchor. Returns what was left out, and why.

    One that contradicts the starting six and the score would make the whole set's rotations unknown: left out."""
    import rotation_pilot
    rallies = rotation_pilot.read_rallies(csv_text.encode("utf-8"))
    rows = rallies[int(set_s)]
    entry, left_out = anchors_doc["sets"][set_s], []

    def conflicts(checkpoints):
        doc = {"schema_version": rotation_pilot.SCHEMA_VERSION, "match_id": anchors_doc["match_id"], "source_sha256": {},
               "sets": {set_s: dict(entry, checkpoints=checkpoints)}}
        return len(rotation_pilot.derive_set(rows, rotation_pilot.load_anchors(doc, rallies)[int(set_s)])["conflicts"])

    by_rally = {r["rally"]: r for r in rows}
    times = {int(r["rally"]): r for r in csv.DictReader(io.StringIO(csv_text)) if r["set"] == set_s}
    for rally, (zone, player, video_id, time) in sorted(lineup["rotations"].items(), key=lambda x: int(x[0])):
        n, where = int(rally), f"set {set_s} rally {rally}"
        kept = [c for c in entry["checkpoints"] if c["rally"] != n]
        if player is None:  # taken back
            entry["checkpoints"] = kept
            continue
        places = list(lineup["zones"])
        for x in sorted((x for x in subs.values() if x["set"] == int(set_s) and x["before_rally"] <= n), key=lambda x: x["before_rally"]):
            places = [x["in"] if p == x["out"] else p for p in places]
        if n not in by_rally or player not in places:
            left_out.append(f"{where}: " + ("not in published rally log" if n not in by_rally else f"#{player} is not one of the six"))
            continue
        row = by_rally[n]
        if time is None or video_id != row["video_id"]:
            time = row_time(times[n])
        if time is None:
            left_out.append(f"{where}: no video time")
            continue
        turned = places.index(player) - (zone - 1)
        checkpoint = {"rally": n, "label": LABEL_BY_SETTER_ZONE[(lineup["zones"].index(lineup["setter"]) - turned) % 6 + 1],
                      "source": "observed", "evidence": {"video_id": row["video_id"], "time": round(float(time), 2),
                                                         "basis": "visible_formation", "confidence": "medium"}}
        if row["csv_serving"] in ("us", "them"):
            checkpoint["serving"] = row["csv_serving"]
        new = sorted(kept + [checkpoint], key=lambda c: c["rally"])
        if conflicts(new) > conflicts(kept):
            left_out.append(f"{where}: does not follow from the starting six and the score")
        else:
            entry["checkpoints"] = new
    return left_out


def on_court_for(lineup, row, tag, acts):
    """Observed six at the first serve of a set, or None when not provable."""
    ts = tag.get("t_serve") if tag else None
    if ts is None or row["rally"] != "1" or lineup["video_id"] != row["video_id"] or lineup["time"] > ts or lineup.get("source") == "sheet":
        return None
    six = [lineup["libero"] if p == lineup.get("libero_for") else p for p in lineup["zones"]]
    if any(a["side"] == "us" and a["actor"] is not None and a["actor"] not in six for a in acts):
        return None
    return {"players": six, "video_id": row["video_id"], "time": round(float(lineup["time"]), 2),
            "observation": "observed", "confidence": "medium"}


NEAR = 2.0  # seconds


def keep_in_order(records, rows, tagged):
    """Hold the contacts of tagged rallies between those of the rallies around them.

    Contacts kept from a video analysis and times marked in the tagger can differ by a
    few seconds, for example when YouTube is not aligned exactly. A rally without a tag
    moves by NEAR seconds at most: a larger conflict is a wrong time mark, and the
    validators report it."""
    keys = [k for k in sorted(records) if records[k]["actions"]]
    last = {}
    for i, key in enumerate(keys):
        acts, row = records[key]["actions"], rows[key]
        video = row["video_id"]
        lo, hi, before = 0.0, float("inf"), last.get(video, 0.0)
        if row["timing_confidence"] in ("high", "medium"):
            lo, hi = float(row["t_serve"] or 0), float(row["t_end"] or "inf")
        if key in tagged:
            after = next((k for k in keys[i + 1:] if k not in tagged and rows[k]["video_id"] == video), None)
            if after:
                hi = max(min(hi, records[after]["actions"][0]["time"]), lo, before)
            lo = max(lo, before)
        elif acts[0]["time"] < before <= acts[0]["time"] + NEAR:
            lo = max(lo, before)
        else:
            last[video] = acts[-1]["time"]
            continue
        moved = [dict(a, time=min(max(a["time"], lo), hi)) for a in acts]
        if moved != acts:
            records[key] = dict(records[key], actions=moved)
        last[video] = moved[-1]["time"]


def drop_impossible_line_ups(records, rows):
    """Remove an observed six that the tags around it have made impossible.

    It must be read before the rally's serve and after the previous rally, and hold
    everyone of ours who touches the ball (player_analytics checks the same)."""
    ends = {}
    sure = lambda a: a["observation"] == "observed" and a["confidence"] in ("high", "medium")
    for key in sorted(records):
        record, row = records[key], rows[key]
        timed = row["timing_confidence"] in ("high", "medium")
        acts, on, video = record["actions"], record["on_court"], row["video_id"]
        if on:
            serve = float(row["t_serve"]) if timed and row["t_serve"] else min(
                (a["time"] for a in acts if a["skill"] == "serve" and sure(a)), default=None)
            ours = {a.get(k) for a in acts if a["side"] == "us" for k in ("actor", "set_destination")} - {None}
            if serve is None or not ends.get(video, 0) <= on["time"] <= serve or not ours <= set(on["players"]):
                record = records[key] = dict(record, on_court=None)
        if timed and row["t_end"]:
            ends[video] = float(row["t_end"])
        else:
            ends[video] = next((a["time"] for a in reversed(acts) if sure(a)), ends.get(video, 0))
        if not acts and not record["on_court"]:
            del records[key]


# ---------------------------------------------------------------- published tags
# data/<season>/matches/<id>/published-tags.json: which tag each published rally
# and line-up came from. It travels with the data, so whatever copy of the data
# holds it also holds those tags, however its pull request was merged.
MARKS = "published-tags.json"


def tag_id(ev):
    """What identifies a tag publicly: the time it was saved, or a digest of its
    content when it has none (AI pre-tags, the team sheet). Never who made it."""
    if _when(ev.get("at")):
        return ev["at"]
    body = {k: v for k, v in ev.items() if k not in ("by", "at")}
    return "sha256:" + hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def load_marks(path):
    path = Path(path)
    if not path.is_file():
        return {"rallies": {}, "lineups": {}}
    return parse_marks(path.read_text(encoding="utf-8"))


def parse_marks(text):
    try:
        doc = json.loads(text)
        marks = {kind: dict(doc[kind]) for kind in ("rallies", "lineups")}
        marks.update({"sheets": dict(doc["sheets"])} if doc.get("sheets") else {})  # empty is the same as none
    except (ValueError, KeyError, TypeError) as exc:
        raise TagError(f"{MARKS} is not valid: {exc}") from exc
    need(all(isinstance(v, str) for kind in marks.values() for v in kind.values()), f"{MARKS} is not valid")
    return marks


def is_published(ev, mark):
    """Whether the published rally or line-up marked `mark` already includes tag ev.

    A tag saved later than the mark is new. A changed AI tag or team sheet is new
    too, but never replaces what a person tagged (a mark that is a time)."""
    if mark is None:
        return False
    if tag_id(ev) == mark:
        return True
    marked, saved = _when(mark), _when(ev.get("at"))
    return marked is not None and (saved is None or saved <= marked)


def rally_facts(row, record):
    """What a rally's published row and player record say, in the tagger's terms."""
    acts = (record or {}).get("actions") or []
    ours = lambda skill, *out: next((a["actor"] for a in acts if a["side"] == "us" and a["skill"] == skill
                                     and (not out or a["outcome"] in out)), None)
    outcome, actor = row["outcome"], row["actor"]
    rec = next((a for a in acts if a["side"] == "us" and a["skill"] == "reception" and a["actor"] is not None), None)
    if actor == "us":
        player = {"ace": ours("serve", "ace"), "serve_error": ours("serve", "error"), "kill": ours("attack", "kill"),
                  "block": ours("block", "point"), "attack_error": ours("attack", "error"),
                  "reception_error": ours("reception", "error")}.get(outcome)
    else:
        player = {"ace": ours("reception", "error"), "block": ours("attack", "blocked_terminal")}.get(outcome)
    return {"ending": (actor, outcome), "player": player, "server": ours("serve"),
            "receiver": rec["actor"] if rec else None, "grade": rec["outcome"] if rec else None}


def tag_facts(row, tag, duration):
    """The same facts for what a tag would publish."""
    new = apply_row(row, tag, duration)
    return rally_facts(new, {"actions": rally_actions(new, tag)})


def published_details(row, record):
    """The optional details that a published rally holds."""
    return rally_details.read_back((record or {}).get("actions") or [],
                                   row["outcome"] in ("kill", "attack_error", "block"))


def show_corrections(state, marks, rows, records, durations):
    """Tag state for the page: a rally corrected in the published data after its tag
    was published shows the published values, marked "corrected"."""
    state = dict(state, rallies=dict(state["rallies"]))
    by_key = {f"{r['set']}:{r['rally']}": r for r in rows}
    for key, ev in list(state["rallies"].items()):
        row, record = by_key.get(key), records.get(key)
        if row is None or not is_published(ev, marks["rallies"].get(key)):
            continue
        facts, details = rally_facts(row, record), published_details(row, record)
        recorded = recorded_contacts(record, True)
        # A server that was left out for want of a serve mark is not a correction.
        waiting = facts["server"] is None and serve_missing(ev, row, record)
        known = lambda f: {**f, "server": None} if waiting else f
        try:
            tagged = tag_facts(row, ev, durations[row["video_id"]])
            # Publishing the tag again changes nothing: what else the record holds came from elsewhere.
            again = apply_row(row, ev, durations[row["video_id"]])
            again = {"actions": rally_actions(again, ev, recorded)}
            same_facts, same_details = facts == known(rally_facts(row, again)), details == published_details(row, again)
        except TagError:
            tagged, same_facts, same_details = {}, False, True  # the log no longer fits the published rally
        if same_facts and same_details:
            continue
        if row["outcome"] not in EARNED | ERRORS:
            del state["rallies"][key]  # the ending was withdrawn: to tag again
            continue
        # Only what was corrected: a tag can hold more than what was published.
        same = lambda *names: facts["ending"] == tagged.get("ending") and all(facts[n] == tagged[n] for n in names)
        fixed = dict(ev, outcome=row["outcome"], unsure=row["outcome_confidence"] == "low", corrected=True)
        for name in ("player", "server"):
            if not same(name) and not (name == "server" and waiting):
                fixed[name] = facts[name]
        if not same("receiver", "grade"):
            graded = facts["receiver"] is not None and facts["grade"] in GRADES and facts["grade"] != "error"
            fixed["reception"] = {"player": facts["receiver"], "grade": facts["grade"]} if graded else None
        if not same_details:
            fixed.pop("details", None)
            if details:
                fixed["details"] = details
        state["rallies"][key] = fixed
    return state


ENDING_NAMES = {"ace": "ace", "kill": "kill", "block": "block", "serve_error": "serve error",
                "attack_error": "attack error", "reception_error": "reception error",
                "ball_handling": "ball handling fault", "net_fault": "net fault", "line_fault": "line fault",
                "rotation_fault": "rotation fault", "other_error": "other error"}


def published_changes(before, after):
    """Compare two {"rows", "records", "anchors"} of a match (see load_units).

    Returns {"new": n, "changed": n, "lines": [...]}: rallies that gain their first
    ending, rallies that change otherwise, and one line per published value that a
    reader of the site would see replaced or removed."""
    out = {"new": 0, "changed": 0, "lines": []}
    ending = lambda v: f"{'our' if v[0] == 'us' else 'their'} {ENDING_NAMES.get(v[1], v[1])}"
    shirt = lambda v: f"#{v}"
    fields = (("ending", "ending", ending), ("player", "deciding player", shirt), ("server", "server", shirt),
              ("receiver", "receiver", shirt), ("grade", "pass", str))
    for key in sorted(before["rows"], key=_key_order):
        old, new = before["rows"][key], after["rows"].get(key)
        old_rec, new_rec = before["records"].get(key), after["records"].get(key)
        if new is None or (old == new and old_rec == new_rec):
            continue
        if old["winner"] != new["winner"]:
            s, n = key.split(":")
            out["lines"].append(f"Set {s}, rally {n}: point for {old['winner']} → {new['winner']}, "
                                f"score {old['score_us_after']}-{old['score_them_after']} → {new['score_us_after']}-{new['score_them_after']}")
        first = old["outcome"] == "unknown" and new["outcome"] != "unknown"
        out["new" if first else "changed"] += 1
        a, b = rally_facts(old, old_rec), rally_facts(new, new_rec)
        parts = []
        for name, label, show in fields:
            if a[name] == b[name] or a[name] is None or (name == "ending" and old["outcome"] == "unknown"):
                continue
            if name in ("server", "receiver") and (a[name], b[name]) == (a["player"], b["player"]):
                continue  # the same person ended the rally: already listed
            gone = b[name] is None or (name == "ending" and new["outcome"] == "unknown")
            parts.append(f"{label} {show(a[name])} → {'none' if gone else show(b[name])}")
        a, b = (rally_details.flat(published_details(r, rec)) for r, rec in ((old, old_rec), (new, new_rec)))
        if (rally_facts(old, old_rec)["ending"] == rally_facts(new, new_rec)["ending"]):
            parts += [f"{name} {a[name]} → {b.get(name, 'none')}" for name in a if a[name] != b.get(name)]
        n_old, n_new = (len((r or {}).get("actions") or []) for r in (old_rec, new_rec))
        if n_new < n_old:
            parts.append(f"player actions {n_old} → {n_new}")
        if parts:
            s, n = key.split(":")
            out["lines"].append(f"Set {s}, rally {n}: {'; '.join(parts)}")
    for s in sorted(before["anchors"]):
        old, new = before["anchors"][s], after["anchors"].get(s) or {}
        for name, field, label in (("start_rotation", "label", "starting rotation"),
                                   ("first_server", "team", "first server")):
            a, b = (old.get(name) or {}).get(field), (new.get(name) or {}).get(field)
            if a not in (None, "unknown", b):
                out["lines"].append(f"Set {s}: {label} {a} → {b or 'none'}")
    old_sets, new_sets = before.get("sheet", {}), after.get("sheet", {})
    out["sheets"] = sorted(s for s in {*old_sets, *new_sets} if old_sets.get(s) != new_sets.get(s))
    shirts = lambda v: "none" if v in (None, []) else " ".join(map(str, v)) if isinstance(v, list) else str(v)
    subs = lambda v: ", ".join(f"#{x['out']} → #{x['in']} at {'-'.join(map(str, x['at_score'])) if x['at_score'] else 'an unknown score'}"
                               for x in v) or "none"
    for s in out["sheets"]:
        old, new = old_sets.get(s), new_sets.get(s)
        if old and not new:
            out["lines"].append(f"Set {s}: line-up and substitutions removed")
        elif old:
            for name, label, show in (("zones", "starting six", shirts), ("setter", "setter", shirts), ("libero", "libero", shirts),
                                      ("libero_for", "libero replaces", shirts), ("substitutions", "substitutions", subs)):
                if old[name] != new[name] and (name != "substitutions" or old[name]):
                    out["lines"].append(f"Set {s}: {label} {show(old[name])}; now {show(new[name])}")
    return out


def _key_order(key):
    return tuple(map(int, key.split(":")))


def load_units(read):
    """A match as separately comparable rallies and line-ups. read(name) returns a file's text or None."""
    rallies, actions, anchors, marks, sheet = map(read, ("rallies.csv", "player-actions.json", "anchors.json", MARKS, team_sheet.NAME))
    try:
        sheet = json.loads(sheet) if sheet else {}
        sheet = {"sheet": dict(sheet["sets"]), "kit": sheet["kit"]} if sheet else {}
    except (ValueError, KeyError, TypeError):
        sheet = {}  # an invalid sheet is reported by the compile
    return {"rows": {f"{r['set']}:{r['rally']}": r for r in csv.DictReader(io.StringIO(rallies or ""))},
            "records": {f"{r['set']}:{r['rally']}": r for r in json.loads(actions)["rallies"]} if actions else {},
            "anchors": json.loads(anchors)["sets"] if anchors else {},
            "marks": parse_marks(marks) if marks else {"rallies": {}, "lineups": {}}, **sheet}


def carry_over(start, sent, base):
    """What an open pull request holds, to put on top of the latest base branch.

    start: the base branch as the pull request last saw it. sent: the pull request.
    base: the base branch now. A rally or line-up the pull request changed (from tags,
    or by hand while reviewing) is kept, unless the base changed it since: then the
    base's correction stands, and its tag counts as published.
    Returns {"rallies": {key: {"id", "row", "record"}}, "lineups": {set: {"id", "anchor"}}};
    an entry without values keeps what the base has. An anchor of None was removed."""
    out = {"rallies": {}, "lineups": {}}
    unit = lambda side, key: (side["rows"].get(key), side["records"].get(key))
    for key in sorted(sent["rows"], key=_key_order):
        mark = sent["marks"]["rallies"].get(key)
        new_mark = mark is not None and mark != base["marks"]["rallies"].get(key)
        if key not in base["rows"] or not (new_mark or unit(sent, key) != unit(start, key)):
            continue
        entry = {"id": mark if new_mark else None}
        if unit(base, key) == unit(start, key):
            entry["row"], entry["record"] = unit(sent, key)
        out["rallies"][key] = entry
    for s in sorted({*sent["anchors"], *start["anchors"]}):
        mark = sent["marks"]["lineups"].get(s)
        new_mark = mark is not None and mark != base["marks"]["lineups"].get(s)
        if not (new_mark or sent["anchors"].get(s) != start["anchors"].get(s)):
            continue
        entry = {"id": mark if new_mark else None}
        if base["anchors"].get(s) == start["anchors"].get(s):
            entry["anchor"] = sent["anchors"].get(s)
        out["lineups"][s] = entry
    sheets, (first, now, last) = {}, (side.get("sheet", {}) for side in (start, sent, base))
    at = lambda side, s: side["marks"].get("sheets", {}).get(s)
    for s in sorted({*first, *now, *sent["marks"].get("sheets", {})}):
        new_mark = at(sent, s) is not None and at(sent, s) != at(base, s)
        if new_mark or now.get(s) != first.get(s):
            sheets[s] = {"id": at(sent, s) if new_mark else None,
                         **({"entry": now.get(s)} if last.get(s) == first.get(s) else {})}
    if sheets:
        out["sheets"] = sheets
    if sent.get("kit") and sent.get("kit") != start.get("kit") and base.get("kit") == start.get("kit"):
        out["kit"] = sent["kit"]
    return out


def compile_match(published_dir, evidence_dir, state, roster=None, marks=None, sent=None):
    """Merge tag state into published files. Returns (files, report).

    marks: which tags the published files already include (load_marks); those are not
    applied again. sent: what an open pull request already holds (carry_over)."""
    marks = {k: dict(v) for k, v in (marks or {"rallies": {}, "lineups": {}}).items()}
    sent = sent or {"rallies": {}, "lineups": {}}
    state = dict(state, lineups=with_rotations(state))
    published_dir, evidence_dir = Path(published_dir), Path(evidence_dir)
    manifest = json.loads((published_dir / "manifest.json").read_text(encoding="utf-8"))
    durations = {v["video_id"]: float(v["duration_seconds"]) for v in manifest["videos"]}
    with (published_dir / "rallies.csv").open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        need(tuple(reader.fieldnames or ()) == FIELDS_V11, "published rallies.csv is not v1.1+")
        rows = list(reader)
    by_key = {(int(r["set"]), int(r["rally"])): r for r in rows}

    pa_path, an_path = evidence_dir / "player-actions.json", evidence_dir / "anchors.json"
    if pa_path.is_file():
        actions_doc = json.loads(pa_path.read_text(encoding="utf-8"))
    else:
        actions_doc = {"schema_version": "1.0", "season": manifest["season"],
                       "match_id": str(manifest["nevobo_match_id"]), "team": manifest["team"],
                       "source_sha256": {}, "participants": [], "participants_complete": False,
                       "rallies": [], "replay_windows": []}
    anchors_doc = (json.loads(an_path.read_text(encoding="utf-8")) if an_path.is_file() else
                   {"schema_version": "pilot-0.2", "match_id": str(manifest["nevobo_match_id"]),
                    "source_sha256": {}, "sets": {}})

    numbers = set(roster["numbers"]) if roster else None
    liberos = set(roster.get("liberos") or []) if roster else set()
    report = {"tagged_rallies": 0, "already_published": 0, "already_sent": 0,
              "player_actions": 0, "lineups": 0, "completed_records": [], "servers_added": [],
              "skipped": [], "details_skipped": [], "rotations_skipped": [], "lineups_skipped": [], "subs": len(state["subs"]), "timeouts": len(state["timeouts"])}

    def check_shirt(n, where):
        need(numbers is None or n in numbers, f"{where}: #{n} is not on the DWF match roster")

    records = {(r["set"], r["rally"]): r for r in actions_doc["rallies"]}
    participants = set(actions_doc["participants"])
    first_serves = correct_first_serves(state["lineups"], marks["lineups"], by_key, records)
    winners = correct_winners(state.get("winners", {}), by_key, records)
    report["winners_corrected"] = [f"set {s} rally {n}: {was} → {by_key[(s, n)]['winner']}" for (s, n), was in sorted(winners.items())]
    rescored = {ev["set"] for ev in state.get("winners", {}).values()}
    scored = {k: r for k, r in by_key.items() if k[0] in rescored}  # these scores hold, whatever was sent before
    # What the open pull request holds comes first; newer tags go on top.
    for key_s, held in sent["rallies"].items():
        key, tag = _key_order(key_s), state["rallies"].get(key_s)
        if key not in by_key or key_s in state.get("cleared", {}) or (
                tag and held["id"] and not is_published(tag, held["id"])):
            continue  # cleared or tagged again since it was sent
        if key in scored and "row" in held:
            if held["row"]["winner"] != scored[key]["winner"]:
                continue  # its winner was corrected, or that was taken back, since it was sent
            rows_, records_ = {key: dict(held["row"], **{k: scored[key][k] for k in SCORE_FIELDS})}, {key: held["record"]} if held["record"] else {}
            if scored[key]["serving"] not in (held["row"]["serving"], "unknown"):
                served_by(key, scored[key]["serving"], scored[key]["serving_source"], rows_, records_)
            held = dict(held, row=rows_[key], record=records_.get(key))
        if held["id"]:
            marks["rallies"][key_s] = held["id"]
        if "row" in held:
            by_key[key] = held["row"]
            records.pop(key, None)
            if held["record"]:
                records[key] = held["record"]
                participants.update(a["actor"] for a in held["record"]["actions"]
                                    if a["side"] == "us" and a["actor"] is not None)
                participants.update((held["record"].get("on_court") or {}).get("players") or [])
            report["already_sent"] += 1
    for set_s, held in sent["lineups"].items():
        tag = state["lineups"].get(set_s)
        if tag and held["id"] and not is_published(tag, held["id"]):
            continue
        if held["id"]:
            marks["lineups"][set_s] = held["id"]
        if held.get("anchor"):
            anchors_doc["sets"][set_s] = held["anchor"]
        elif "anchor" in held:
            anchors_doc["sets"].pop(set_s, None)

    first_serves.update({k: v for k, v in correct_first_serves(state["lineups"], marks["lineups"], by_key, records).items() if k not in first_serves})
    # A correction that the open pull request already holds changes the log as well.
    first_serves.update({(int(r["set"]), 1): r["serving"] for r in rows if r["rally"] == "1" and r["set"] in state["lineups"]
                   and by_key[(int(r["set"]), 1)]["serving"] == state["lineups"][r["set"]]["first_server"] != r["serving"]})
    report["first_serves_corrected"] = [f"set {s}: {was} → {by_key[(s, 1)]['serving']}" for (s, _), was in sorted(first_serves.items())]

    tagged, included, first_contacts = {}, {}, set()
    for key_s, tag in state["rallies"].items():
        s, n = map(int, key_s.split(":"))
        where = f"set {s} rally {n}"
        row = by_key.get((s, n))
        if row is None:
            report["skipped"].append(f"{where}: not in published rally log")
            continue
        if is_published(tag, marks["rallies"].get(key_s)):
            included[(s, n)] = tag
            report["already_published"] += 1
            record = records.get((s, n))
            served = add_serve(record, row, tag) if serve_missing(tag, row, record) \
                and (numbers is None or tag["server"] in numbers) and tag["server"] not in liberos else None
            if served:
                records[(s, n)] = served
                if not (record and record["actions"]):
                    first_contacts.add((s, n))
                participants.add(tag["server"])
                report["servers_added"].append(f"{where}: #{tag['server']}")
            continue
        need(tag["outcome"] in EARNED | ERRORS, f"{where}: invalid outcome")
        for f in ("player", "server"):
            if tag.get(f) is not None:
                check_shirt(tag[f], where)
        if tag.get("reception"):
            check_shirt(tag["reception"]["player"], where)
        if tag.get("details"):  # optional: a wrong one is left out and reported, never a reason to stop
            details, notes = rally_details.usable(tag["details"], numbers, liberos)
            tag = dict(tag, details=details)
            report["details_skipped"] += [f"{where}: {note}" for note in notes]
        if tag.get("t_end") is not None:
            need(tag["t_end"] <= durations[row["video_id"]], f"{where}: time beyond video")
        if tag.get("t_serve") is None and tag.get("t_end") is not None and row["timing_confidence"] in ("high", "medium"):
            # Keep actions inside an already reliable rally window.
            lo = float(row["t_serve"]) if row["t_serve"] else 0.0
            hi = float(row["t_end"]) if row["t_end"] else tag["t_end"]
            tag = dict(tag, t_end=min(max(tag["t_end"], lo), hi))
        if tag.get("details"):
            start = tag.get("t_serve")
            if start is None and row["timing_confidence"] in ("high", "medium") and row["t_serve"]:
                start = float(row["t_serve"])
            tag = dict(tag, details=rally_details.measured(tag["details"], start, tag.get("t_end"), [
                (w["start"], w["end"]) for w in actions_doc["replay_windows"] if w["video_id"] == row["video_id"]]))
        by_key[(s, n)] = apply_row(row, tag, durations[row["video_id"]])
        report["tagged_rallies"] += 1
        old = records.get((s, n))
        recorded = recorded_contacts(old, key_s in marks["rallies"])
        acts = rally_actions(by_key[(s, n)], tag, recorded)
        if recorded:
            report["completed_records"].append(f"{where}: {len(recorded)} earlier actions, now {len(acts)}")
        for a in acts:
            if a["side"] == "us" and a["actor"] in liberos and a["skill"] in ("serve", "block"):
                raise TagError(f"{where}: libero #{a['actor']} cannot {a['skill']}")
        tagged[(s, n)] = (tag, acts, old if recorded else None)
        marks["rallies"][key_s] = tag_id(state["rallies"][key_s])  # as it was saved: tag may have a clamped time

    noted = []  # sets whose rotations are published below, once the rally log is final
    for set_s, lineup in sorted(state["lineups"].items()):
        s = int(set_s)
        if is_published(lineup, marks["lineups"].get(set_s)):
            continue
        for p in lineup["zones"] + ([lineup["libero"]] if lineup.get("libero") is not None else []):
            check_shirt(p, f"set {s} lineup")
        rows_in_set = {int(r["rally"]): r for (ks, _), r in by_key.items() if ks == s}
        anchor = anchor_for(lineup, rows_in_set)
        old = anchors_doc["sets"].get(set_s, {})
        if anchor is None:  # the start cannot be shown; rotations noted later in the set can
            anchor = {}
            report["lineups_skipped"].append(f"set {s}: rally 1 is not in the log or has no video time, so the start is not published")
        anchor["checkpoints"] = old.get("checkpoints", [])
        anchors_doc["sets"][set_s] = anchor
        marks["lineups"][set_s] = tag_id(lineup)
        report["lineups"] += 1
        if lineup.get("rotations"):
            noted.append(set_s)
        if (s, 1) in included and lineup.get("source") != "sheet":
            # The first rally stays as published; only who stood on court follows the new line-up.
            old = records.pop((s, 1), None)
            acts = old["actions"] if old else []
            on = on_court_for(lineup, by_key[(s, 1)], included[(s, 1)], acts)
            if acts or on:
                records[(s, 1)] = dict(old or {"set": s, "rally": 1, "review": "partial",
                                               "coverage": coverage_for([], by_key[(s, 1)]["serving"]),
                                               "actions": []}, on_court=on)
            if on:
                participants.update(on["players"])

    for (s, n), (tag, acts, old) in sorted(tagged.items()):
        lineup = state["lineups"].get(str(s))
        on = on_court_for(lineup, by_key[(s, n)], tag, acts) if lineup else None
        on = on or (old or {}).get("on_court")
        if not acts and on is None:
            records.pop((s, n), None)
            continue
        old = old or {"review": "partial", "coverage": None}
        records[(s, n)] = {"set": s, "rally": n, "review": max(old["review"], "partial", key=REVIEW.index),
                           "coverage": coverage_for(acts, by_key[(s, n)]["serving"], tag.get("details"), old),
                           "actions": acts, "on_court": on}
        report["player_actions"] += len(acts)
        participants.update(a["actor"] for a in acts if a["side"] == "us" and a["actor"] is not None)
        participants.update(a["set_destination"] for a in acts if a["side"] == "us" and a.get("set_destination") is not None)
        if on:
            participants.update(on["players"])
    keep_in_order(records, by_key, set(tagged) | first_contacts)
    drop_impossible_line_ups(records, by_key)

    # Who played where, per set. Without anything about it in these tags, the published positions stay as they are.
    told = rally_details.positions_by_set(state["lineups"], state["subs"],
                                          state.get("positions"), state.get("set_positions"))
    told = {s: {k: v for k, v in here.items() if numbers is None or int(k) in numbers}
            for s, here in told.items() if int(s) <= len(manifest["official_set_scores"])}
    if any(told.values()):
        by_set = actions_doc.pop("positions_by_set", {})
        # An older published list has one position per shirt: it counts in the sets where the shirt played.
        earlier = actions_doc.pop("positions", {})
        for (s, _), record in records.items():
            for shirt in {str(a["actor"]) for a in record["actions"] if a["side"] == "us"} & set(earlier):
                by_set.setdefault(str(s), {}).setdefault(shirt, earlier[shirt])
        for s, here in told.items():
            by_set.setdefault(s, {}).update(here)
        actions_doc["positions_by_set"] = {s: dict(sorted(here.items(), key=lambda x: int(x[0])))
                                           for s, here in sorted(by_set.items()) if here}
        report["positions"] = {s: len(here) for s, here in actions_doc["positions_by_set"].items()}

    actions_doc["rallies"] = [records[k] for k in sorted(records)]
    actions_doc["participants"] = sorted(participants)
    # Rally keys are unchanged, so the annotation mapping still holds; the
    # validators re-bind hashes for the edited rallies.csv.
    actions_doc["source_sha256"] = {}
    anchors_doc["source_sha256"] = {}
    manifest["approved_for_publication"] = False

    out_rows = [by_key[k] for k in sorted(by_key)]
    recount_review_notes(manifest, out_rows)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS_V11, lineterminator="\n")
    writer.writeheader()
    writer.writerows(out_rows)
    for set_s in noted:
        report["rotations_skipped"] += add_checkpoints(anchors_doc, set_s, state["lineups"][set_s], state["subs"], buf.getvalue())
    anchors_doc["sets"] = {s: x for s, x in anchors_doc["sets"].items() if x != {"checkpoints": []}}
    rebind_decisions(manifest, published_dir / "rallies.csv", rows, out_rows, buf.getvalue(), first_serves, rescored)
    for (s, n), row in by_key.items():  # rotations noted at a rally whose server is another team now
        for c in anchors_doc["sets"].get(str(s), {}).get("checkpoints", []) if s in rescored else []:
            if c["rally"] == n and "serving" in c and row["serving"] != "unknown":
                c["serving"] = row["serving"]
    files = {
        "export/manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        "export/rallies.csv": buf.getvalue(),
        "player-evidence/player-actions.json": json.dumps(actions_doc, ensure_ascii=False, indent=2) + "\n",
        "player-evidence/anchors.json": json.dumps(anchors_doc, ensure_ascii=False, indent=2) + "\n",
        MARKS: json.dumps({"schema_version": "1.0", "match_id": str(manifest["nevobo_match_id"]),
                           "rallies": {k: marks["rallies"][k] for k in sorted(marks["rallies"], key=_key_order)},
                           "lineups": dict(sorted(marks["lineups"].items()))}, indent=2) + "\n",
    }
    return files, report


def paths(repo, season, match_id, work=None):
    """Published data under repo; tags under work (default repo/recordings/work)."""
    repo = Path(repo)
    work = Path(work) if work else repo / "recordings/work"
    canonical = repo / "data" / season / "matches" / match_id
    if (canonical / "manifest.json").is_file():
        return {
            "published": canonical,
            "evidence": canonical,
            "tagging": work / match_id / "tagging",
            "roster": canonical / "roster.json",
            "ai": canonical / "ai-tags.jsonl",
            "sheet": canonical / team_sheet.NAME,
            "marks": canonical / MARKS,
        }
    return {
        "published": repo / "recordings/matches" / season / match_id,
        "evidence": repo / "recordings/player-evidence" / season / match_id,
        "tagging": work / match_id / "tagging",
        "roster": roster_mod.data_roster_path(repo / "data", season, match_id),
        "ai": repo / "recordings/ai-tags" / season / f"{match_id}.jsonl",
        "sheet": repo / "data" / season / "matches" / match_id / team_sheet.NAME,
        "marks": repo / "data" / season / "matches" / match_id / MARKS,
    }


def load_roster(repo, season, match_id):
    path = paths(repo, season, match_id)["roster"]
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise roster_mod.RosterError(f"roster {match_id}: unreadable JSON") from exc
    return roster_mod.summary(roster_mod.validate(doc, match_id))


def load_sheet(path, match_id, roster, rows):
    """(the team sheet as tagger events, None), or (nothing, reason) when it is invalid."""
    try:
        return team_sheet.tag_events(team_sheet.load(path, match_id, roster), rows), None
    except team_sheet.SheetError as exc:
        return {"lineups": {}, "subs": {}}, str(exc)


def has_tags(repo, season, match_id, work=None):
    """Anything to compile: a tag log, or AI pre-tags (a valid file with one that counts)."""
    p = paths(repo, season, match_id, work)
    if (p["tagging"] / "tags.jsonl").is_file():
        return True
    try:
        ai = load_ai_state(p["ai"], load_roster(repo, season, match_id))
    except TagError:
        return False
    return any(ev["confidence"] in counts for kind, counts in AI_COUNTS.items() for ev in ai[kind].values())


def build_candidate(repo, season, match_id, work=None, sent=None):
    """Compile tags.jsonl into tagging/candidate/. Returns (candidate_dir, report).

    sent: what the match's open pull request already holds (carry_over)."""
    p = paths(repo, season, match_id, work)
    need((p["published"] / "manifest.json").is_file(), f"match {match_id} is not published")
    roster = load_roster(repo, season, match_id)
    try:
        ai, ai_error = load_ai_state(p["ai"], roster), None
    except TagError as exc:  # optional input: an invalid file must not block people's tags
        ai, ai_error = {"rallies": {}, "lineups": {}}, f"AI pre-tags ignored: {exc}"
    with (p["published"] / "rallies.csv").open(newline="", encoding="utf-8") as fh:
        sheet, sheet_error = load_sheet(p["sheet"], match_id, roster, list(csv.DictReader(fh)))
    entered, marks = load_state(p["tagging"] / "tags.jsonl"), load_marks(p["marks"])
    human = with_sheet(entered, without_taken_back(sheet, entered, marks))
    state, ai_report = effective_state(human, ai)
    files, report = compile_match(p["published"], p["evidence"], state, roster, marks, sent)
    # What people entered about who played goes to the team sheet, with the scores as they are now.
    text, sheet_marks, report["sheet_skipped"] = merge_sheet(
        p["sheet"].read_text(encoding="utf-8") if p["sheet"].is_file() else None, entered,
        list(csv.DictReader(io.StringIO(files["export/rallies.csv"]))), json.loads(files["export/manifest.json"]), roster, marks, sent)
    if text is not None:
        files[team_sheet.NAME] = text
    files[MARKS] = json.dumps({**json.loads(files[MARKS]), "sheets": dict(sorted(sheet_marks.items()))}, indent=2) + "\n"
    report.update(ai_report, ai_error=ai_error, sheet_error=sheet_error)
    cand = p["tagging"] / "candidate"
    if cand.exists():
        shutil.rmtree(cand)
    for rel, text in files.items():
        dest = cand / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
    shutil.copy2(p["published"] / "observations.json", cand / "export/observations.json")
    return cand, report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match-id", required=True)
    ap.add_argument("--season", default="2026-27")
    ap.add_argument("--root", default=str(HERE.parent))
    args = ap.parse_args(argv)
    try:
        cand, report = build_candidate(args.root, args.season, args.match_id)
    except (TagError, roster_mod.RosterError, OSError, KeyError) as exc:
        print(f"TAG_COMPILE_ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"candidate": str(cand), **report}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
