"""Optional rally details: what a person or an AI may add to a tag, and how it becomes contacts.

A rally tag (tag_compile) says how the point ended and who decided it. `details` says
more, and every part of it is optional:

  serve:       {type, zone, miss, side}   the serve of the rally, by either team
               (side: us | them, only when the score log does not say who served)
  received:    positive | difficult | overpass   how the opponent received our serve
  received_dig: {player, grade}        who of us played it when it came straight back (overpass)
  end:         {type, from, touches, setter, miss, block_touch, dig, undefended, t}
               the attack that ended the rally (its side and player are in the tag)
  attacks:     earlier attacks in order: {side, player, setter, type, from, touches,
               block_touch, dig, cover, t}
               (t: the video second of the hit, on the recording's own timeline)
  all_attacks: true when no attack of the rally is missing

Two rules hold everywhere. An absent field means "not recorded", never "no". And nothing
here may stop a tag from being saved or published: `clean` and `usable` drop what is wrong
and say so. Field meanings: docs/data-contract.md, section 5.
"""

SERVE_TYPES = ("float", "force")
MISSES = ("net", "out")
RECEIVED = ("positive", "difficult", "overpass")
ATTACK_TYPES = ("spike", "tip", "setter_dump", "free_ball")
ATTACK_FROM = ("left", "middle", "right", "back")
DIGS = ("controlled", "difficult", "error")
POSITIONS = ("setter", "outside", "middle", "opposite", "libero")
# Service order from the setter (docs/hs11-rotation-reference.md).
SERVICE_ORDER = ("setter", "outside", "middle", "opposite", "outside", "middle")
MAX_ATTACKS = 30
TERMINAL = {("serve", "ace"), ("serve", "error"), ("reception", "error"), ("set", "error"), ("attack", "kill"),
            ("attack", "error"), ("attack", "blocked_terminal"), ("block", "point"), ("block", "error"), ("dig", "error")}


def _shirt(v):
    return type(v) is int and 0 <= v <= 999


def _one_of(*values):
    return lambda v: isinstance(v, str) and v in values


def _part(value, shape, where, dropped):
    """The valid fields of one object. A shape value is a check, or a nested shape."""
    if not isinstance(value, dict):
        dropped.append(where)
        return None
    out = {}
    for k, v in value.items():
        check = shape.get(k)
        if v is None:
            continue
        if isinstance(check, dict):
            inner = _part(v, check, f"{where}.{k}", dropped)
            if inner is not None:
                out[k] = inner
        elif check and check(v):
            out[k] = v
        else:
            dropped.append(f"{where}.{k}")
    return out


_SECONDS = lambda v: type(v) in (int, float) and 0 <= v < 1e6  # noqa: E731
_TOUCHES = lambda v: type(v) is int and 1 <= v <= 3  # noqa: E731
_ATTACK = {"type": _one_of(*ATTACK_TYPES), "from": _one_of(*ATTACK_FROM), "touches": _TOUCHES, "setter": _shirt, "t": _SECONDS,
           "block_touch": {"player": _shirt}, "dig": {"player": _shirt, "grade": _one_of(*DIGS)}}
_SERVE = {"type": _one_of(*SERVE_TYPES), "zone": lambda v: type(v) is int and 1 <= v <= 6, "miss": _one_of(*MISSES),
          "side": _one_of("us", "them")}
_END = {**_ATTACK, "miss": _one_of(*MISSES), "undefended": lambda v: v is True}
_RETURNED = {"player": _shirt, "grade": _one_of("controlled", "difficult")}
_EARLIER = {**_ATTACK, "side": _one_of("us", "them"), "player": _shirt, "cover": {"player": _shirt}}


