"""HS11 rotation pilot: deterministic team-level rotation state per rally.

Production calculator (existing pilot-0.2 interchange). Reads a validated v1.1
rallies.csv, a sanitized anchors file (rotation labels and evidence
references, no player identifiers) and the validated analytics match file
(for analytical_eligibility). Writes a candidate JSON artefact for authoring
only; it changes no published export and models no substitutions and no
opponent rotation. See docs/data-contract.md. Standard library only.

    work=$(mktemp -d)
    python3 scripts/analyze_recordings.py --out "$work"
    match=data/2026-27/matches/ID
    python3 scripts/rotation_pilot.py --rallies "$match/rallies.csv" \
        --anchors "$match/anchors.json" --match-json "$work/matches/ID.json" --out "$work/out.json"
"""
import argparse
import csv
import hashlib
import io
import math
import os
import tempfile
import json
import re
from pathlib import Path

from analyze_recordings import FIELDS_V11

SCHEMA_VERSION = "pilot-0.2"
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


# ---------------------------------------------------------------- inputs

def read_rallies(raw_bytes):
    """Return {set: [row, ...]} sorted by rally; rows carry ints and strings."""
    sets = {}
    with io.StringIO(raw_bytes.decode("utf-8"), newline="") as fh:
        reader = csv.DictReader(fh)
        require(tuple(reader.fieldnames or []) == FIELDS_V11, "rallies.csv must be a v1.1 export")
        for raw in reader:
            require(None not in raw and all(v is not None for v in raw.values()), "Malformed CSV row")
            row = {
                "set": int(raw["set"]), "rally": int(raw["rally"]),
                "before": (int(raw["score_us_before"]), int(raw["score_them_before"])),
                "after": (int(raw["score_us_after"]), int(raw["score_them_after"])),
                "winner": raw["winner"], "csv_serving": raw["serving"],
                "video_id": raw["video_id"], "review_status": raw["review_status"],
                "outcome": raw["outcome"], "actor": raw["actor"],
                "outcome_confidence": raw["outcome_confidence"],
            }
            require(row["winner"] in SIDES and row["csv_serving"] in SIDES + ("unknown",), "Invalid winner/serving")
            require(row["set"] > 0 and row["rally"] > 0 and
                    sum(row["after"]) == row["rally"] and min(*row["before"], *row["after"]) >= 0,
                    "Invalid rally index/score")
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


def check_evidence(value, where, row, source):
    # Typed locators and enumerated bases, never free-text/player attribution.
    if source == "unknown":
        require(value is None, f"{where} unknown evidence must be null")
        return
    check_keys(value, {"video_id", "time", "basis", "confidence"},
               {"video_id", "time", "basis", "confidence"}, where)
    require(row is not None and isinstance(value["video_id"], str)
            and value["video_id"] == row["video_id"] and not PLAYER_REF.search(value["video_id"]),
            f"{where} invalid video")
    t = value["time"]
    require(type(t) in (int, float) and math.isfinite(t) and t >= 0, f"{where} invalid time")
    require(value["confidence"] in ("high", "medium"), f"{where} insufficient confidence")
    basis = ("visible_first_serve", "visible_formation", "visible_zone_one") if source == "observed" else ("verified_service_order", "verified_lineup")
    require(value["basis"] in basis, f"{where} invalid evidence basis")


def check_label(value, where):
    require(value in LABELS or value == "unknown", f"{where} has invalid rotation label")


