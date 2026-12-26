#!/usr/bin/env python3
"""Check a published rally log against the scoreboard bot's message log, and say what is known without video.

  python3 score_log.py --match-id 2017494 [--log "recordings/video/..._LOG.txt"]

The bot writes one message per change of the board, with a wall-clock time. That gives the
score, and so who served, also where the recording hangs or is missing. With the team's
line-up it gives the rotation and our server as well. Reads only; prints one JSON summary:

  corrections    steps of the board that are not one point: the scorer took something back
  rows_differ    published rallies whose score is not in the log, or at another time
  not_published  final log scores (after corrections) without a published rally
  clock_offset   video second = wall-clock second of the day + this (per video part)
  no_server      our serves, or unknown serves, for which score and line-up give no server

It never changes data. The log is one observational source: Nevobo stays official for results.
"""
import argparse
import csv
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai_tags  # noqa: E402

REPO = ai_tags.REPO
HEAD = re.compile(r"^[^\n\[]*, \[(\d{1,2} \w{3} \d{4}) at (\d{1,2}):(\d\d):(\d\d)\]:\n", re.M)
SCORE = re.compile(r"^\W*(?P<home>.+?) (?P<a>\d+)-(?P<b>\d+) \W*?(?P<away>[^\W\d_].*)\nCurrent set: (?P<set>\d)", re.M)
SAME = 2.5  # seconds between a message and the published score change


def parse(text, team):
    """[(second of the day, set, our points, their points)] in the order of the messages."""
    heads, out, day = list(HEAD.finditer(text)), [], None
    for i, h in enumerate(heads):
        body = text[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        day = day or h[1]
        m = SCORE.search(body)
        if not m:
            continue
        home = m["home"].strip().lower() == team.lower()
        if not home and m["away"].strip().lower() != team.lower():
            raise ValueError(f"{team} is not in the message {m[0].splitlines()[0]!r}")
        a, b = int(m["a"]), int(m["b"])
        second = int(h[2]) * 3600 + int(h[3]) * 60 + int(h[4]) + (86400 if h[1] != day else 0)
        out.append((second, int(m["set"]), *((a, b) if home else (b, a))))
    return out


def settle(events):
    """(points that stand, corrections). A step back removes the points after the score it returns to."""
    stand, corrections, before = [], [], {}
    for ev in events:
        second, s, us, them = ev
        last = before.get(s, (0, 0))
        if (us - last[0], them - last[1]) not in ((1, 0), (0, 1)):
            corrections.append({"set": s, "from": list(last), "to": [us, them], "second": second})
            stand = [e for e in stand if e[1] != s or (e[2] <= us and e[3] <= them and e[2:] != (us, them))]
            # The corrected score itself stands, unless it only undoes the last point.
            if (us, them) != (0, 0) and not (stand and stand[-1][1] == s and stand[-1][2:] == (us, them)):
                kept = [e for e in events if e[1:] == (s, us, them) and e[0] <= second]
                stand.append(kept[0])
        else:
            stand.append(ev)
        before[s] = (us, them)
    return stand, corrections


def compare(rows, events, stand):
    """Offsets per video part, published rows that the log does not support, and log scores nobody published."""
    times = {}
    for second, *key in events:
        times.setdefault(tuple(key), []).append(second)
    key = lambda r: (int(r["set"]), int(r["score_us_after"]), int(r["score_them_after"]))  # noqa: E731
    offsets = {}
    for r in rows:
        if r["t_score_change"] and len(times.get(key(r), [])) == 1:
            offsets.setdefault(r["video_id"], []).append(float(r["t_score_change"]) - times[key(r)][0])
    offsets = {v: round(statistics.median(x), 1) for v, x in offsets.items()}
    differ = []
    for r in rows:
        seen = times.get(key(r))
        where = {"set": int(r["set"]), "rally": int(r["rally"]), "score": list(key(r)[1:])}
        if not seen:
            differ.append({**where, "why": "score not in the log"})
        elif r["t_score_change"] and r["video_id"] in offsets:
            off = min((float(r["t_score_change"]) - offsets[r["video_id"]] - t for t in seen), key=abs)
            if abs(off) > SAME:
                differ.append({**where, "why": f"published {off:+.0f} s from the message"})
    have = {key(r) for r in rows}
    return offsets, differ, [{"set": s, "score": [a, b], "second": t} for t, s, a, b in stand if (s, a, b) not in have]


def without_server(rallies):
    out = []
    for r in rallies:
        now = r["line_up"]
        if r["serving"] == "unknown" or (r["serving"] == "us" and (not now or now["server"] is None)):
            out.append({"set": r["set"], "rally": r["rally"], "serving": r["serving"],
                        "line_up_says": now and {"serving": now.get("serving"), "server": now["server"]}})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--match-id", required=True)
    ap.add_argument("--season", default="2026-27")
    ap.add_argument("--log", help="default: the one *_LOG.txt in recordings/video/ with the match date")
    a = ap.parse_args(argv)
    ctx = ai_tags.context(a.season, a.match_id)
    if a.log:
        path = Path(a.log)
    else:
        found = sorted((REPO / "recordings/video").glob(f"{ctx['date'].replace('-', '')}-*_LOG.txt"))
        if len(found) != 1:
            raise SystemExit(f"error: {len(found)} logs for {ctx['date']} in recordings/video/; use --log")
        path = found[0]
    events = parse(path.read_text(encoding="utf-8"), ctx["team"])
    if not events:
        raise SystemExit("error: no scores in the log")
    stand, corrections = settle(events)
    with (REPO / "data" / a.season / "matches" / a.match_id / "rallies.csv").open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    offsets, differ, missing = compare(rows, events, stand)
    print(json.dumps({"messages": len(events), "points_in_log": len(stand), "published_rallies": len(rows), "clock_offset": offsets,
                      "corrections": corrections, "rows_differ": differ, "not_published": missing,
                      "no_server": without_server(ctx["rallies"])}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
