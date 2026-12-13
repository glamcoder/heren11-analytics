"""Validate finalized team-level video evidence and produce deterministic analytics.
Run from repository root. No video, network, or external dependencies.
--check validates one local match directory without publishing or writing files.
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

TEAM = "Spaarnestad HS 11"
VERSION = "1.2"
SUPPORTED_VERSIONS = {"1.0", "1.1", "1.2"}
RATE_KEYS = ("sideout","breakpoint","late","close_late","next_sideout_after_lost_serve")
FIELDS = ("set", "rally", "video_id", "t_serve", "t_end", "score_us_before",
          "score_them_before", "score_us_after", "score_them_after", "serving",
          "serving_source", "winner", "outcome", "actor", "score_confidence",
          "outcome_confidence", "timing_confidence", "visibility")
FIELDS_V1 = FIELDS
FIELDS_V11 = FIELDS_V1 + ("review_status", "t_score_change", "phase", "phase_confidence")
# FIELDS retains the legacy header for callers; new writers use FIELDS_V11.
REVIEW_STATES = {"reviewed", "not_reviewed", "unknown"}
PHASES = {"serve", "reception", "first_attack", "transition", "unknown"}
EARNED = {"ace", "kill", "block"}
ERRORS = {"serve_error", "reception_error", "attack_error", "ball_handling",
          "net_fault", "line_fault", "rotation_fault", "other_error"}
SIDES = {"us", "them"}
CONF = {"high", "medium", "low", "unknown"}
TZ = ZoneInfo("Europe/Amsterdam")

DECISION_KEYS = {"kind", "overlay_sha256", "rallies_sha256", "official_set_scores", "decision", "reason"}
DECISIONS = {"restrict_rates", "retain_eligibility"}
CHRONOLOGY_KEYS = {"set_scores", "overlay_sha256", "rallies_sha256", "reason"}
HEX64 = re.compile(r"[0-9a-f]{64}")

class ExportError(ValueError):
    """Validation failure whose message is a fixed string of ours, safe to publish."""

def require(ok, message):
    if not ok:
        raise ExportError(message)

def valid_scores(x):
    return (isinstance(x, list) and 0 < len(x) <= 5 and
            all(isinstance(s, list) and len(s) == 2 and all(type(v) is int and 0 <= v <= 99 for v in s) for s in x))

def valid_hex(x):
    return isinstance(x, str) and HEX64.fullmatch(x) is not None

def official_id(m):
    try:
        return m["url"].rstrip("/").split("/")[-1]
    except (KeyError, TypeError, AttributeError):
        return None

def record_sha(m):
    return hashlib.sha256(json.dumps(m, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()

class ReconcileError(ValueError):
    """Export is internally valid but current sources no longer match the approved baseline."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def timestamp(value):
    t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(t.tzinfo is not None, "Timestamp needs timezone")
    return t

def rate(n, d):
    return {"won": n, "attempts": d, "rate": round(n/d, 4) if d else None}

def official_match(data, match_id):
    hits = [m for m in data["results"] if official_id(m) == match_id]
    require(len(hits) == 1, "Expected exactly one official completed match")
    m = hits[0]
    require(TEAM in (m["home"], m["away"]), "Not an HS11 match")
    home = m["home"] == TEAM
    scores = [list(s if home else s[::-1]) for s in m["set_scores"]]
    require(len(scores) == m["home_sets"] + m["away_sets"], "Official set count inconsistent")
    for i, (u, t) in enumerate(scores, 1):
        target = 15 if i == 5 else 25
        require(max(u,t) >= target and abs(u-t) >= 2 and
                (max(u,t) == target or abs(u-t) == 2), "Invalid official set score")
    require(sum(u > t for u,t in scores) == m["home_sets" if home else "away_sets"], "Official winner count inconsistent")
    return m, home, scores

def normalize_overlay(game, home, official):
    """Overlay set scores in team-first order; drop trailing [0,0] sets beyond the official count."""
    raw = game["sets"]
    require(isinstance(raw, list) and len(raw) <= 10, "Overlay malformed")
    for x in raw:
        sc = x["score"]
        require(isinstance(sc, list) and len(sc) == 2 and all(type(v) is int and 0 <= v <= 99 for v in sc), "Overlay malformed")
    sets = [list(x["score"] if home else x["score"][::-1]) for x in raw]
    dropped = 0
    while len(sets) > len(official) and sets[-1] == [0, 0]:
        sets.pop()
        dropped += 1
    return sets, ([f"placeholder_sets_ignored: {dropped}"] if dropped else [])

def restrict_rates_view(result):
    """Move rate fields into observed_subset_rates, as for restricted matches."""
    result["observed_subset_rates"] = {k: result[k] for k in RATE_KEYS}
    for k in RATE_KEYS:
        result[k] = None
    for set_result in result["sets"]:
        set_result["observed_subset_rates"] = {k: set_result.pop(k) for k in RATE_KEYS}
        set_result["rate_scope"] = "restricted_sample"

def validate_decisions(meta):
    decisions = meta.get("reconciliation_decisions", [])
    require(isinstance(decisions, list), "Invalid reconciliation decisions")
    seen = set()
    for d in decisions:
        require(isinstance(d, dict) and set(d) == DECISION_KEYS, "Invalid reconciliation decision fields")
        require(d["kind"] == "overlay_conflict", "Unknown reconciliation decision kind")
        require(d["decision"] in DECISIONS, "Unknown reconciliation decision")
        require(valid_hex(d["overlay_sha256"]) and valid_hex(d["rallies_sha256"]), "Invalid decision hash")
        require(valid_scores(d["official_set_scores"]), "Invalid decision official scores")
        require(isinstance(d["reason"], str) and 0 < len(d["reason"].strip()) <= 500, "Decision requires a concise reason")
        require(d["overlay_sha256"] not in seen, "Duplicate reconciliation decision")
        seen.add(d["overlay_sha256"])
    return decisions