def load_anchors(doc, rallies_by_set):
    """Validate the anchors file; return {set: normalized anchor dict}."""
    check_keys(doc, {"schema_version", "match_id", "source_sha256", "sets"}, {"schema_version", "match_id", "source_sha256", "sets"}, "anchors")
    require(doc["schema_version"] == SCHEMA_VERSION, "Unsupported anchors schema_version")
    require(isinstance(doc["match_id"], str) and doc["match_id"], "anchors match_id must be text")
    require(not PLAYER_REF.search(doc["match_id"]), "match_id must not contain player numbers")
    require(isinstance(doc["sets"], dict), "anchors sets must be an object")
    out = {}
    for key, entry in doc["sets"].items():
        require(key.isdigit() and str(int(key)) == key and int(key) in rallies_by_set, f"Anchor set {key} not in rallies.csv")
        s = int(key)
        where = f"set {s}"
        check_keys(entry, SET_KEYS, set(), where)
        numbers = {r["rally"]: r for r in rallies_by_set[s]}
        norm = {"first_server": "unknown", "start_rotation": "unknown", "start_source": "unknown", "checkpoints": {}}
        fs = entry.get("first_server")
        if fs is not None:
            check_keys(fs, FIRST_SERVER_KEYS, FIRST_SERVER_KEYS, f"{where} first_server")
            check_evidence(fs["evidence"], f"{where} first_server", numbers.get(1), fs["source"])
            require(fs["source"] in ("observed", "derived", "unknown"), f"{where} first_server source invalid")
            require(fs["team"] in SIDES + ("unknown",), f"{where} first_server team invalid")
            require((fs["source"] != "unknown") == (fs["team"] != "unknown"),
                    f"{where} first_server team and source disagree")
            norm["first_server"] = fs["team"]
        sr = entry.get("start_rotation")
        if sr is not None:
            check_keys(sr, START_KEYS, START_KEYS, f"{where} start_rotation")
            check_evidence(sr["evidence"], f"{where} start_rotation", numbers.get(1), sr["source"])
            check_label(sr["label"], f"{where} start_rotation")
            require(sr["source"] in ("observed", "derived", "unknown"), f"{where} start_rotation source invalid")
            require((sr["source"] != "unknown") == (sr["label"] != "unknown"),
                    f"{where} start_rotation label and source disagree")
            norm["start_rotation"] = sr["label"]
            norm["start_source"] = sr["source"]
        cps = entry.get("checkpoints", [])
        require(isinstance(cps, list), f"{where} checkpoints must be a list")
        for cp in cps:
            check_keys(cp, CHECKPOINT_KEYS, CHECKPOINT_REQUIRED, f"{where} checkpoint")
            require(isinstance(cp["rally"], int) and not isinstance(cp["rally"], bool), f"{where} checkpoint rally must be an integer")
            require(cp["rally"] in numbers, f"{where} checkpoint rally {cp['rally']} not in rallies.csv")
            require(cp["rally"] not in norm["checkpoints"], f"{where} duplicate checkpoint rally {cp['rally']}")
            require(cp["label"] in LABELS, f"{where} checkpoint has invalid rotation label")
            require(cp["source"] in ("observed", "derived"), f"{where} checkpoint source must be observed or derived")
            check_evidence(cp["evidence"], f"{where} checkpoint", numbers[cp["rally"]], cp["source"])
            serving = cp.get("serving")
            require(serving is None or serving in SIDES, f"{where} checkpoint serving must be us or them")
            norm["checkpoints"][cp["rally"]] = (cp["label"], serving, cp["source"])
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
    anchor = anchor or {"first_server": "unknown", "start_rotation": "unknown", "start_source": "unknown", "checkpoints": {}}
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
        anchor_sources = {}
        if at_start and anchor["start_rotation"] != "unknown":
            anchors[0] = anchor["start_rotation"]
            anchor_sources[0] = anchor["start_source"]
            start_used = True
        for i, r in enumerate(seg):
            if r["rally"] not in cps:
                continue
            label, cp_srv, cp_source = cps[r["rally"]]
            if cp_srv is not None:
                if srv[i] is None:
                    srv[i] = cp_srv
                elif srv[i] != cp_srv:
                    conflicts.append({"kind": "serving", "rally": r["rally"], "expected": srv[i], "observed": cp_srv})
            if i in anchors and anchors[i] != label:
                conflicts.append({"kind": "rotation", "rally": r["rally"], "expected": anchors[i], "observed": label})
            anchors[i] = label if i not in anchors else anchors[i]
            if i not in anchor_sources or cp_source == "observed":
                anchor_sources[i] = cp_source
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
                rot[i], st[i] = anchors[i], "observed" if anchor_sources[i] == "observed" else "inferred"
            # A rally they won never rotates us, whoever served it.
            if i + 1 < n and rot[i] is not None and (srv[i] is not None or seg[i]["winner"] == "them"):
                rot[i + 1] = step(rot[i], srv[i] == "them" and seg[i]["winner"] == "us")
                st[i + 1] = "inferred"
        for i, r in enumerate(seg):
            serving[r["rally"]], rotation[r["rally"]], status[r["rally"]] = srv[i], rot[i], st[i]
    # Compare before invalidation so contradictions remain visible.
    mismatches = [{"rally": r["rally"], "derived": serving[r["rally"]], "csv": r["csv_serving"]}
                  for r in rows if serving[r["rally"]] is not None and r["csv_serving"] in SIDES
                  and serving[r["rally"]] != r["csv_serving"]]
    compared = sum(serving[r["rally"]] is not None and r["csv_serving"] in SIDES for r in rows)
    conflicts.extend({"kind": "csv_serving", **m} for m in mismatches)
    if conflicts:
        serving = {k: None for k in serving}
        rotation = {k: None for k in rotation}
        status = {k: "unknown" for k in status}
    return {"serving": serving, "rotation": rotation, "status": status, "conflicts": conflicts,
            "discontinuities": discontinuities, "start_used": start_used,
            "mismatches": mismatches, "compared": compared}