def clean(details):
    """(details with only valid fields, or None when nothing is left; names of what was dropped)."""
    if details is None:
        return None, []
    if not isinstance(details, dict):
        return None, ["details"]
    dropped, out = [], {}
    for k, v in details.items():
        if v is None or v is False and k == "all_attacks":
            continue
        if k in ("serve", "end", "received_dig"):
            part = _part(v, {"serve": _SERVE, "end": _END}.get(k, _RETURNED), k, dropped)
            if part:
                out[k] = part
        elif k == "received" and _one_of(*RECEIVED)(v) or k == "all_attacks" and v is True:
            out[k] = v
        elif k == "attacks" and isinstance(v, list) and len(v) <= MAX_ATTACKS:
            rows = [_part(a, _EARLIER, f"attacks[{i}]", dropped) for i, a in enumerate(v)]
            good = [a for a in rows if a and "side" in a]
            dropped += [f"attacks[{i}].side" for i, a in enumerate(rows) if a is not None and "side" not in a]
            if len(good) < len(v):  # one is missing now, so the list is no longer everything
                dropped.append("all_attacks")
            if good:
                out[k] = good
        else:
            dropped.append(str(k)[:40])
    if "received_dig" in out and out.get("received") != "overpass":
        dropped.append("received_dig")
        del out["received_dig"]
    if "all_attacks" in dropped:
        out.pop("all_attacks", None)
    return out or None, dropped


def usable(details, numbers, liberos):
    """Details without shirts that are not on the match roster, and without a libero's block.

    Returns (details, notes). numbers: the roster, or None when there is none."""
    details, _ = clean(details)
    notes = []
    if not details:
        return None, notes

    def check(part, where):
        out = {}
        for k, v in part.items():
            if isinstance(v, dict):
                v = check(v, k)
                if k == "block_touch" and v.get("player") in liberos:
                    notes.append(f"libero #{v['player']} cannot block")
                    continue
            elif k in ("player", "setter") and numbers is not None and v not in numbers:
                notes.append(f"{where}: #{v} is not on the DWF match roster")
                continue
            out[k] = v
        return out

    out = dict(details)
    if "end" in out:
        out["end"] = check(out["end"], "last attack")
    if "received_dig" in out:
        out["received_dig"] = check(out["received_dig"], "their pass straight back to us")
    if "attacks" in out:
        out["attacks"] = [check(a, "earlier attack") for a in out["attacks"]]
    return out, notes


# ------------------------------------------------------------------ details -> contacts
# A contact here is a player-actions.json action without its number. time None = not
# measured: finish() spaces those evenly between the contacts around them.

def contact(side, skill, actor=None, outcome=None, time=None, **extra):
    return {"side": side, "skill": skill, "actor": actor, "outcome": outcome, "time": time,
            **{k: v for k, v in extra.items() if v is not None}}


def measured(details, start, end, replays=()):
    """The details without attack times that cannot be right: outside the rally, in a replay, or not after the attack before.

    start, end: the serve and end marks. Without an end mark no time can be checked, so none is used. Without a
    serve mark the rally began after any replay that ended before its own end."""
    last, out = start, dict(details)
    if last is None:
        last = max((hi for _, hi in replays if end is not None and hi < end), default=-1)

    def check(a):
        nonlocal last
        if a.get("t") is None:
            return a
        if end is not None and last < a["t"] <= end and not any(lo <= a["t"] <= hi for lo, hi in replays):
            last = a["t"]
            return a
        return {k: v for k, v in a.items() if k != "t"}

    if out.get("attacks"):
        out["attacks"] = [check(a) for a in out["attacks"]]
    if out.get("end"):
        out["end"] = check(out["end"])
    return out