def chronological_scores(meta, official, overlay_hash):
    """Use a separately reviewed video chronology, never an automatic overlay override."""
    if "observed_chronology" not in meta:
        return official
    d = meta["observed_chronology"]
    require(isinstance(d, dict) and set(d) == CHRONOLOGY_KEYS, "Invalid observed chronology fields")
    scores = d["set_scores"]
    require(valid_scores(scores) and len(scores) == len(official), "Invalid chronological set scores")
    require(scores != official, "Redundant observed chronology")
    require([sum(u > t for u, t in scores), sum(u < t for u, t in scores)] ==
            [sum(u > t for u, t in official), sum(u < t for u, t in official)],
            "Chronological match winner/count differs from official result")
    require(all(max(u,t) >= (15 if i == 5 else 25) and abs(u-t) >= 2 and
                (max(u,t) == (15 if i == 5 else 25) or abs(u-t) == 2)
                for i,(u,t) in enumerate(scores,1)), "Invalid chronological final score")
    require(isinstance(d["reason"], str) and 0 < len(d["reason"].strip()) <= 500,
            "Observed chronology requires a concise review reason")
    require(valid_hex(d["rallies_sha256"]) and
            (d["overlay_sha256"] is None or valid_hex(d["overlay_sha256"])),
            "Invalid observed chronology hash")
    if d["rallies_sha256"] != meta["sha256"]["rallies.csv"] or d["overlay_sha256"] != overlay_hash:
        raise ReconcileError("decision_stale", "Observed chronology source changed; pending review")
    return scores

def finite_time(s):
    if s == "":
        return None
    v = float(s)
    require(math.isfinite(v) and v >= 0, "Invalid video time")
    return v

def validate_match(folder, data, overlay_dir, public=False):
    return _validate(folder, data, overlay_dir, public)[0]

