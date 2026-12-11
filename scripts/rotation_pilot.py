"""HS11 rotation pilot: deterministic team-level rotation state per rally.

Pilot, pending analytical approval (issue #44). Reads a published v1.1
rallies.csv, a sanitized anchors file (rotation labels and evidence
references, no player identifiers) and the published analytics match file
(for analytical_eligibility). Writes a candidate JSON artefact for authoring
only; it changes no published export and models no substitutions and no
opponent rotation. See docs/rotation-pilot.md. Standard library only.

    python3 scripts/rotation_pilot.py --rallies recordings/matches/2026-27/ID/rallies.csv \
        --anchors anchors.json --match-json data/analytics/video/matches/ID.json --out out.json
"""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from analyze_recordings import FIELDS_V11

SCHEMA_VERSION = "pilot-0.1"
LABELS = tuple(f"R{i}" for i in range(1, 7))
MIN_ATTEMPTS = 5
PLAYER_REF = re.compile(r"#\s*\d")
SIDES = ("us", "them")

SET_KEYS = {"first_server", "start_rotation", "checkpoints"}
FIRST_SERVER_KEYS = {"team", "source", "evidence"}
START_KEYS = {"label", "source", "evidence"}
CHECKPOINT_KEYS = {"rally", "label", "source", "evidence", "serving"}
CHECKPOINT_REQUIRED = {"rally", "label", "source", "evidence"}


def fail(msg):
    raise ValueError(msg)


def require(cond, msg):
    if not cond:
        fail(msg)


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- inputs

def read_rallies(path):
    """Return {set: [row, ...]} sorted by rally; rows carry ints and strings."""
    sets = {}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        require(tuple(reader.fieldnames or []) == FIELDS_V11, "rallies.csv must be a v1.1 export")
        for raw in reader:
            require(None not in raw and all(v is not None for v in raw.values()), "Malformed CSV row")
            row = {
                "set": int(raw["set"]), "rally": int(raw["rally"]),
                "before": (int(raw["score_us_before"]), int(raw["score_them_before"])),
                "after": (int(raw["score_us_after"]), int(raw["score_them_after"])),
                "winner": raw["winner"], "csv_serving": raw["serving"],
            }
            require(row["winner"] in SIDES, "Invalid winner")
            delta = (row["after"][0] - row["before"][0], row["after"][1] - row["before"][1])
            require(delta == ((1, 0) if row["winner"] == "us" else (0, 1)), "Winner does not match score change")
            sets.setdefault(row["set"], []).append(row)
    for rows in sets.values():
        rows.sort(key=lambda r: r["rally"])
        numbers = [r["rally"] for r in rows]
        require(len(set(numbers)) == len(numbers), "Duplicate rally in CSV")
    return sets


def check_keys(obj, allowed, required, where):
    require(isinstance(obj, dict), f"{where} must be an object")
    unknown = set(obj) - allowed
    require(not unknown, f"Unknown keys in {where}: {sorted(unknown)}")
    missing = required - set(obj)
    require(not missing, f"Missing keys in {where}: {sorted(missing)}")


def check_evidence(value, where):
    require(isinstance(value, str), f"{where} evidence must be text")
    require(not PLAYER_REF.search(value), f"{where} evidence must not contain player numbers")


def check_label(value, where):
    require(value in LABELS or value == "unknown", f"{where} has invalid rotation label")