def set_report(rows, anchor, derived, official, rates_allowed):
    status = derived["status"]
    out_rows = [[r["rally"], derived["serving"][r["rally"]] or "unknown",
                 derived["rotation"][r["rally"]] or "unknown", status[r["rally"]]] for r in rows]
    observed = sum(1 for s in status.values() if s == "observed")
    inferred = sum(1 for s in status.values() if s == "inferred")
    return {
        "checkpoints": len((anchor or {}).get("checkpoints", {})),
        "conflicts": derived["conflicts"],
        "coverage": {"rallies": len(rows), "official_rallies": official, "known": observed + inferred,
                     "eligible": sum(status[r["rally"]] != "unknown" and derived["serving"][r["rally"]] is not None for r in rows) if rates_allowed else None, "observed": observed,
                     "inferred": inferred, "unknown": len(rows) - observed - inferred,
                     "discontinuities": derived["discontinuities"]},
        "first_server": (anchor or {}).get("first_server", "unknown"),
        "rows": out_rows,
        "serving_diagnostics": {"compared": derived["compared"], "csv_mismatches": derived["mismatches"]},
        "start_rotation_used": derived["start_used"],
    }


def empty_counts():
    return {"receive_attempts": 0, "receive_won": 0, "serve_attempts": 0, "serve_won": 0,
            "serve_reviewed": 0, "serve_outcome_classified": 0, "serve_aces": 0, "serve_errors": 0,
            "serve_classified_high": 0, "serve_classified_medium": 0}


def add_counts(counts, r, serving, rotation, status, technical):
    if status == "unknown" or rotation is None or serving is None:
        return
    key = "receive" if serving == "them" else "serve"
    counts[rotation][f"{key}_attempts"] += 1
    counts[rotation][f"{key}_won"] += r["winner"] == "us"
    if technical and serving == "us" and r["review_status"] == "reviewed":
        c = counts[rotation]
        c["serve_reviewed"] += 1
        # Non-serving terminal outcomes establish an in-play serve; an ambiguous
        # reception error is not treated as an ace or a known non-ace.
        direct = (r["outcome"], r["actor"]) in (("ace", "us"), ("serve_error", "us"))
        in_play = r["outcome"] in ("kill", "block", "attack_error")
        if r["outcome_confidence"] in ("high", "medium") and (direct or in_play):
            c["serve_outcome_classified"] += 1
            c["serve_classified_" + r["outcome_confidence"]] += 1
            c["serve_aces"] += r["outcome"] == "ace"
            c["serve_errors"] += r["outcome"] == "serve_error"


