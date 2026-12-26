#!/usr/bin/env python3
"""Deterministic, agent-agnostic workflow helper for volleyball match extraction.

Subcommands:
  init       Inspect official match, local videos, and overlay; scaffold recordings/work/<id>/
  rehash     Verify rallies.csv ordering/header and update manifest sha256 + available_at
  validate   Run team, player, and rotation validators and print one compact summary
  install    Approve, copy accepted files to data/<season>/matches/, bind, regenerate, and check privacy
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
TZ = ZoneInfo("Europe/Amsterdam")
TEAM = "Spaarnestad HS 11"


def find_repo(root_arg=None):
    if root_arg:
        return Path(root_arg).resolve()
    cwd = Path.cwd()
    if (cwd / "scripts/analyze_recordings.py").is_file():
        return cwd
    return HERE.parents[3]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _import_scripts(repo):
    scripts = str(repo / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    vdir = str(HERE)
    if vdir not in sys.path:
        sys.path.insert(0, vdir)


def _find_overlay_game(overlay_dir, match_date, home, opponent, explicit_id=None):
    if explicit_id is not None:
        p = overlay_dir / f"game-{explicit_id}.json"
        if not p.is_file():
            raise ValueError(f"overlay game-{explicit_id}.json not found")
        return explicit_id, json.loads(p.read_text(encoding="utf-8"))
    games_path = overlay_dir / "games.json"
    if not games_path.is_file():
        return None, None
    raw = json.loads(games_path.read_text(encoding="utf-8"))
    rows = raw if isinstance(raw, list) else raw.get("games", [])
    opp_norm = " ".join(opponent.casefold().split())
    for row in rows:
        if not isinstance(row, dict) or "id" not in row:
            continue
        gid = row["id"]
        gpath = overlay_dir / f"game-{gid}.json"
        if not gpath.is_file():
            continue
        try:
            g = json.loads(gpath.read_text(encoding="utf-8"))
            start = dt.datetime.fromisoformat(str(g.get("start", "")).replace("Z", "+00:00"))
            gdate = start.astimezone(TZ).date().isoformat()
            hname = " ".join(str(g.get("home", {}).get("name", "")).casefold().split())
            gname = " ".join(str(g.get("guest", {}).get("name", "")).casefold().split())
        except (ValueError, TypeError, AttributeError):
            continue
        if gdate == match_date and ((home and TEAM.casefold() in hname and opp_norm in gname)
                                    or (not home and TEAM.casefold() in gname and opp_norm in hname)):
            return int(gid), g
    return None, None


def _overlay_hints(repo, game, home, official_scores):
    _import_scripts(repo)
    from score_flow_insights import scorecard_set

    hints = {"overlay_game_id": game.get("id"), "sets": []}
    for i, raw_set in enumerate(game.get("sets") or [], 1):
        ref = official_scores[i - 1] if i <= len(official_scores) else None
        entry = {"set": i, "history": raw_set.get("history"), "score_hs11": (
            raw_set["score"] if home else list(reversed(raw_set["score"]))) if isinstance(raw_set.get("score"), list) else None}
        if raw_set.get("history") == "full" and raw_set.get("events"):
            try:
                sc = scorecard_set(raw_set, home, ref)
                entry["corrections_resolved"] = sc["corrections_resolved"]
                entry["corrections"] = sc["corrections"]
                entry["events"] = [
                    {"event": t["event"], "offset_s": round(t["offset_ms"] / 1000.0, 2),
                     "type": t["type"], "before": t["before"], "after": t["after"]}
                    for t in sc["timeline"]
                ]
            except ValueError as exc:
                entry["error"] = str(exc)
        hints["sets"].append(entry)
    return hints


def cmd_init(args):
    repo = find_repo(args.root)
    _import_scripts(repo)
    from analyze_recordings import FIELDS_V11, official_match
    import discover_videos
    import team_sheet
    import vbutil

    norm_path = repo / "data/normalized.json"
    if not norm_path.is_file():
        raise ValueError(f"missing {norm_path}")
    data = json.loads(norm_path.read_text(encoding="utf-8"))
    row, home, official_scores = official_match(data, args.match_id)
    match_date = dt.datetime.fromisoformat(row["date"]).astimezone(TZ).date().isoformat()
    opponent = row["away"] if home else row["home"]

    videos = []
    if args.video:
        files = [Path(p) for p in args.video]
    else:
        vdir = repo / "recordings/video"
        if vdir.is_dir():
            try:
                found = discover_videos.discover(data, vdir, match_id=args.match_id)
                files = [Path(v["path"]) for v in found["videos"]]
            except ValueError:
                files = []
        else:
            files = []
    if not files and not args.allow_no_video:
        raise ValueError("no matching video files found; pass --video PATH ... or --allow-no-video")
    for idx, p in enumerate(files, 1):
        if not p.is_file():
            raise ValueError(f"video file not found: {p}")
        info = vbutil.probe(str(p))
        videos.append({"video_id": f"part{idx}", "duration_seconds": round(info["duration"], 3),
                       "width": info["width"], "height": info["height"], "fps": round(info["fps"], 3),
                       "local_path": str(p)})
    if not videos:
        videos = [{"video_id": "part1", "duration_seconds": 1.0, "local_path": None}]

    overlay_id, overlay_game = _find_overlay_game(repo / "data/overlay", match_date, home, opponent, args.overlay_id)
    work = Path(args.work) if args.work else (repo / "recordings/work" / args.match_id)
    export_dir = work / "export"
    pe_dir = work / "player-evidence"
    export_dir.mkdir(parents=True, exist_ok=True)
    pe_dir.mkdir(parents=True, exist_ok=True)

    import roster as roster_mod
    roster_file = roster_mod.data_roster_path(repo / "data", args.season, args.match_id)
    match_roster = roster_mod.load_path(roster_file, args.match_id)
    sheet_file = roster_file.parent / team_sheet.NAME
    match_roster_summary = roster_mod.summary(match_roster) if match_roster else None
    context = {
        "match_id": args.match_id, "season": args.season, "match_date": match_date,
        "team": TEAM, "opponent": opponent, "home": home,
        "official_set_scores": official_scores,
        "expected_rallies": sum(sum(s) for s in official_scores),
        "overlay_game_id": overlay_id,
        # Official DWF match form: the only shirt numbers HS11 may have used.
        "roster": match_roster_summary,
        # What the team told us (line-ups, substitutions, camera); null until asked.
        "team_sheet": team_sheet.load(sheet_file, args.match_id, match_roster_summary),
        "videos": videos,
    }
    write_json(work / "context.json", context)

    if overlay_game is not None:
        write_json(work / "overlay-hint.json", _overlay_hints(repo, overlay_game, home, official_scores))

    rallies_path = export_dir / "rallies.csv"
    if args.force or not rallies_path.exists():
        with rallies_path.open("w", newline="", encoding="utf-8") as fh:
            csv.DictWriter(fh, fieldnames=FIELDS_V11, lineterminator="\n").writeheader()

    obs_path = export_dir / "observations.json"
    if args.force or not obs_path.exists():
        obs_path.write_text("[]\n", encoding="utf-8")

    manifest_path = export_dir / "manifest.json"
    if args.force or not manifest_path.exists():
        manifest = {
            "schema_version": "1.2",
            "season": args.season,
            "nevobo_match_id": args.match_id,
            "overlay_game_id": overlay_id,
            "match_date": match_date,
            "team": TEAM,
            "opponent": opponent,
            "official_set_scores": official_scores,
            "available_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "status": "finalized",
            "approved_for_publication": False,
            "analytical_eligibility": {
                "score_flow": True,
                "season_rate_aggregation": True,
                "technical_observations": False,
                "reason": "Draft extraction; update eligibility and reason before release",
            },
            "videos": [{"video_id": v["video_id"], "duration_seconds": v["duration_seconds"]} for v in videos],
            "sha256": {"rallies.csv": sha256(rallies_path), "observations.json": sha256(obs_path)},
        }
        write_json(manifest_path, manifest)

    actions_path = pe_dir / "player-actions.json"
    if args.force or not actions_path.exists():
        write_json(actions_path, {
            "schema_version": "1.0", "season": args.season, "match_id": args.match_id, "team": TEAM,
            "source_sha256": {}, "participants": [], "participants_complete": False,
            "rallies": [], "replay_windows": [],
        })

    anchors_path = pe_dir / "anchors.json"
    if args.force or not anchors_path.exists():
        write_json(anchors_path, {
            "schema_version": "pilot-0.2", "match_id": args.match_id,
            "source_sha256": {}, "sets": {},
        })

    ckpt_path = work / "checkpoint.json"
    if args.force or not ckpt_path.exists():
        write_json(ckpt_path, {
            "match_id": args.match_id, "season": args.season, "stage": "initialized",
            "completed_sets": [], "next_action": "verify set boundaries and orientation from coarse overview",
            "open_questions": [],
        })

    print(json.dumps({
        "status": "initialized", "work": str(work), "match_id": args.match_id,
        "opponent": opponent, "home": home, "official_set_scores": official_scores,
        "overlay_game_id": overlay_id, "video_parts": len(videos),
        "overlay_hint": (work / "overlay-hint.json").is_file(),
        "roster_numbers": context["roster"]["numbers"] if context["roster"] else None,
        "team_sheet": "stored" if context["team_sheet"] else
        f"MISSING: ask the user first (scripts/team_sheet.py questions --match-id {args.match_id})",
    }, ensure_ascii=False))
    return 0


def _rehash_work(repo, work, *, approve=False):
    _import_scripts(repo)
    from analyze_recordings import FIELDS_V11

    export_dir = work / "export"
    rallies_path = export_dir / "rallies.csv"
    obs_path = export_dir / "observations.json"
    manifest_path = export_dir / "manifest.json"
    for p in (rallies_path, obs_path, manifest_path):
        if not p.is_file():
            raise ValueError(f"missing {p}")

    with rallies_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or []) != FIELDS_V11:
            raise ValueError(f"rallies.csv header must match FIELDS_V11")
        rows = list(reader)
    keys = [(int(r["set"]), int(r["rally"])) for r in rows]
    if keys != sorted(keys):
        raise ValueError("rallies.csv rows must be sorted by (set, rally)")
    last_tsc = {}
    for r in rows:
        raw_tsc = (r.get("t_score_change") or "").strip()
        if raw_tsc:
            val = float(raw_tsc)
            k = (int(r["set"]), r["video_id"])
            if k in last_tsc and val < last_tsc[k]:
                raise ValueError(f"t_score_change decreased in set {k[0]} video {k[1]} at rally {r['rally']}")
            last_tsc[k] = val

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["sha256"] = {"rallies.csv": sha256(rallies_path), "observations.json": sha256(obs_path)}
    manifest["available_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    if approve:
        manifest["status"] = "finalized"
        manifest["approved_for_publication"] = True
    write_json(manifest_path, manifest)
    return manifest, len(rows)


def cmd_rehash(args):
    repo = find_repo(args.root)
    work = Path(args.work)
    manifest, n_rows = _rehash_work(repo, work, approve=args.approve)
    print(json.dumps({
        "status": "rehashed", "rows": n_rows,
        "approved_for_publication": manifest.get("approved_for_publication"),
        "sha256": manifest["sha256"],
    }))
    return 0


def _roster_path(repo, work):
    _import_scripts(repo)
    import roster as roster_mod
    manifest = json.loads((work / "export/manifest.json").read_text(encoding="utf-8"))
    path = roster_mod.data_roster_path(repo / "data", manifest["season"], manifest["nevobo_match_id"])
    return path if path.is_file() else None


def _run_validate(repo, work):
    _rehash_work(repo, work, approve=False)
    roster_path = _roster_path(repo, work)
    export_dir = work / "export"
    pe_dir = work / "player-evidence"
    stats_path = work / "stats.json"
    pstats_path = work / "player-stats.json"
    rstats_path = work / "rotation-stats.json"

    r1 = subprocess.run(
        [sys.executable, str(repo / "scripts/analyze_recordings.py"), "--check", str(export_dir)],
        cwd=repo, capture_output=True, text=True,
    )
    if r1.returncode not in (0, 3) or not r1.stdout.strip():
        raise ValueError(f"analyze_recordings --check failed (rc={r1.returncode}): {r1.stderr.strip()}")
    stats_path.write_text(r1.stdout, encoding="utf-8")
    stats = json.loads(r1.stdout)

    summary = {
        "match_id": stats.get("match_id"),
        "reconciliation": stats.get("reconciliation"),
        "logged_rallies": stats.get("logged_rallies"),
        "expected_rallies": stats.get("expected_rallies"),
        "technical_review": stats.get("technical_review"),
        "eligibility": stats.get("analytical_eligibility"),
        "warnings": stats.get("warnings", []),
    }

    actions = pe_dir / "player-actions.json"
    if actions.is_file():
        r2 = subprocess.run(
            [sys.executable, str(repo / "scripts/player_analytics.py"), "--candidate", "--bind",
             "--actions", str(actions), "--rallies", str(export_dir / "rallies.csv"),
             "--manifest", str(export_dir / "manifest.json"), "--match", str(stats_path),
             *(["--roster", str(roster_path)] if roster_path else [])],
            cwd=repo, capture_output=True, text=True,
        )
        if r2.returncode != 0:
            raise ValueError(f"player_analytics failed: {r2.stderr.strip()}")
        pstats_path.write_text(r2.stdout, encoding="utf-8")
        pstats = json.loads(r2.stdout)
        summary["player_skills"] = {
            sk: {"eligible": v.get("eligible"), "observed": v.get("observed")}
            for sk, v in (pstats.get("skills") or {}).items()
        }
        summary["participants"] = sum(1 for pl in pstats.get("players") or []
                                      if (pl.get("roster") or {}).get("observed_participant", True))
        summary["roster"] = ({"numbers": pstats["roster"]["numbers"], "not_observed": pstats["roster"]["not_observed"]}
                             if pstats.get("roster") else "no DWF roster for this match; shirt numbers unverified")

    anchors = pe_dir / "anchors.json"
    if anchors.is_file():
        r3 = subprocess.run(
            [sys.executable, str(repo / "scripts/rotation_pilot.py"), "--bind",
             "--rallies", str(export_dir / "rallies.csv"), "--anchors", str(anchors),
             "--match-json", str(stats_path), "--out", str(rstats_path)],
            cwd=repo, capture_output=True, text=True,
        )
        if r3.returncode != 0:
            raise ValueError(f"rotation_pilot failed: {r3.stderr.strip()}")
        rstats = json.loads(rstats_path.read_text(encoding="utf-8"))
        summary["rotations"] = rstats.get("coverage")

    return summary, r1.returncode


def cmd_validate(args):
    repo = find_repo(args.root)
    work = Path(args.work)
    summary, rc = _run_validate(repo, work)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if rc == 0 else 3


def cmd_install(args):
    repo = find_repo(args.root)
    work = Path(args.work)
    manifest, _ = _rehash_work(repo, work, approve=True)
    summary, rc = _run_validate(repo, work)
    if rc != 0 and not args.allow_held:
        raise ValueError(f"reconciliation not verified: {summary.get('reconciliation')}")

    season = manifest["season"]
    mid = str(manifest["nevobo_match_id"])
    dest_match = repo / "data" / season / "matches" / mid
    sidecars = ("player-actions.json", "anchors.json")
    has_pe = not args.no_player_evidence and all(
        (work / "player-evidence" / name).is_file() for name in sidecars)
    if not has_pe and any((dest_match / name).is_file() for name in sidecars):
        raise ValueError("this match has accepted player evidence; include validated player-actions.json "
                         "and anchors.json in the candidate to replace its recording"
                         + (" (--no-player-evidence cannot be used to replace it)" if args.no_player_evidence else ""))

    dest_match.mkdir(parents=True, exist_ok=True)
    for name in ("manifest.json", "rallies.csv", "observations.json"):
        shutil.copy2(work / "export" / name, dest_match / name)
    if has_pe:
        for name in sidecars:
            shutil.copy2(work / "player-evidence" / name, dest_match / name)
    # Which tagger tags the data includes. A candidate that wasn't compiled from tags
    # includes none, so the tagger offers them all again instead of losing them.
    (dest_match / "published-tags.json").unlink(missing_ok=True)
    if (work / "published-tags.json").is_file():
        shutil.copy2(work / "published-tags.json", dest_match / "published-tags.json")
        # The tagger's compile carries the team sheet along; without one, its last set was taken back.
        if (work / "team-sheet.json").is_file():
            shutil.copy2(work / "team-sheet.json", dest_match / "team-sheet.json")
        elif "sheets" in json.loads((work / "published-tags.json").read_text(encoding="utf-8")):
            (dest_match / "team-sheet.json").unlink(missing_ok=True)

    if has_pe:
        r = subprocess.run([sys.executable, str(repo / "scripts/analyze_recordings.py"),
                            "--bind-player-evidence", mid], cwd=repo)
        if r.returncode != 0:
            raise ValueError("analyze_recordings --bind-player-evidence failed")
    r = subprocess.run([sys.executable, str(repo / "scripts/regenerate.py"), "--mode", "recordings"], cwd=repo)
    if r.returncode != 0:
        raise ValueError("regenerate.py --mode recordings failed")
    r = subprocess.run([sys.executable, str(repo / "scripts/check_public_privacy.py")], cwd=repo)
    if r.returncode != 0:
        raise ValueError("check_public_privacy.py failed")

    print(json.dumps({"status": "installed", "season": season, "match_id": mid,
                      "player_evidence": has_pe, "match_dir": str(dest_match)}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="repository root (auto-detected if omitted)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="scaffold private work directory for a match")
    p_init.add_argument("--match-id", required=True)
    p_init.add_argument("--season", default="2026-27")
    p_init.add_argument("--overlay-id", type=int)
    p_init.add_argument("--video", nargs="+")
    p_init.add_argument("--work")
    p_init.add_argument("--allow-no-video", action="store_true")
    p_init.add_argument("--force", action="store_true")

    p_rehash = sub.add_parser("rehash", help="verify CSV ordering and refresh manifest sha256")
    p_rehash.add_argument("work")
    p_rehash.add_argument("--approve", action="store_true")

    p_val = sub.add_parser("validate", help="run validators and print compact summary")
    p_val.add_argument("work")

    p_inst = sub.add_parser("install", help="approve, install accepted files, regenerate, and check privacy")
    p_inst.add_argument("work")
    p_inst.add_argument("--no-player-evidence", action="store_true")
    p_inst.add_argument("--allow-held", action="store_true")

    args = ap.parse_args(argv)
    try:
        fn = {"init": cmd_init, "rehash": cmd_rehash, "validate": cmd_validate, "install": cmd_install}[args.cmd]
        return fn(args)
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"EXPORT_HELPER_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