def attack_contacts(side, player, outcome, info, time=None, phase=None):
    """One attack with what led to it and the defence against it, in order. time: when it ended the rally."""
    other = "them" if side == "us" else "us"
    kind, setter = info.get("type"), info.get("setter")
    out = []
    if side == "us" and setter is not None and setter != player and kind != "setter_dump" and info.get("touches", 3) == 3:
        out.append(contact("us", "set", setter, set_destination=player))
    dig = info.get("dig") if side == "them" else None
    out.append(contact(side, "attack", player if side == "us" else None, outcome, info.get("t", time), attack_type=kind,
                       attack_from=info.get("from"), touches=info.get("touches"), attack_phase=phase,
                       miss=info.get("miss") if outcome == "error" else None,
                       undefended=True if outcome == "kill" and side == "them" and info.get("undefended") and not dig else None))
    if side == "them" and "block_touch" in info and outcome in ("kill", "continued"):
        out.append(contact("us", "block", info["block_touch"].get("player"), "touch", time))
    if dig is not None and outcome in ("kill", "continued"):
        out.append(contact("us", "dig", dig.get("player"), "error" if outcome == "kill" else
                           None if dig.get("grade") == "error" else dig.get("grade"), time))
    if side == "us" and "cover" in info and outcome == "continued":
        out.append(contact(other, "block", None, "touch"))
        out.append(contact("us", "dig", info["cover"].get("player"), "controlled", cover=True))
    return out


def earlier_contacts(details, serving):
    """Contacts of the attacks before the last one. The first is "first" when the receiving team made it."""
    out = []
    for i, a in enumerate(details.get("attacks") or []):
        phase = None if serving not in ("us", "them") else "first" if i == 0 and a["side"] != serving else "transition"
        out += attack_contacts(a["side"], a.get("player"), "continued", a, phase=phase)
    return out


def end_phase(details, side, serving):
    if details.get("attacks"):
        return "transition"
    if details.get("all_attacks") and serving in ("us", "them"):
        return "transition" if side == serving else "first"
    return None


# ------------------------------------------------------------------ keeping what was recorded before

def _defuse(c):
    """An earlier contact that said it ended the rally, now that a tag says something else did."""
    if (c["skill"], c["outcome"]) not in TERMINAL:
        return c
    c = {k: v for k, v in c.items() if k not in ("miss", "undefended")}
    return dict(c, outcome={"serve": "in_play", "attack": "continued"}.get(c["skill"], "touch" if c["outcome"] == "point" else None))


def _fill(old, new):
    """The recorded contact, completed and corrected by the tag's."""
    out = {k: v for k, v in old.items() if k not in ("visibility", "observation", "confidence")}
    out.update({k: v for k, v in new.items() if v is not None}, tagged="filled")
    if out["outcome"] != "error":
        out.pop("miss", None)
    if new["skill"] == "reception" and not new.get("overpass"):
        out.pop("overpass", None)
    if out["outcome"] != "kill":
        out.pop("undefended", None)
    return out


def _take(contacts, skill, side=None):
    if contacts and contacts[0]["skill"] == skill and side in (None, contacts[0]["side"]):
        return contacts.pop(0)
    return None