def _validate(folder, data, overlay_dir, public=False):
    """Return (result, reasons, decision_applied). Raises ReconcileError for source drift."""
    manifest_bytes = (folder/"manifest.json").read_bytes()
    meta = json.loads(manifest_bytes.decode("utf-8"))
    source_version = meta["schema_version"]
    require(source_version in SUPPORTED_VERSIONS, "Unsupported schema version")
    require("observed_chronology" not in meta or source_version == "1.2", "Observed chronology requires schema 1.2")
    review_notes = meta.get("review_notes", {})
    require(isinstance(review_notes, dict), "Invalid review notes")
    mid = meta["nevobo_match_id"]
    require(isinstance(mid, str) and re.fullmatch(r"\d+", mid), "Invalid match ID")
    require(re.fullmatch(r"\d{4}-\d{2}", meta["season"]), "Invalid season")
    require(meta["status"] == "finalized", "Not finalized")
    require(isinstance(meta["approved_for_publication"], bool), "Invalid publication flag")
    require(not public or meta["approved_for_publication"], "Not approved for public aggregation")
    if public:
        require(folder.name == mid and folder.parent.name == meta["season"], "Folder identity mismatch")
    decisions = validate_decisions(meta)
    try:
        m, home, official = official_match(data, mid)
        require(valid_scores(official), "Official scores malformed")
        require(all(isinstance(m.get(k), str) for k in ("date", "home", "away", "url")), "Official record malformed")
        timestamp(m["date"])
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        raise ReconcileError("official_missing", "Official match missing or malformed")
    local_date = timestamp(m["date"]).astimezone(TZ).date()
    require(meta["match_date"] == local_date.isoformat(), "Match date mismatch")
    season_start = local_date.year if local_date.month >= 7 else local_date.year - 1
    require(meta["season"] == f"{season_start}-{(season_start+1)%100:02d}", "Season mismatch")
    require(timestamp(meta["available_at"]) >= timestamp(m["date"]), "Availability predates match")
    require(meta["team"] == TEAM and meta["opponent"] == m["away" if home else "home"], "Team identity mismatch")
    if meta["official_set_scores"] != official:
        raise ReconcileError("official_changed", "Manifest scores differ from Nevobo")
    require(set(meta["sha256"]) == {"rallies.csv", "observations.json"}, "Required source hashes missing")
    blobs = {name: (folder/name).read_bytes() for name in meta["sha256"]}
    for name, sha in meta["sha256"].items():
        require(hashlib.sha256(blobs[name]).hexdigest() == sha, f"Source hash mismatch: {name}")
    segments = {}
    for seg in meta["videos"]:
        vid = seg["video_id"]
        require(re.fullmatch(r"[a-zA-Z0-9_-]+", vid) and vid not in segments, "Invalid/duplicate video ID")
        length = seg["duration_seconds"]
        require(type(length) in (float,int) and math.isfinite(length) and length > 0, "Invalid video duration")
        segments[vid] = length
    require(segments, "No video segments")
    warnings = []
    overlay_id = meta.get("overlay_game_id")
    overlay_status = "not_linked"
    overlay_hash = None; overlay_notes = []; conflict = False
    if overlay_id is not None:
        require(type(overlay_id) is int and overlay_id > 0, "Invalid overlay ID")
        path = overlay_dir/f"game-{overlay_id}.json"
        if not path.exists():
            raise ReconcileError("overlay_missing", "Linked overlay log missing")
        overlay_bytes = path.read_bytes()
        overlay_hash = hashlib.sha256(overlay_bytes).hexdigest()
        g = json.loads(overlay_bytes.decode("utf-8"))
        ghome, gguest = g["home"]["name"], g["guest"]["name"]
        if not (g["id"] == overlay_id and (ghome, gguest) == (m["home"], m["away"]) and
                timestamp(g["start"]).astimezone(TZ).date() == local_date):
            raise ReconcileError("overlay_identity_mismatch", "Overlay identity mismatch")
        try:
            gs, overlay_notes = normalize_overlay(g, home, official)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ReconcileError("overlay_malformed", "Overlay malformed")
        conflict = gs != official
        overlay_status = "score_conflict" if conflict else "scores_agree"
        if conflict:
            warnings.append("Overlay set scores disagree; official Nevobo scores retained")
        if any(s.get("events") for s in g["sets"]):
            warnings.append("Overlay events exist; v1 does not merge them into video timelines")
    scores = chronological_scores(meta, official, overlay_hash)
    chronology = scores != official
    expected = sum(map(sum, scores))
    if chronology:
        warnings.append("Reviewed chronological video scores differ from official Nevobo scores; official league result unchanged")
    rows = []
    with io.StringIO(blobs["rallies.csv"].decode("utf-8"), newline="") as f:
        reader = csv.DictReader(f, strict=True)
        require(tuple(reader.fieldnames or []) == (FIELDS_V1 if source_version == "1.0" else FIELDS_V11), "Unexpected CSV header")
        seen = set()
        for r in reader:
            require(None not in r and all(v is not None for v in r.values()), f"Malformed CSV row {reader.line_num}")
            s, n = int(r["set"]), int(r["rally"])
            require(1 <= s <= len(scores) and 1 <= n <= sum(scores[s-1]), "Invalid rally identity")
            require((s,n) not in seen, "Duplicate rally")
            seen.add((s,n))
            u,t,v,w = (int(r[k]) for k in ("score_us_before","score_them_before","score_us_after","score_them_after"))
            require(min(u,t,v,w) >= 0 and u+t == n-1 and v+w == n, "Score/absolute rally index mismatch")
            winner = r["winner"]
            require(winner in SIDES and (v-u,w-t) == ((1,0) if winner == "us" else (0,1)), "Invalid score transition")
            require(v <= scores[s-1][0] and w <= scores[s-1][1], "Score exceeds analytical final score")
            target = 15 if s == 5 else 25
            require(not (max(u,t) >= target and abs(u-t) >= 2), "Rally follows terminal set score")
            require(r["score_confidence"] in {"high","medium"}, "Uncertain score; retain locally, not in finalized log")
            require(r["serving"] in SIDES|{"unknown"}, "Invalid serving team")
            require(r["serving_source"] in {"observed","inferred","unknown"}, "Invalid serving source")
            require((r["serving"]=="unknown") == (r["serving_source"]=="unknown"), "Serving/source mismatch")
            outcome, actor = r["outcome"], r["actor"]
            require(outcome in EARNED|ERRORS|{"unknown"}, "Invalid outcome")
            require(r["outcome_confidence"] in CONF and r["timing_confidence"] in CONF, "Invalid confidence")
            require((outcome=="unknown") == (actor=="unknown"), "Outcome/actor mismatch")
            if outcome != "unknown":
                require(actor in SIDES and ((actor==winner) == (outcome in EARNED)), "Actor/winner mismatch")
                require(r["outcome_confidence"] != "unknown", "Classified outcome requires confidence")
            require(r["visibility"] in {"full","partial","score_only"}, "Invalid visibility")
            require(r["visibility"]!="score_only" or outcome=="unknown", "Cannot classify unseen action")
            require(r["video_id"] in segments, "Unknown video ID")
            a,b = finite_time(r["t_serve"]),finite_time(r["t_end"])
            require(all(x is None or x <= segments[r["video_id"]] for x in (a,b)), "Timestamp beyond video")
            require(a is None or b is None or a <= b, "Reversed timestamps")
            if source_version != "1.0":
                review = r["review_status"]
                phase = r["phase"]
                phase_conf = r["phase_confidence"]
                score_change = finite_time(r["t_score_change"])
                require(review in REVIEW_STATES, "Invalid review status")
                require(phase in PHASES and phase_conf in CONF, "Invalid rally phase")
                require((phase == "unknown") == (phase_conf == "unknown"), "Phase/confidence mismatch")
                require(review == "reviewed" or (phase == "unknown" and outcome == "unknown"), "Unreviewed action cannot be classified")
                require(r["visibility"] != "score_only" or phase == "unknown", "Unseen action cannot have a phase")
                require(score_change is None or score_change <= segments[r["video_id"]], "Score-change timestamp beyond video")
            else:
                # The Croonenburg v1 manifest explicitly documents this convention.
                # Without it, visibility alone cannot establish review scope.
                convention = review_notes.get("visibility_convention", "")
                explicit = isinstance(convention, str) and "not reviewed" in convention and "score_only" in convention and "full" in convention and "partial" in convention
                review = ("not_reviewed" if r["visibility"] == "score_only" else "reviewed") if explicit else ("reviewed" if outcome != "unknown" else "unknown")
                phase, phase_conf, score_change = "unknown", "unknown", None
            rows.append(dict(r, set=s,rally=n,before=[u,t],after=[v,w],start=a,end=b,
                             review_status=review,phase=phase,phase_confidence=phase_conf,score_change=score_change))
    require(rows, "No observed rallies")
    require([(r["set"],r["rally"]) for r in rows] == sorted(seen), "Rallies must be sorted")
    review_counts = Counter(r["review_status"] for r in rows)
    reviewed_classified = sum(r["review_status"] == "reviewed" and r["outcome"] != "unknown" for r in rows)
    for key, actual in (("reviewed_rallies", review_counts["reviewed"]), ("not_reviewed", review_counts["not_reviewed"]),
                        ("reviewed_classified", reviewed_classified), ("reviewed_unclassified", review_counts["reviewed"]-reviewed_classified)):
        if key in review_notes:
            require(type(review_notes[key]) is int and review_notes[key] == actual, "Review notes count mismatch: "+key)
    declaration = meta.get("analytical_eligibility")
    if declaration is None:
        require(source_version != "1.2", "v1.2 requires analytical eligibility")
        eligibility = {"score_flow":True,"season_rate_aggregation":True,
                       "technical_observations":bool(review_counts["reviewed"]),
                       "reason":"Legacy contract; observed rates only, subject to coverage limitations"}
        eligibility_source = "legacy_default"
    else:
        require(isinstance(declaration, dict) and set(declaration)=={"score_flow","season_rate_aggregation","technical_observations","reason"}, "Invalid analytical eligibility fields")
        require(all(type(declaration[k]) is bool for k in ("score_flow","season_rate_aggregation","technical_observations")), "Eligibility flags must be booleans")
        require(declaration["score_flow"], "Accepted dataset must contain usable score-flow evidence")
        require(isinstance(declaration["reason"], str) and 0 < len(declaration["reason"].strip()) <= 500, "Eligibility requires a concise reason")
        require(not declaration["technical_observations"] or review_counts["reviewed"] > 0, "Technical eligibility requires reviewed rallies")
        eligibility = dict(declaration)
        eligibility_source = "manifest"
    reasons = []; decision_applied = None
    if any(d["overlay_sha256"] != overlay_hash for d in decisions):
        # The overlay changed since a decision was reviewed: a human must update or remove it.
        reasons.append("decision_stale")
        warnings.append("Reconciliation decision refers to an overlay snapshot that has changed; pending review")
    if chronology:
        # A chronological exception covers the exact linked overlay snapshot, even
        # where video also differs from that overlay. It never changes eligibility.
        decision_applied = {"decision": "observed_chronology", "overlay_sha256": overlay_hash,
                            "reason_sha256": hashlib.sha256(meta["observed_chronology"]["reason"].strip().encode("utf-8")).hexdigest()}
    elif conflict:
        if not eligibility["season_rate_aggregation"]:
            # The manifest already restricts rates, so the conflict is covered.
            eligibility["reason"] += "; unresolved overlay/official set-score conflict"
        else:
            hit = next((d for d in decisions if d["overlay_sha256"] == overlay_hash and
                        d["rallies_sha256"] == meta["sha256"]["rallies.csv"] and d["official_set_scores"] == official), None)
            if hit is None:
                warnings.append("Uncovered overlay/official set-score conflict; pending review")
                reasons.append("overlay_conflict")
            else:
                # The reviewer's reason stays in the manifest; outputs carry only its hash.
                decision_applied = {"decision": hit["decision"], "overlay_sha256": hit["overlay_sha256"],
                                    "reason_sha256": hashlib.sha256(hit["reason"].strip().encode("utf-8")).hexdigest()}
                if hit["decision"] == "restrict_rates":
                    eligibility["season_rate_aggregation"] = False
                    eligibility["reason"] += "; overlay conflict restricted by review decision"
                    warnings.append("Overlay conflict: rates restricted by review decision")
                else:
                    warnings.append("Overlay conflict: eligibility retained by review decision")
    rate_scope = ("restricted_sample" if not eligibility["season_rate_aggregation"] else
                  "full_match" if len(rows)==expected and all(r["serving"] in SIDES for r in rows) else "observed_sample")
    observations = json.loads(blobs["observations.json"].decode("utf-8"))
    require(isinstance(observations,list), "Observations must be a list")
    by_key = {(r["set"],r["rally"]):r for r in rows}
    obs_ids = set()
    for ob in observations:
        require(set(ob)=={"id","category","finding","confidence","evidence","recommendation"}, "Unexpected observation fields")
        require(isinstance(ob["id"],str) and ob["id"] and ob["id"] not in obs_ids, "Duplicate/invalid observation ID")
        obs_ids.add(ob["id"])
        require(ob["confidence"] in {"low","medium","high"}, "Invalid observation confidence")
        require(all(isinstance(ob[k],str) and ob[k].strip() for k in ("category","finding","recommendation")), "Missing observation text")
        require(isinstance(ob["evidence"],list) and ob["evidence"], "Observation lacks evidence")
        for ev in ob["evidence"]:
            require(set(ev)=={"set","rally"}, "Evidence must reference rally identity only")
            require((ev["set"],ev["rally"]) in by_key, "Observation points to missing rally")
    sets=[]
    for s, final in enumerate(scores,1):
        rs=[r for r in rows if r["set"]==s]
        gap_ranges=[]; missing=0; last=0; prev=None; run=0; longest=Counter()
        so=Counter(); bp=Counter(); late=Counter(); close=Counter(); outcomes=Counter(); conf=Counter()
        lead_changes=0; last_lead=0; stop_run=Counter(); durations=[]
        phases=Counter(); phase_confidence=Counter(); review_scope=Counter(); score_updates=0; last_updates={}
        largest_lead=0; largest_deficit=0
        for r in rs:
            n=r["rally"]; contiguous=prev is not None and n==last+1
            if n>last+1:
                gap_ranges.append([last+1,n-1]); missing+=n-last-1
            if prev:
                require(all(x<=y for x,y in zip(prev["after"],r["before"])), "Score goes backwards across gap")
            if r["serving_source"]=="inferred":
                require(contiguous and r["serving"]==prev["winner"], "Cannot infer serving across a gap or at set start")
            if contiguous:
                require(prev["after"]==r["before"], "Discontinuous score without gap")
                require(r["serving"] in {prev["winner"],"unknown"}, "Serve order mismatch")
            if prev and prev["video_id"]==r["video_id"] and prev["end"] is not None and r["start"] is not None:
                require(prev["end"] <= r["start"], "Overlapping rally timestamps")
            if not contiguous:
                run=0
                last_lead=0
            run=run+1 if contiguous and r["winner"]==prev["winner"] else 1
            longest[r["winner"]]=max(longest[r["winner"]],run)
            lead=(r["after"][0]>r["after"][1])-(r["after"][0]<r["after"][1])
            before_lead=(r["before"][0]>r["before"][1])-(r["before"][0]<r["before"][1])
            if not last_lead: last_lead=before_lead
            if lead and last_lead and lead!=last_lead: lead_changes+=1
            if lead: last_lead=lead
            if r["serving"]=="them": so[r["winner"]]+=1
            if r["serving"]=="us": bp[r["winner"]]+=1
            if contiguous and prev["serving"]=="us" and prev["winner"]=="them" and r["serving"]=="them":
                stop_run[r["winner"]]+=1
            if max(r["before"]) >= (10 if s==5 else 20):
                late[r["winner"]]+=1
                if abs(r["before"][0]-r["before"][1])<=2: close[r["winner"]]+=1
            outcomes[f'{r["winner"]}:{r["outcome"]}']+=1
            conf[r["outcome_confidence"]]+=1
            if r["start"] is not None and r["end"] is not None and r["visibility"]=="full" and r["timing_confidence"] in {"high","medium"}:
                durations.append(round(r["end"]-r["start"],3))
            review_scope[r["review_status"]]+=1
            phases[f'{r["winner"]}:{r["phase"]}']+=1
            phase_confidence[r["phase_confidence"]]+=1
            if r["score_change"] is not None:
                vid=r["video_id"]
                require(vid not in last_updates or r["score_change"] >= last_updates[vid], "Score-change timestamps reversed within set/video")
                last_updates[vid]=r["score_change"]
                score_updates+=1
            largest_lead=max(largest_lead,r["before"][0]-r["before"][1],r["after"][0]-r["after"][1])
            largest_deficit=max(largest_deficit,r["before"][1]-r["before"][0],r["after"][1]-r["after"][0])
            prev=r; last=n
        if last<sum(final): gap_ranges.append([last+1,sum(final)]); missing+=sum(final)-last
        require(missing+len(rs)==sum(final), "Coverage arithmetic mismatch")
        if rs and last==sum(final): require(rs[-1]["after"]==final, "Final score mismatch")
        def counter_rate(c): return rate(c["us"],sum(c.values()))
        sets.append({"set":s,"official_score":official[s-1],"logged_rallies":len(rs),"missing_rallies":missing,
                     "gaps":gap_ranges,"sideout":counter_rate(so),"breakpoint":counter_rate(bp),
                     "late":counter_rate(late),"close_late":counter_rate(close),"next_sideout_after_lost_serve":counter_rate(stop_run),
                     "longest_observed_runs":{"us":longest["us"],"them":longest["them"]},
                     "observed_lead_changes":lead_changes,"largest_observed_lead":largest_lead,"largest_observed_deficit":largest_deficit,
                     "review_scope":dict(review_scope),"score_update_timestamps":score_updates,
                     "rally_phases":dict(phases),"phase_confidence":dict(phase_confidence),
                     "outcomes":dict(outcomes),"outcome_confidence":dict(conf),
                     "duration_sample":{"count":len(durations),"sum_seconds":round(sum(durations),3)},
                     "score_timeline":[{"rally":r["rally"],"before":r["before"],"after":r["after"],
                                        "video_id":r["video_id"],"t_serve":r["start"],"t_end":r["end"],
                                        "serving":r["serving"],"serving_source":r["serving_source"],
                                        "winner":r["winner"],"outcome":r["outcome"],"actor":r["actor"],
                                        "score_confidence":r["score_confidence"],"outcome_confidence":r["outcome_confidence"],
                                        "timing_confidence":r["timing_confidence"],"visibility":r["visibility"],
                                        "review_status":r["review_status"],"t_score_change":r["score_change"],
                                        "phase":r["phase"],"phase_confidence":r["phase_confidence"]} for r in rs]})
    if chronology:
        for entry, score in zip(sets, scores):
            entry["observed_score"] = score
    result={"schema_version":VERSION,"source_schema_version":source_version,"match_id":mid,
            "analytical_eligibility":eligibility,"eligibility_source":eligibility_source,"rate_scope":rate_scope,"season":meta["season"],"match_date":meta["match_date"],
            "available_at":meta["available_at"],"opponent":meta["opponent"],"home":home,
            "official_url":m["url"],"overlay_game_id":overlay_id,"overlay_status":overlay_status,
            "official_result":[sum(u>t for u,t in official),sum(u<t for u,t in official)],
            "official_set_scores":official,"expected_rallies":expected,"logged_rallies":len(rows),
            "coverage":rate(len(rows),expected),"missing_rallies":expected-len(rows),
            "classified_outcomes":rate(sum(r["outcome"]!="unknown" for r in rows),len(rows)),
            "serving_known":rate(sum(r["serving"] in SIDES for r in rows),len(rows)),
            "serving_observed":rate(sum(r["serving_source"]=="observed" for r in rows),len(rows)),
            "partial_or_score_only":sum(r["visibility"]!="full" for r in rows),
            "visibility_counts":dict(Counter(r["visibility"] for r in rows)),
            "technical_review":{"reviewed":review_counts["reviewed"],"not_reviewed":review_counts["not_reviewed"],
                                "unknown":review_counts["unknown"],"classified":reviewed_classified,
                                "unclassified":review_counts["reviewed"]-reviewed_classified,"logged":len(rows)},
            "phase_classified":rate(sum(r["phase"]!="unknown" for r in rows),len(rows)),
            "score_timestamp_coverage":rate(sum(r["score_change"] is not None for r in rows),len(rows)),
            "sets":sets,"observations":observations,"warnings":warnings,
            "inputs":{"official_set_scores":official,"official_record_sha256":record_sha(m),"overlay_sha256":overlay_hash,"overlay_notes":overlay_notes},
            "source_sha256":dict(meta["sha256"], **{"manifest.json":hashlib.sha256(manifest_bytes).hexdigest()})}
    if chronology:
        result["observed_set_scores"] = scores
        result["inputs"]["observed_set_scores"] = scores
        result["inputs"]["chronology_review"] = decision_applied
    summary = summarize([result])
    result.update(summary)
    if not eligibility["season_rate_aggregation"]:
        restrict_rates_view(result)
    else:
        for set_result in sets:
            set_result["rate_scope"] = ("full_set" if not set_result["missing_rallies"] and
                                         sum(set_result[k]["attempts"] for k in ("sideout","breakpoint"))==set_result["logged_rallies"]
                                         else "observed_sample")
    return result, reasons, decision_applied

