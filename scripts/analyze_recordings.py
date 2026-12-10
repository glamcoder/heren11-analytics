"""Validate finalized team-level video evidence and produce deterministic analytics.
Run from repository root. No video, network, or external dependencies.
--check validates one local match directory without publishing or writing files.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import re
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

def require(ok, message):
    if not ok:
        raise ValueError(message)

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
    hits = [m for m in data["results"] if m["url"].rstrip("/").split("/")[-1] == match_id]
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

def finite_time(s):
    if s == "":
        return None
    v = float(s)
    require(math.isfinite(v) and v >= 0, "Invalid video time")
    return v

def validate_match(folder, data, overlay_dir, public=False):
    meta = read_json(folder/"manifest.json")
    source_version = meta["schema_version"]
    require(source_version in SUPPORTED_VERSIONS, "Unsupported schema version")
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
    m, home, official = official_match(data, mid)
    local_date = timestamp(m["date"]).astimezone(TZ).date()
    require(meta["match_date"] == local_date.isoformat(), "Match date mismatch")
    season_start = local_date.year if local_date.month >= 7 else local_date.year - 1
    require(meta["season"] == f"{season_start}-{(season_start+1)%100:02d}", "Season mismatch")
    require(timestamp(meta["available_at"]) >= timestamp(m["date"]), "Availability predates match")
    require(meta["team"] == TEAM and meta["opponent"] == m["away" if home else "home"], "Team identity mismatch")
    require(meta["official_set_scores"] == official, "Manifest scores differ from Nevobo")
    expected = sum(sum(s) for s in official)
    require(set(meta["sha256"]) == {"rallies.csv", "observations.json"}, "Required source hashes missing")
    for name, sha in meta["sha256"].items():
        require(digest(folder/name) == sha, f"Source hash mismatch: {name}")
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
    if overlay_id is not None:
        require(type(overlay_id) is int and overlay_id > 0, "Invalid overlay ID")
        path = overlay_dir/f"game-{overlay_id}.json"
        if path.exists():
            g = read_json(path)
            ghome, gguest = g["home"]["name"], g["guest"]["name"]
            require(g["id"] == overlay_id and (ghome, gguest) == (m["home"], m["away"]) and
                    timestamp(g["start"]).astimezone(TZ).date() == local_date, "Overlay identity mismatch")
            gs = [list(s["score"] if home else s["score"][::-1]) for s in g["sets"]]
            overlay_status = "scores_agree" if gs == official else "score_conflict"
            if gs != official:
                warnings.append("Overlay set scores disagree; official Nevobo scores retained")
            if any(s.get("events") for s in g["sets"]):
                warnings.append("Overlay events exist; v1 does not merge them into video timelines")
        else:
            overlay_status = "not_available"
            warnings.append("Linked overlay log missing")
    rows = []
    with (folder/"rallies.csv").open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, strict=True)
        require(tuple(reader.fieldnames or []) == (FIELDS_V1 if source_version == "1.0" else FIELDS_V11), "Unexpected CSV header")
        seen = set()
        for r in reader:
            require(None not in r and all(v is not None for v in r.values()), f"Malformed CSV row {reader.line_num}")
            s, n = int(r["set"]), int(r["rally"])
            require(1 <= s <= len(official) and 1 <= n <= sum(official[s-1]), "Invalid rally identity")
            require((s,n) not in seen, "Duplicate rally")
            seen.add((s,n))
            u,t,v,w = (int(r[k]) for k in ("score_us_before","score_them_before","score_us_after","score_them_after"))
            require(min(u,t,v,w) >= 0 and u+t == n-1 and v+w == n, "Score/absolute rally index mismatch")
            winner = r["winner"]
            require(winner in SIDES and (v-u,w-t) == ((1,0) if winner == "us" else (0,1)), "Invalid score transition")
            require(v <= official[s-1][0] and w <= official[s-1][1], "Score exceeds official final score")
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
    if overlay_status == "score_conflict":
        if eligibility["season_rate_aggregation"]:
            warnings.append("Score conflict overrides rate eligibility; match rates restricted")
        eligibility["season_rate_aggregation"] = False
        eligibility["reason"] += "; unresolved overlay/official set-score conflict"
    rate_scope = ("restricted_sample" if not eligibility["season_rate_aggregation"] else
                  "full_match" if len(rows)==expected and all(r["serving"] in SIDES for r in rows) else "observed_sample")
    observations = read_json(folder/"observations.json")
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
    for s, final in enumerate(official,1):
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
        sets.append({"set":s,"official_score":final,"logged_rallies":len(rs),"missing_rallies":missing,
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
            "source_sha256":dict(meta["sha256"], **{"manifest.json":digest(folder/"manifest.json")})}
    summary = summarize([result])
    result.update(summary)
    if not eligibility["season_rate_aggregation"]:
        result["observed_subset_rates"] = {k:summary[k] for k in RATE_KEYS}
        for k in RATE_KEYS:
            result[k] = None
        for set_result in sets:
            set_result["observed_subset_rates"] = {k:set_result.pop(k) for k in RATE_KEYS}
            set_result["rate_scope"] = "restricted_sample"
    else:
        for set_result in sets:
            set_result["rate_scope"] = ("full_set" if not set_result["missing_rallies"] and
                                         sum(set_result[k]["attempts"] for k in ("sideout","breakpoint"))==set_result["logged_rallies"]
                                         else "observed_sample")
    return result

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

def build(root, out, data, overlay):
    valid=[]; rejected=[]
    for f in sorted(root.glob("*/*/manifest.json")):
        try:
            # Drafts are deliberately ignored, not published.
            meta=read_json(f)
            if meta.get("status")!="finalized" or meta.get("approved_for_publication") is not True:
                rejected.append({"path":str(f.parent.relative_to(root)),"reason":"Not finalized or publication not approved"})
                continue
            valid.append(validate_match(f.parent,data,overlay,public=True))
        except (ValueError, KeyError, TypeError, OSError, csv.Error, AttributeError) as ex:
            # Never include arbitrary observation contents in public error messages.
            rejected.append({"path":str(f.parent.relative_to(root)),"reason":str(ex)[:250]})
    valid.sort(key=lambda m:(m["match_date"],m["match_id"]))
    # The same official match must never contribute twice.
    counts=Counter(m["match_id"] for m in valid)
    for m in valid:
        if counts[m["match_id"]]>1: rejected.append({"path":m["match_id"],"reason":"Duplicate match ID"})
    valid=[m for m in valid if counts[m["match_id"]]==1]
    expected_matches=[{"match_id":m["url"].rstrip("/").split("/")[-1],"date":m["date"],"opponent":m["away"] if m["home"]==TEAM else m["home"]}
                      for m in data["results"] if TEAM in (m["home"],m["away"])]
    ids={m["match_id"] for m in valid}
    expected_matches.sort(key=lambda m:(m["date"],m["match_id"]))
    eligible_ids={m["match_id"] for m in valid if m["analytical_eligibility"]["season_rate_aggregation"]}
    coverage={"schema_version":VERSION,"reviewed_matches":len(valid),"official_matches":len(expected_matches),
              "rate_eligible_matches":len(eligible_ids),
              "matches":[dict(m,has_video_analytics=m["match_id"] in ids,
                              season_rate_eligible=m["match_id"] in eligible_ids) for m in expected_matches],"rejected":rejected}
    write(out/"coverage.json",coverage)
    index=[{k:m[k] for k in ("match_id","season","match_date","available_at","opponent","logged_rallies","expected_rallies","coverage","classified_outcomes","technical_review","phase_classified","score_timestamp_coverage","sideout","breakpoint","analytical_eligibility","rate_scope","warnings")} for m in valid]
    write(out/"current.json",{"schema_version":VERSION,"reviewed_matches":len(valid),
          "coverage":rate(sum(m["logged_rallies"] for m in valid),sum(m["expected_rallies"] for m in valid)),
          "rate_eligible_matches":len(eligible_ids),
          "matches":index,"season_metrics":{season:season_summary([m for m in valid if m["season"]==season]) for season in sorted({m["season"] for m in valid})}})
    dest=out/"matches"
    for m in valid: write(dest/(m["match_id"]+".json"),m)
    for p in dest.glob("*.json"):
        if p.stem not in ids: p.unlink()
    opponents={}
    for m in valid:
        opponents.setdefault(m["opponent"],[]).append({"match_id":m["match_id"],"season":m["season"],"match_date":m["match_date"],
                        "available_at":m["available_at"],"coverage":m["coverage"],"analytical_eligibility":m["analytical_eligibility"],"rate_scope":m["rate_scope"],"observations":m["observations"]})
    write(out/"opponents.json",{"schema_version":VERSION,"opponents":opponents})
    print("VIDEO_ANALYTICS_CHECK",json.dumps({"accepted":len(valid),"rejected":len(rejected)},sort_keys=True))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("recordings/matches"))
    p.add_argument("--out",type=Path,default=Path("data/analytics/video"))
    p.add_argument("--data",type=Path,default=Path("data/normalized.json"))
    p.add_argument("--overlay",type=Path,default=Path("data/overlay"))
    p.add_argument("--check",type=Path,help="Validate one local directory, print JSON only")
    a=p.parse_args()
    data=read_json(a.data)
    if a.check: print(json.dumps(validate_match(a.check,data,a.overlay),ensure_ascii=False,indent=2,sort_keys=True))
    else: build(a.root,a.out,data,a.overlay)

if __name__=="__main__":
    main()