def merge(old, head, middle, tail, serve_ended, all_known):
    """Contacts recorded before plus what a tag says. The tag wins where they differ.

    old: the recorded contacts. head, middle, tail: the tag's serve and reception, its
    earlier attacks, and the ending. serve_ended: ace or serve error. all_known: the tag
    lists the earlier attacks, so recorded ones between reception and ending give way."""
    old = [{k: v for k, v in c.items() if k != "contact"} for c in old if c.get("tagged") != "new"]
    if not old:
        return head + middle + tail
    serve = _take(old, "serve")
    side = serve["side"] if serve else next((c["side"] for c in head if c["skill"] == "serve"), None)
    was = {"serve": serve, "reception": _take(old, "reception", {"us": "them", "them": "us"}.get(side))}
    out = []
    for skill, recorded in was.items():
        now = next((c for c in head if c["skill"] == skill), None)
        if now:
            out.append(_fill(recorded, now) if recorded and recorded["side"] == now["side"] else now)
        elif recorded and not serve_ended:
            out.append(_defuse(recorded))
        elif recorded and recorded["outcome"] == "error" and out and out[-1]["outcome"] == "ace":
            out.append(recorded)  # the pass that the ace beat
    if serve_ended:
        return out
    returned = next((c for c in head if c["skill"] == "dig"), None)  # their pass came straight back to us
    if returned:
        same = _take(old, "dig", "us")
        out.append(_fill(_defuse(same), returned) if same else returned)

    hit = next((c for c in tail if c["skill"] == "attack"), None)
    last = next((i for i in range(len(old) - 1, -1, -1) if old[i]["skill"] == "attack"), None)
    if hit and last is not None and old[last]["side"] == hit["side"] and old[last]["outcome"] != "continued":
        # The same attack: complete it, with the set before it and the defence after it.
        after, old = old[last + 1:], old[:last + 1]
        new_hit = _fill(old.pop(), hit)
        tail = [new_hit if c is hit else c for c in tail]
        if old and old[-1]["skill"] == "set" and old[-1]["side"] == hit["side"]:
            if tail[0]["skill"] == "set":
                tail[0] = _fill(old.pop(), tail[0])
            elif all_known:
                tail.insert(0, old.pop())
        for c in after:
            if c["skill"] == "dig" and hit.get("undefended"):
                continue  # nobody went for the ball, says the tag
            same = next((i for i, x in enumerate(tail) if (x["side"], x["skill"]) == (c["side"], c["skill"])), None)
            if same is not None and tail[same].get("tagged") != "filled":
                tail[same] = _fill(c, tail[same])
            elif same is None and new_hit["outcome"] == "kill" and c["side"] != hit["side"] and (
                    c["skill"] == "block" and c["outcome"] in ("touch", "no_touch", None)
                    or c["skill"] == "dig" and c["outcome"] in ("error", None)):
                tail.append(c)
        if any(c["skill"] == "dig" and c["side"] != hit["side"] for c in tail):
            new_hit.pop("undefended", None)  # recorded before; the tag names who went for it
    between = middle if all_known else [_defuse(c) for c in old] + middle
    if tail and tail[0]["skill"] == "reception" and not between and out and out[-1]["skill"] == "reception" \
            and out[-1]["side"] == tail[0]["side"]:
        tail = [_fill(out.pop(), tail[0])]
    # A block touch comes before the dig it led to.
    tail.sort(key=lambda c: {"set": 0, "attack": 1, "block": 2}.get(c["skill"], 3))
    return out + between + tail


def finish(contacts, video_id, confidence, lo=None, hi=None):
    """Numbered actions with times inside [lo, hi]; [] when no time is known at all."""
    times = [c["time"] for c in contacts]
    known = [t for t in times if t is not None]
    hi = hi if hi is not None else max(known, default=None)
    if hi is None:
        return []
    lo = min(lo if lo is not None else min(known, default=hi), hi)
    out, prev = [], lo
    for i, c in enumerate(contacts):
        if times[i] is None:  # evenly between the measured contacts around the gap
            j = next((k for k in range(i, len(times)) if times[k] is not None), len(times))
            stop = min(max(times[j] if j < len(times) else hi, prev), hi)
            steps = j - i - (j == len(times)) + (i > 0)
            times[i] = prev + (stop - prev) * (i > 0 or steps == 0) / max(steps, 1)
        prev = times[i] = min(max(times[i], prev), hi)
        new = {"visibility": "partial", "observation": "observed", "confidence": confidence, "video_id": video_id}
        if "confidence" not in c:  # not a contact that was recorded before and stays as it is
            c = {**new, "tagged": "new", **c}
        out.append({**c, "contact": i + 1, "time": round(float(prev), 2)})
    return out


# ------------------------------------------------------------------ contacts -> details