def load_anchors(path, rallies_by_set):
    """Validate the anchors file; return {set: normalized anchor dict}."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    check_keys(doc, {"schema_version", "match_id", "sets"}, {"schema_version", "match_id", "sets"}, "anchors")
    require(doc["schema_version"] == SCHEMA_VERSION, "Unsupported anchors schema_version")
    require(isinstance(doc["match_id"], str) and doc["match_id"], "anchors match_id must be text")
    require(not PLAYER_REF.search(doc["match_id"]), "match_id must not contain player numbers")
    require(isinstance(doc["sets"], dict), "anchors sets must be an object")
    out = {}
    for key, entry in doc["sets"].items():
        require(key.isdigit() and int(key) in rallies_by_set, f"Anchor set {key} not in rallies.csv")
        s = int(key)
        where = f"set {s}"
        check_keys(entry, SET_KEYS, set(), where)
        numbers = {r["rally"] for r in rallies_by_set[s]}
        norm = {"first_server": "unknown", "start_rotation": "unknown", "checkpoints": {}}
        fs = entry.get("first_server")
        if fs is not None:
            check_keys(fs, FIRST_SERVER_KEYS, FIRST_SERVER_KEYS, f"{where} first_server")
            check_evidence(fs["evidence"], f"{where} first_server")
            require(fs["source"] in ("observed", "unknown"), f"{where} first_server source invalid")
            require(fs["team"] in SIDES + ("unknown",), f"{where} first_server team invalid")
            require((fs["source"] == "observed") == (fs["team"] != "unknown"),
                    f"{where} first_server team and source disagree")
            norm["first_server"] = fs["team"]
        sr = entry.get("start_rotation")
        if sr is not None:
            check_keys(sr, START_KEYS, START_KEYS, f"{where} start_rotation")
            check_evidence(sr["evidence"], f"{where} start_rotation")
            check_label(sr["label"], f"{where} start_rotation")
            require(sr["source"] in ("observed", "unknown"), f"{where} start_rotation source invalid")
            require((sr["source"] == "observed") == (sr["label"] != "unknown"),
                    f"{where} start_rotation label and source disagree")
            norm["start_rotation"] = sr["label"]
        cps = entry.get("checkpoints", [])
        require(isinstance(cps, list), f"{where} checkpoints must be a list")
        for cp in cps:
            check_keys(cp, CHECKPOINT_KEYS, CHECKPOINT_REQUIRED, f"{where} checkpoint")
            require(isinstance(cp["rally"], int) and not isinstance(cp["rally"], bool), f"{where} checkpoint rally must be an integer")
            require(cp["rally"] in numbers, f"{where} checkpoint rally {cp['rally']} not in rallies.csv")
            require(cp["rally"] not in norm["checkpoints"], f"{where} duplicate checkpoint rally {cp['rally']}")
            require(cp["label"] in LABELS, f"{where} checkpoint has invalid rotation label")
            require(cp["source"] == "observed", f"{where} checkpoint source must be observed")
            check_evidence(cp["evidence"], f"{where} checkpoint")
            serving = cp.get("serving")
            require(serving is None or serving in SIDES, f"{where} checkpoint serving must be us or them")
            norm["checkpoints"][cp["rally"]] = (cp["label"], serving)
        out[s] = norm
    return out


# ------------------------------------------------------------- derivation

def segments(rows):
    """Split rows into contiguous runs (consecutive rally numbers, chained scores)."""
    out, cur = [], []
    for r in rows:
        if cur and (r["rally"] != cur[-1]["rally"] + 1 or r["before"] != cur[-1]["after"]):
            out.append(cur)
            cur = []
        cur.append(r)
    if cur:
        out.append(cur)
    return out


def step(label, advance):
    k = int(label[1])
    return f"R{k % 6 + 1}" if advance else label


def unstep(label, advance):
    k = int(label[1])
    return f"R{(k - 2) % 6 + 1}" if advance else label


def derive_set(rows, anchor):
    """Serving and HS11 rotation (with status) for each row of one set."""
    anchor = anchor or {"first_server": "unknown", "start_rotation": "unknown", "checkpoints": {}}
    cps = anchor["checkpoints"]
    conflicts, discontinuities = [], []
    serving, rotation, status = {}, {}, {}
    start_used = False
    for seg in segments(rows):
        n = len(seg)
        first = seg[0]
        at_start = first["rally"] == 1 and first["before"] == (0, 0)
        if not at_start:
            discontinuities.append(first["rally"])
        srv = [None] * n
        if at_start and anchor["first_server"] in SIDES:
            srv[0] = anchor["first_server"]
        for i in range(1, n):
            srv[i] = seg[i - 1]["winner"]
        anchors = {}
        if at_start and anchor["start_rotation"] != "unknown":
            anchors[0] = anchor["start_rotation"]
            start_used = True
        for i, r in enumerate(seg):
            if r["rally"] not in cps:
                continue
            label, cp_srv = cps[r["rally"]]
            if cp_srv is not None:
                if srv[i] is None:
                    srv[i] = cp_srv
                elif srv[i] != cp_srv:
                    conflicts.append({"kind": "serving", "rally": r["rally"], "expected": srv[i], "observed": cp_srv})
            if i in anchors and anchors[i] != label:
                conflicts.append({"kind": "rotation", "rally": r["rally"], "expected": anchors[i], "observed": label})
            anchors[i] = label if i not in anchors else anchors[i]
        rot, st = [None] * n, ["unknown"] * n
        if anchors:
            fa = min(anchors)
            if fa > 0 and all(srv[j] is not None for j in range(fa)):
                rot[fa] = anchors[fa]
                for j in range(fa - 1, -1, -1):
                    rot[j] = unstep(rot[j + 1], srv[j] == "them" and seg[j]["winner"] == "us")
                    st[j] = "inferred"
        for i in range(n):
            if i in anchors:
                if rot[i] is not None and rot[i] != anchors[i]:
                    conflicts.append({"kind": "rotation", "rally": seg[i]["rally"], "expected": rot[i], "observed": anchors[i]})
                rot[i], st[i] = anchors[i], "observed"
            if i + 1 < n and rot[i] is not None and srv[i] is not None:
                rot[i + 1] = step(rot[i], srv[i] == "them" and seg[i]["winner"] == "us")
                st[i + 1] = "inferred"
        for i, r in enumerate(seg):
            serving[r["rally"]], rotation[r["rally"]], status[r["rally"]] = srv[i], rot[i], st[i]
    if conflicts:
        serving = {k: None for k in serving}
        rotation = {k: None for k in rotation}
        status = {k: "unknown" for k in status}
    return {"serving": serving, "rotation": rotation, "status": status, "conflicts": conflicts,
            "discontinuities": discontinuities, "start_used": start_used}


def set_report(rows, anchor, derived):
    status = derived["status"]
    out_rows = [[r["rally"], derived["serving"][r["rally"]] or "unknown",
                 derived["rotation"][r["rally"]] or "unknown", status[r["rally"]]] for r in rows]
    mismatches, compared = [], 0
    for r in rows:
        d = derived["serving"][r["rally"]]
        if d is not None and r["csv_serving"] in SIDES:
            compared += 1
            if d != r["csv_serving"]:
                mismatches.append({"rally": r["rally"], "derived": d, "csv": r["csv_serving"]})
    observed = sum(1 for s in status.values() if s == "observed")
    inferred = sum(1 for s in status.values() if s == "inferred")
    return {
        "checkpoints": len((anchor or {}).get("checkpoints", {})),
        "conflicts": derived["conflicts"],
        "coverage": {"rallies": len(rows), "known": observed + inferred, "observed": observed,
                     "inferred": inferred, "unknown": len(rows) - observed - inferred,
                     "discontinuities": derived["discontinuities"]},
        "first_server": (anchor or {}).get("first_server", "unknown"),
        "rows": out_rows,
        "serving_diagnostics": {"compared": compared, "csv_mismatches": mismatches},
        "start_rotation_used": derived["start_used"],
    }


def empty_counts():
    return {"receive_attempts": 0, "receive_won": 0, "serve_attempts": 0, "serve_won": 0}


def add_counts(counts, r, serving, rotation, status):
    if status == "unknown" or rotation is None or serving is None:
        return
    key = "receive" if serving == "them" else "serve"
    counts[rotation][f"{key}_attempts"] += 1
    counts[rotation][f"{key}_won"] += r["winner"] == "us"


def build(rallies_path, anchors_path, match_path, rallies_by_set=None):
    rallies_by_set = rallies_by_set or read_rallies(rallies_path)
    anchors = load_anchors(anchors_path, rallies_by_set)
    match = json.loads(Path(match_path).read_text(encoding="utf-8"))
    elig = match.get("analytical_eligibility")
    require(isinstance(elig, dict) and "season_rate_aggregation" in elig, "match JSON lacks analytical_eligibility")
    anchor_doc = json.loads(Path(anchors_path).read_text(encoding="utf-8"))
    require(str(match.get("match_id")) == anchor_doc["match_id"], "anchors match_id does not match the match JSON")
    rates_allowed = elig["season_rate_aggregation"] is True

    sets_out, per_set = {}, {}
    totals = {lab: empty_counts() for lab in LABELS}
    for s in sorted(rallies_by_set):
        rows = rallies_by_set[s]
        derived = derive_set(rows, anchors.get(s))
        sets_out[str(s)] = set_report(rows, anchors.get(s), derived)
        counts = {lab: empty_counts() for lab in LABELS}
        for r in rows:
            n = r["rally"]
            add_counts(counts, r, derived["serving"][n], derived["rotation"][n], derived["status"][n])
        per_set[str(s)] = counts
        for lab in LABELS:
            for k, v in counts[lab].items():
                totals[lab][k] += v

    per_rotation = {}
    for lab in LABELS:
        c, entry = totals[lab], {}
        for phase in ("receive", "serve"):
            att, won = c[f"{phase}_attempts"], c[f"{phase}_won"]
            entry[f"{phase}_attempts"], entry[f"{phase}_won"] = att, won
            entry[f"{phase}_small_sample"] = att < MIN_ATTEMPTS
            entry[f"{phase}_rate"] = round(won / att, 4) if rates_allowed and att >= MIN_ATTEMPTS else None
        per_rotation[lab] = entry

    return {
        "schema_version": SCHEMA_VERSION,
        "status": "pilot, pending analytical approval",
        "match_id": anchor_doc["match_id"],
        "eligibility": {
            "score_flow": elig.get("score_flow"),
            "season_rate_aggregation": elig["season_rate_aggregation"],
            "technical_observations": elig.get("technical_observations"),
            "rates_allowed": rates_allowed,
        },
        "sets": sets_out,
        "per_rotation": per_rotation,
        "per_set_per_rotation": per_set,
        "inputs": {"anchors_sha256": sha256_file(anchors_path), "match_json_sha256": sha256_file(match_path),
                   "rallies_sha256": sha256_file(rallies_path)},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rallies", required=True, type=Path)
    ap.add_argument("--anchors", required=True, type=Path)
    ap.add_argument("--match-json", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    result = build(args.rallies, args.anchors, args.match_json)
    args.out.write_text(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