def summarize(matches):
    sets=[s for m in matches for s in m["sets"]]
    out={}
    for k in RATE_KEYS:
        out[k]=rate(sum(s[k]["won"] for s in sets),sum(s[k]["attempts"] for s in sets))
    counts=Counter(); confidence=Counter(); phases=Counter(); phase_conf=Counter(); review=Counter()
    for s in sets:
        counts.update(s["outcomes"]); confidence.update(s["outcome_confidence"])
        phases.update(s["rally_phases"]); phase_conf.update(s["phase_confidence"]); review.update(s["review_scope"])
    out.update(outcomes=dict(counts),outcome_confidence=dict(confidence),rally_phases=dict(phases),
               phase_confidence=dict(phase_conf),review_scope=dict(review),
               score_update_timestamps=sum(s["score_update_timestamps"] for s in sets))
    return out

def season_summary(matches):
    eligible = [m for m in matches if m["analytical_eligibility"]["season_rate_aggregation"]]
    result = summarize(eligible)
    result["contributing_match_ids"] = [m["match_id"] for m in eligible]
    result["excluded_match_ids"] = [m["match_id"] for m in matches if not m["analytical_eligibility"]["season_rate_aggregation"]]
    result["contributing_coverage"] = rate(sum(m["logged_rallies"] for m in eligible),
                                           sum(m["expected_rallies"] for m in eligible))
    return result