def build(rallies_path, anchors_path, match_path, *, bind=False):
    # Single read: validation, parsing and output refer to the same exact bytes.
    rb, ab, mb = (Path(p).read_bytes() for p in (rallies_path, anchors_path, match_path))
    rh, ah, mh = (hashlib.sha256(b).hexdigest() for b in (rb, ab, mb))
    match, anchor_doc = json.loads(mb), json.loads(ab)
    require(match.get("source_sha256", {}).get("rallies.csv") == rh, "match CSV source hash mismatch")
    if bind:
        old = anchor_doc.get("source_sha256", {})
        require(not old or old.get("rallies.csv") == rh, "rally mapping changed: check anchors before clearing source_sha256 and binding")
        anchor_doc["source_sha256"] = {"rallies.csv": rh, "match.json": mh}
        ab = (json.dumps(anchor_doc, sort_keys=True, indent=2) + "\n").encode()
        ah = hashlib.sha256(ab).hexdigest()
    require(anchor_doc.get("source_sha256") == {"rallies.csv": rh, "match.json": mh}, "anchor source hash mismatch")
    rallies_by_set = read_rallies(rb)
    anchors = load_anchors(anchor_doc, rallies_by_set)
    elig = match.get("analytical_eligibility")
    require(isinstance(elig, dict) and all(type(elig.get(k)) is bool for k in
            ("score_flow", "season_rate_aggregation", "technical_observations")), "invalid analytical_eligibility")
    require(elig["score_flow"], "score flow not eligible")
    require(str(match.get("match_id")) == anchor_doc["match_id"], "anchors match_id does not match the match JSON")
    official_scores = match.get("inputs", {}).get("official_set_scores")
    require(isinstance(official_scores, list) and official_scores and
            all(isinstance(x, list) and len(x) == 2 and all(type(n) is int and n >= 0 for n in x)
                for x in official_scores), "official scores missing")
    if "observed_set_scores" in match:
        scores = match["observed_set_scores"]
        require(scores == match["inputs"].get("observed_set_scores") and
                isinstance(scores, list) and len(scores) == len(official_scores) and
                all(isinstance(x, list) and len(x) == 2 and all(type(n) is int and n >= 0 for n in x)
                    for x in scores), "observed chronology mismatch")
        official_scores = scores
    official_total = sum(map(sum, official_scores))
    require(official_total == match.get("expected_rallies") and
            sum(map(len, rallies_by_set.values())) == match.get("logged_rallies"), "source rally counts mismatch")
    for s, rows in rallies_by_set.items():
        require(1 <= s <= len(official_scores) and all(
                r["after"][0] <= official_scores[s-1][0] and r["after"][1] <= official_scores[s-1][1]
                for r in rows), "rally outside official score")
    rates_allowed = (elig["season_rate_aggregation"]
                     and match.get("effective_rate_eligibility", True) is True
                     and match.get("reconciliation", {}).get("state", "verified") == "verified")
    technical = rates_allowed and elig["technical_observations"]

    sets_out, per_set = {}, {}
    totals = {lab: empty_counts() for lab in LABELS}
    for s in range(1, len(official_scores)+1):
        rows = rallies_by_set.get(s, [])
        derived = derive_set(rows, anchors.get(s))
        sets_out[str(s)] = set_report(rows, anchors.get(s), derived, sum(official_scores[s-1]), rates_allowed)
        counts = {lab: empty_counts() for lab in LABELS}
        if rates_allowed:
            for r in rows:
                n = r["rally"]
                add_counts(counts, r, derived["serving"][n], derived["rotation"][n], derived["status"][n], technical)
        per_set[str(s)] = {lab: {k: v if technical or not k.startswith(("serve_reviewed","serve_outcome","serve_aces","serve_errors","serve_classified")) else None for k,v in c.items()} for lab,c in counts.items()} if rates_allowed and not derived["conflicts"] else None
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
        for k in ("serve_reviewed", "serve_outcome_classified", "serve_aces", "serve_errors",
                  "serve_classified_high", "serve_classified_medium"):
            entry[k] = c[k] if technical else None
        per_rotation[lab] = entry if rates_allowed else None

    if bind:
        Path(anchors_path).write_bytes(ab)
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "observed rotation sample; analyst acceptance for publication",
        "anchor_provenance": anchor_doc["sets"],
        "coverage": {"official_rallies": official_total, "logged_rallies": sum(map(len, rallies_by_set.values())),
                     "known_rotation": sum(x["coverage"]["known"] for x in sets_out.values()),
                     "eligible_rallies": sum(x["coverage"]["eligible"] for x in sets_out.values()) if rates_allowed else None},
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
        "inputs": {"anchors_sha256": ah, "match_json_sha256": mh, "rallies_sha256": rh},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rallies", required=True, type=Path)
    ap.add_argument("--anchors", required=True, type=Path)
    ap.add_argument("--match-json", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--bind", action="store_true", help="bind anchors to current source if rally mapping is unchanged")
    args = ap.parse_args(argv)
    result = build(args.rallies, args.anchors, args.match_json, bind=args.bind)
    require(not args.out.is_symlink() and all(
            args.out.resolve() != p.resolve() and not (args.out.exists() and args.out.samefile(p))
            for p in (args.rallies, args.anchors, args.match_json)), "output aliases input")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.out.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False) + "\n")
            f.close()
            os.replace(tmp, args.out)
        finally:
            tmp.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