def read_back(actions, ended_by_attack):
    """The details that a rally's published contacts hold (what the tagger would show)."""
    out, attacks, setter = {}, [], None
    for a in actions:
        us, skill = a["side"] == "us", a["skill"]
        if skill == "serve":
            out["serve"] = {"type": a.get("serve_type"), "zone": a.get("target_zone"), "miss": a.get("miss")}
        elif skill == "reception" and not us and not attacks:
            out["received"] = "overpass" if a.get("overpass") else a["outcome"] if a["outcome"] != "error" else None
        elif skill == "dig" and us and not attacks and out.get("received") == "overpass":
            out["received_dig"] = {"player": a["actor"], "grade": a["outcome"]}
        elif skill == "set" and us:
            setter = a["actor"]
        elif skill == "attack":
            attacks.append({"side": a["side"], "player": a["actor"] if us else None, "type": a.get("attack_type"),
                            "from": a.get("attack_from"), "touches": a.get("touches"), "miss": a.get("miss"),
                            "undefended": a.get("undefended"), "setter": setter if us else None})
            setter = None
        elif attacks and us and attacks[-1]["side"] == "them":
            if skill == "block" and a["outcome"] == "touch":
                attacks[-1]["block_touch"] = {"player": a["actor"]}
            elif skill == "dig":
                attacks[-1]["dig"] = {"player": a["actor"], "grade": a["outcome"]}
        elif attacks and us and skill == "dig" and a.get("cover"):
            attacks[-1]["cover"] = {"player": a["actor"]}
    if attacks and ended_by_attack:
        out["end"] = {k: v for k, v in attacks.pop().items() if k in _END}
    out["attacks"] = [{k: v for k, v in a.items() if k in _EARLIER} for a in attacks]
    return clean(out)[0]


def flat(details, prefix=""):
    """{"serve zone": 5, "attack 1 type": "tip", ...}: one entry per recorded value."""
    out = {}
    for k, v in (details or {}).items():
        name = f"{prefix}{'last attack' if k == 'end' else k.replace('_', ' ')}"
        if isinstance(v, dict):
            out.update(flat(v, name + " "))
        elif k == "attacks":
            for i, a in enumerate(v, 1):
                out.update(flat(a, f"{prefix}attack {i} "))
        else:
            out[name] = v
    return out


# ------------------------------------------------------------------ positions

def clean_positions(value):
    """{"36": "setter"} with only valid shirts and positions."""
    if not isinstance(value, dict):
        return {}
    return {str(int(k)): v for k, v in value.items()
            if isinstance(k, str) and k.isascii() and k.isdigit() and len(k) <= 3 and _one_of(*POSITIONS)(v)}


def positions_by_set(lineups, subs, match_wide=None, chosen=None):
    """Who played where in each set: {"1": {"36": "setter"}}. A player can change position between sets.

    From the starting sixes and the usual 5-1 order. A set whose libero replaces somebody who is
    not a middle follows another order, so there only the libero is known. What a person chose for
    a set wins. match_wide: an older list with one position per shirt for the whole match. It counts
    in the sets a shirt played, unless the starting sixes show that it changed position."""
    out, played, seen = {}, {}, {}
    for s, ev in lineups.items():
        at = ev["zones"].index(ev["setter"])
        here = {ev["zones"][(at + i) % 6]: name for i, name in enumerate(SERVICE_ORDER)}
        if ev.get("libero_for") is not None and here[ev["libero_for"]] != "middle":
            here = {}
        played[s] = set(ev["zones"])
        for x in sorted((x for x in subs.values() if x["set"] == ev["set"]), key=lambda x: x["before_rally"]):
            played[s].add(x["in"])
            if x["out"] in here:
                here.setdefault(x["in"], here[x["out"]])
        if ev.get("libero") is not None:
            here[ev["libero"]] = "libero"
            played[s].add(ev["libero"])
        out[s] = {str(shirt): name for shirt, name in here.items()}
        for shirt, name in out[s].items():
            seen.setdefault(shirt, set()).add(name)
    for s, shirts in played.items():
        for shirt in map(str, shirts):
            if shirt in (match_wide or {}) and len(seen.get(shirt, ())) < 2:
                out[s][shirt] = match_wide[shirt]
    for s, here in (chosen or {}).items():
        out.setdefault(s, {}).update(here)
    return {s: dict(sorted(here.items(), key=lambda x: int(x[0]))) for s, here in sorted(out.items()) if here}