def write(path, data):
    raw=json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+"\n"
    if path.exists() and path.read_text(encoding="utf-8")==raw: return
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(raw,encoding="utf-8")
    tmp.replace(path)

def describe_inputs(meta, data, overlay_dir):
    """Best-effort, shape-validated view of current sources for a match; never raises.

    Only values that pass strict validation are emitted; anything else becomes null plus a fixed flag.
    """
    info = {"approved_official_set_scores": None, "current_official_set_scores": None, "official_record_sha256": None,
            "overlay_game_id": None, "overlay_sha256": None, "overlay_set_scores_normalized": None,
            "overlay_notes": [], "input_flags": []}
    flags = set()
    meta = meta if isinstance(meta, dict) else {}
    approved = meta.get("official_set_scores")
    if valid_scores(approved): info["approved_official_set_scores"] = approved
    else: flags.add("approved_scores_malformed")
    gid = meta.get("overlay_game_id")
    if type(gid) is int and 0 < gid < 10**9: info["overlay_game_id"] = gid
    elif gid is not None: flags.add("overlay_id_malformed")
    official = home = None
    try:
        row, home, official = official_match(data, meta.get("nevobo_match_id"))
        require(valid_scores(official), "Official scores malformed")
        info["current_official_set_scores"] = official
        info["official_record_sha256"] = record_sha(row)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        official = None; flags.add("official_unavailable")
    if info["overlay_game_id"] is not None:
        path = overlay_dir/f"game-{info['overlay_game_id']}.json"
        try:
            if path.exists():
                raw = path.read_bytes()
                info["overlay_sha256"] = hashlib.sha256(raw).hexdigest()
                if official is not None:
                    sets, notes = normalize_overlay(json.loads(raw.decode("utf-8")), home, official)
                    if valid_scores(sets):
                        info["overlay_set_scores_normalized"] = sets
                        info["overlay_notes"] = notes
                    else:
                        flags.add("overlay_malformed")
        except (ValueError, KeyError, TypeError, OSError, AttributeError, IndexError):
            flags.add("overlay_malformed")
    info["input_flags"] = sorted(flags)
    return info

def official_rows(data):
    """HS11 rows of the feed that can be listed, plus a count of rows that could not be read."""
    rows = []; bad = 0
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        return rows, 1
    for m in results:
        try:
            if TEAM not in (m["home"], m["away"]): continue
            mid = official_id(m)
            require(isinstance(mid, str) and mid and isinstance(m["date"], str), "malformed")
            timestamp(m["date"])
            opponent = m["away"] if m["home"] == TEAM else m["home"]
            require(isinstance(opponent, str) and valid_scores(m["set_scores"]), "malformed")
            rows.append({"match_id": mid, "date": m["date"], "opponent": opponent})
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            bad += 1
    return rows, bad

def write_player_products(root, out, valid, *, bind_match=None):
    """Regenerate optional independent individual/rotation data from accepted evidence.

    Invalid/missing sidecars affect only their match, never team analytics or
    other matches. Existing archived editions are untouched.
    """
    from player_analytics import calculate_evidence

    dest = out / "player-analysis"
    written = set()
    for match in valid:
        mid, season = match["match_id"], match["season"]
        evidence = root.parent / "player-evidence" / season / mid
        if not evidence.is_dir():
            continue
        try:
            product = calculate_evidence(root / season / mid, out / "matches" / (mid + ".json"),
                                         evidence, bind=mid == bind_match)
        except (ValueError, KeyError, TypeError, OSError, AttributeError, IndexError, OverflowError) as exc:
            # Never include raw evidence or exception text in public logs.
            print(f"PLAYER_ANALYTICS_UNAVAILABLE {mid}: {type(exc).__name__}", file=sys.stderr)
            continue
        write(dest / (mid + ".json"), product)
        written.add(mid)
    if dest.exists():
        for path in dest.glob("*.json"):
            if path.stem not in written:
                path.unlink()
    if bind_match is not None and bind_match not in written:
        print(f"PLAYER_ANALYTICS_UNAVAILABLE {bind_match}: no validated player product", file=sys.stderr)
        return False
    return True


def build(root, out, data, overlay, *, bind_match=None):
    dest=out/"matches"; qdest=out/"quarantine"
    # Read all previous outputs before writing anything: they are the last-known-good evidence.
    prev_bytes={p.stem:p.read_bytes() for p in dest.glob("*.json")} if dest.exists() else {}
    prev_quarantine={}
    blocked=set()
    for p in (sorted(qdest.glob("*.json")) if qdest.exists() else []):
        if p.name.endswith(".unreadable.json"): continue
        try:
            q=read_json(p)
            require(isinstance(q,dict) and "last_known_good" in q and "last_known_good_sha256" in q,"Bad quarantine file")
            prev_quarantine[p.stem]=q
        except (ValueError, OSError):
            # Keep the unreadable bytes aside; if that is impossible, nothing may be deleted for this match.
            aside=qdest/(p.stem+".unreadable.json")
            if aside.exists(): blocked.add(p.stem)
            else: p.rename(aside)
    rejected=[]; records={}
    for f in sorted(root.glob("*/*/manifest.json")):
        rel=f.parent.relative_to(root).as_posix()
        mid=f.parent.name
        try:
            meta=read_json(f)
            if not isinstance(meta,dict): meta={}
        except (ValueError, OSError):
            meta={}
        if isinstance(meta.get("nevobo_match_id"),str) and re.fullmatch(r"\d{1,12}",meta["nevobo_match_id"]): mid=meta["nevobo_match_id"]
        rec=dict(describe_inputs(meta,data,overlay),match_id=mid,state="verified",reasons=[],decision_applied=None)
        try:
            # Drafts are deliberately ignored, not published.
            if meta.get("status")!="finalized" or meta.get("approved_for_publication") is not True:
                rejected.append({"path":rel,"reason":"Not finalized or publication not approved"})
                if (mid in prev_bytes or mid in prev_quarantine) and mid not in records:
                    rec.update(state="invalid",reasons=["export_invalid"],detail="Not finalized or publication not approved")
                    records[mid]=rec
                continue
            result,reasons,decision=_validate(f.parent,data,overlay,public=True)
            rec.update(reasons=reasons,decision_applied=decision,state="pending_review" if reasons else "verified")
            rec["result"]=result
            if not reasons:
                # Report the inputs the verified output was actually computed from.
                rec["overlay_sha256"]=result["inputs"]["overlay_sha256"]
                rec["official_record_sha256"]=result["inputs"]["official_record_sha256"]
                if "observed_set_scores" in result:
                    rec["observed_set_scores"] = result["observed_set_scores"]
        except ReconcileError as ex:
            rec.update(state="pending_review",reasons=[ex.code])
        except ExportError as ex:
            rec.update(state="invalid",reasons=["export_invalid"],detail=str(ex)[:250])
        except (ValueError, KeyError, TypeError, OSError, csv.Error, AttributeError, IndexError) as ex:
            # Never copy exception text: it can embed manifest, CSV or overlay content.
            rec.update(state="invalid",reasons=["export_invalid"],detail=f"Malformed export ({type(ex).__name__})")
        if rec["state"]!="verified":
            rejected.append({"path":rel,"reason":(rec.get("detail") or ",".join(rec["reasons"]))[:250]})
        if mid in records:
            # The same official match must never contribute twice.
            rejected.append({"path":mid,"reason":"Duplicate match ID"})
            records[mid].pop("result",None)
            records[mid].update(state="invalid",reasons=["export_invalid"],detail="Duplicate match ID")
        else:
            records[mid]=rec
    # Unreadable quarantine history (set aside, or impossible to set aside) holds the match until a human resolves it.
    aside={p.name[:-len(".unreadable.json")] for p in qdest.glob("*.unreadable.json")} if qdest.exists() else set()
    held=aside|blocked
    # Published or quarantined matches whose manifest vanished keep their history.
    for mid in sorted((set(prev_bytes)|set(prev_quarantine)|held)-set(records)):
        gone=mid in prev_bytes or mid in prev_quarantine
        records[mid]=dict(describe_inputs({"nevobo_match_id":mid},data,overlay),match_id=mid,state="invalid",
                          reasons=["export_removed"] if gone else [],decision_applied=None)
        if gone: rejected.append({"path":mid,"reason":"export_removed"})
    for mid in held:
        rec=records[mid]
        rec.pop("result",None)
        if rec["state"]=="verified": rec["state"]="invalid"
        rec["reasons"]=sorted(set(rec["reasons"])|{"quarantine_unreadable"})
        rec["decision_applied"]=None
        rejected.append({"path":mid,"reason":"quarantine_unreadable"})
    valid=[r["result"] for r in records.values() if r["state"]=="verified"]
    valid.sort(key=lambda m:(m["match_date"],m["match_id"]))
    expected_matches,bad_rows=official_rows(data)
    ids={m["match_id"] for m in valid}
    expected_matches.sort(key=lambda m:(m["date"],m["match_id"]))
    eligible_ids={m["match_id"] for m in valid if m["analytical_eligibility"]["season_rate_aggregation"]}
    # Quarantine: keep last-known-good, never replace it with unverified output.
    quarantined={}
    for mid,rec in sorted(records.items()):
        if rec["state"]=="verified" or mid in blocked: continue
        if mid in prev_bytes:
            raw=prev_bytes[mid]; lkg=json.loads(raw.decode("utf-8")); lkg_sha=hashlib.sha256(raw).hexdigest()
        elif mid in prev_quarantine:
            lkg=prev_quarantine[mid]["last_known_good"]; lkg_sha=prev_quarantine[mid]["last_known_good_sha256"]
        else:
            continue
        quarantined[mid]=rec["reasons"]
        current={k:rec[k] for k in ("current_official_set_scores","official_record_sha256","overlay_sha256","overlay_set_scores_normalized","overlay_notes","input_flags")}
        if rec.get("detail"): current["detail"]=rec["detail"]
        write(qdest/(mid+".json"),{"state":rec["state"],"reasons":rec["reasons"],"current_inputs":current,
                                    "last_known_good":lkg,"last_known_good_sha256":lkg_sha})
    blocking=set()
    for mid,rec in records.items():
        if mid in held: blocking.add(f"{mid}:quarantine_unreadable")
        if rec["state"]=="verified": continue
        if rec["state"]=="pending_review" or mid in quarantined or mid in blocked:
            blocking.update(f"{mid}:{c}" for c in rec["reasons"])
    feed_ok=isinstance(data,dict) and isinstance(data.get("results"),list)
    if not feed_ok: blocking.add("feed_unreadable")
    blocking=sorted(blocking)
    status="ok" if not blocking else "attention"
    clean=[{k:v for k,v in sorted(r.items()) if k!="result"} for _,r in sorted(records.items())]
    notes=[f"official_rows_malformed: {bad_rows}"] if bad_rows else []
    write(out/"reconciliation.json",{"schema_version":VERSION,"status":status,"blocking":blocking,"warnings":notes,"matches":clean})
    quarantine_fields={"quarantined_match_ids":sorted(quarantined),"quarantined_reasons":{k:quarantined[k] for k in sorted(quarantined)}}
    coverage={"schema_version":VERSION,"reviewed_matches":len(valid),"official_matches":len(expected_matches),
              "rate_eligible_matches":len(eligible_ids),
              "matches":[dict(m,has_video_analytics=m["match_id"] in ids,
                              season_rate_eligible=m["match_id"] in eligible_ids) for m in expected_matches],"rejected":rejected}
    coverage.update(quarantine_fields)
    write(out/"coverage.json",coverage)
    index=[{k:m[k] for k in ("match_id","season","match_date","available_at","opponent","logged_rallies","expected_rallies","coverage","classified_outcomes","technical_review","phase_classified","score_timestamp_coverage","sideout","breakpoint","analytical_eligibility","rate_scope","warnings")} for m in valid]
    current={"schema_version":VERSION,"reviewed_matches":len(valid),
          "coverage":rate(sum(m["logged_rallies"] for m in valid),sum(m["expected_rallies"] for m in valid)),
          "rate_eligible_matches":len(eligible_ids),
          "matches":index,"season_metrics":{season:season_summary([m for m in valid if m["season"]==season]) for season in sorted({m["season"] for m in valid})}}
    current.update(quarantine_fields)
    write(out/"current.json",current)
    for m in valid:
        write(dest/(m["match_id"]+".json"),m)
        qfile=qdest/(m["match_id"]+".json")
        if qfile.exists() and m["match_id"] not in blocked: qfile.unlink()
    # Superseded current files are removed only once their bytes are held in a readable quarantine file.
    if dest.exists():
        for p in dest.glob("*.json"):
            if p.stem not in ids and p.stem not in blocked:
                require(p.stem in quarantined or p.stem not in prev_bytes,"Refusing to drop unquarantined output")
                p.unlink()
    opponents={}
    for m in valid:
        opponents.setdefault(m["opponent"],[]).append({"match_id":m["match_id"],"season":m["season"],"match_date":m["match_date"],
                        "available_at":m["available_at"],"coverage":m["coverage"],"analytical_eligibility":m["analytical_eligibility"],"rate_scope":m["rate_scope"],"observations":m["observations"]})
    write(out/"opponents.json",{"schema_version":VERSION,"opponents":opponents})
    player_product_ok = write_player_products(root, out, valid, bind_match=bind_match)
    print("VIDEO_ANALYTICS_CHECK",json.dumps({"accepted":len(valid),"rejected":len(rejected)},sort_keys=True))
    counts=Counter(r["state"] for r in records.values())
    print("RECONCILIATION_CHECK",json.dumps({"status":status,"verified":counts["verified"],"pending_review":counts["pending_review"],
          "invalid":counts["invalid"],"quarantined":len(quarantined),"blocking":blocking},sort_keys=True))
    return {"status":status,"blocking":blocking,"feed_ok":feed_ok,"player_product_ok":player_product_ok}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("recordings/matches"))
    p.add_argument("--out",type=Path,default=Path("data/analytics/video"))
    p.add_argument("--data",type=Path,default=Path("data/normalized.json"))
    p.add_argument("--overlay",type=Path,default=Path("data/overlay"))
    p.add_argument("--check",type=Path,help="Validate one local directory, print JSON only")
    p.add_argument("--bind-player-evidence", metavar="MATCH_ID", help="bind compatible accepted sidecars for this match and generate the independent data product")
    p.add_argument("--strict",action="store_true",help="Exit 3 when reconciliation status is not ok")
    a=p.parse_args()
    try:
        data=read_json(a.data)
    except (ValueError, OSError):
        data=None
    if a.check and a.bind_player_evidence:
        p.error("--bind-player-evidence cannot be used with --check")
    if a.check:
        require(data is not None, "Official feed unreadable")
        try:
            result,reasons,_=_validate(a.check,data,a.overlay)
        except ReconcileError as ex:
            print(json.dumps({"reconciliation":{"state":"pending_review","reasons":[ex.code]}},indent=2,sort_keys=True))
            sys.exit(3)
        result["reconciliation"]={"state":"pending_review" if reasons else "verified","reasons":reasons}
        if reasons:
            # Never let a held match look publishable: no eligible rates in this view.
            if result["analytical_eligibility"]["season_rate_aggregation"]: restrict_rates_view(result)
            result["rate_scope"]="restricted_sample"
            result["effective_rate_eligibility"]=False
        print(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True))
        if reasons: sys.exit(3)
    else:
        summary=build(a.root,a.out,data,a.overlay,bind_match=a.bind_player_evidence)
        if not summary["feed_ok"] or not summary["player_product_ok"]: sys.exit(1)
        if a.strict and summary["status"]!="ok": sys.exit(3)

if __name__=="__main__":
    main()
