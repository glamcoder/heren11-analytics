"""Deterministic archive finalizer: writes and verifies metadata.json for a weekly report or match review.

Standard library only. Preparing player analysis explicitly adds calculator results to match metrics.json.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from build_site import ARCHIVE_FILES, digest, player_analysis_digest, verify_match, verify_week

REPO = Path(__file__).resolve().parent.parent
SKILLS = {"week": ".claude/skills/weekly-championship-intelligence/SKILL.md",
          "match": ".claude/skills/post-match-review/SKILL.md"}
# Key order mirrors the existing tracked metadata files; unknown author keys land just before sha256.
ORDER = {
    "week": ["week", "edition", "source_revision", "knowledge_cutoff", "checked_at", "generated_at",
             "previous_revision", "approved_source_commit", "editorial_reason", "original_revision",
             "corrections", "authoring_skill", "authoring_skill_revision", "sha256", "qa"],
    "match": ["match_id", "source_revision", "recording_sha256", "publication_scope", "player_analysis_sha256", "generated_at",
              "edition", "evidence_cutoff", "authoring_skill", "authoring_skill_revision",
              "previous_report_revision", "editorial_reason", "corrections", "sha256"],
}
# Fields the tool computes; an author-supplied value must equal the computed one.
RESERVED = {"week": {"week", "source_revision", "sha256"},
            "match": {"match_id", "source_revision", "recording_sha256", "publication_scope", "player_analysis_sha256", "sha256"}}
PREVIOUS = {"week": "previous_revision", "match": "previous_report_revision"}
CUTOFF = {"week": "knowledge_cutoff", "match": "evidence_cutoff"}
SHA1 = re.compile(r"[0-9a-f]{40}")


class FinalizeError(ValueError):
    pass


def kind_of(folder):
    if re.fullmatch(r"\d{4}-\d{2}", folder.parent.name):
        if re.fullmatch(r"\d{4}-W\d{2}", folder.name):
            return "week"
        if re.fullmatch(r"\d+", folder.name):
            return "match"
    raise FinalizeError(f"Not a weekly report or match review folder: {folder}")


def verify(folder, meta, kind):
    try:
        (verify_week if kind == "week" else verify_match)(folder, meta)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise FinalizeError(f"{type(exc).__name__}: {exc}") from exc


def hashes(folder):
    for name in ARCHIVE_FILES:
        if not (folder / name).is_file():
            raise FinalizeError(f"Missing archive file: {folder / name}")
    return {name: digest(folder / name) for name in ARCHIVE_FILES}


def git(args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def repo_info(folder):
    """Return (repo top, folder path relative to it) when the folder is inside a git work tree, else None."""
    top = git(["rev-parse", "--show-toplevel"], folder)
    if not top:
        return None
    return Path(top), folder.resolve().relative_to(Path(top).resolve()).as_posix()


def commit_file(info, rev, name):
    """Bytes of <archive folder>/<name> at commit rev, or None."""
    top, rel = info
    r = subprocess.run(["git", "show", f"{rev}:{rel}/{name}"], cwd=top, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def is_commit(top, rev):
    """True only when rev is a full hash naming an existing object whose type is commit."""
    return (bool(SHA1.fullmatch(str(rev or "")))
            and git(["cat-file", "-t", rev], top) == "commit"
            and git(["rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"], top) == rev)


def hex64_map(value):
    return isinstance(value, dict) and bool(value) and all(
        isinstance(k, str) and isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for k, v in value.items())


def recording_fully_changed(old, new):
    """True only when both maps are well formed, hold exactly the same keys, and at least one hash differs."""
    return hex64_map(old) and hex64_map(new) and old.keys() == new.keys() and old != new


def check_metrics_shape(metrics, kind):
    """Validate metrics.json shape before anything is written."""
    if not isinstance(metrics, dict):
        raise FinalizeError("metrics.json must contain a JSON object")
    if kind == "match":
        if not isinstance(metrics.get("recording_sha256"), dict):
            raise FinalizeError("match metrics.json needs a recording_sha256 object")
        if not isinstance(metrics.get("official_result"), list):
            raise FinalizeError("match metrics.json needs an official_result list")


def check_commit(rev, label):
    if not SHA1.fullmatch(str(rev or "")):
        raise FinalizeError(f"{label} must be a full 40-character git commit hash")


def check_archive_commit(info, rev, label):
    """The commit must exist and contain this archive's metadata.json; return the parsed metadata."""
    check_commit(rev, label)
    if not info or not is_commit(info[0], rev):
        raise FinalizeError(f"{label} {rev} is not a commit in this repository")
    raw = commit_file(info, rev, "metadata.json")
    if raw is None:
        raise FinalizeError(f"{label} {rev} is not a commit whose tree contains {'' if not info else info[1] + '/'}metadata.json")
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise FinalizeError(f"{label} {rev} holds unreadable metadata.json") from exc


def _exact_json(raw):
    """Parse JSON without precision loss: decimals as Decimal, integers as int."""
    from decimal import Decimal
    return json.loads(raw, parse_float=Decimal, parse_int=int, parse_constant=lambda c: ("const", c))


def _same(a, b):
    """Strict structural equality: types must match (no 1 == 1.0 == True), numbers compared exactly."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def strictly_additive(old_bytes, new_bytes):
    """True when every top-level key of the prior metrics.json is present and exactly equal in the new one
    (new top-level keys allowed). Both sides are parsed exactly, so numeric changes cannot hide behind float rounding."""
    try:
        old = _exact_json(old_bytes)
        new = _exact_json(new_bytes)
    except ValueError:
        return False
    return isinstance(old, dict) and isinstance(new, dict) and all(k in new and _same(old[k], new[k]) for k in old)


def require_edition_fields(meta, kind, metrics=None):
    """Edition-specific fields, revision formats and cutoff consistency. An absent edition means original."""
    edition = meta.get("edition", "original")
    if edition == "revised":
        for key in ("editorial_reason", PREVIOUS[kind], CUTOFF[kind]):
            if not meta.get(key):
                raise FinalizeError(f"Revised edition requires {key}")
    elif edition not in ("original", "reconstructed"):
        raise FinalizeError(f"Unsupported edition: {edition!r}")
    for key in (PREVIOUS[kind], "original_revision"):
        if key in meta:
            check_commit(meta[key], key)
    embedded = (metrics or {}).get("knowledge_cutoff")
    if kind == "week" and embedded and meta.get("knowledge_cutoff", embedded) != embedded:
        raise FinalizeError("knowledge_cutoff disagrees with the one embedded in metrics.json")


def verify_recording_evidence(info, metrics, folder):
    """A changed recording must be pinned: export hashes and analytics at source_revision must match metrics.json."""
    top = info[0]
    rev = metrics.get("source_revision")
    if not is_commit(top, rev):
        raise FinalizeError("Changed recording evidence needs a source_revision that is a commit in this repository")
    season, match_id = folder.parent.name, folder.name
    pinned = metrics.get("recording_sha256")
    if not isinstance(pinned, dict) or not pinned:
        raise FinalizeError("Changed recording evidence needs a non-empty recording_sha256")
    for name, want in pinned.items():
        raw = subprocess.run(["git", "show", f"{rev}:recordings/matches/{season}/{match_id}/{name}"], cwd=top, capture_output=True)
        if raw.returncode != 0 or hashlib.sha256(raw.stdout).hexdigest() != want:
            raise FinalizeError(f"recording_sha256 for {name} does not match the recording export at source_revision")
    raw = subprocess.run(["git", "show", f"{rev}:data/analytics/video/matches/{match_id}.json"], cwd=top, capture_output=True)
    try:
        analytics = json.loads(raw.stdout) if raw.returncode == 0 else None
    except ValueError:
        analytics = None
    if analytics is None or {k: v for k, v in metrics.items() if k not in ("source_revision", "recording_sha256", "player_analysis")} != analytics:
        raise FinalizeError("metrics.json does not match data/analytics/video/matches/<id>.json at source_revision")


def production_evidence_directory(season, match_id):
    return f"recordings/player-evidence/{season}/{match_id}"


def player_analysis(folder, metrics, evidence_dir, revision, *, bind=False):
    """Regenerate from reviewed, committed inputs using the existing calculators."""
    from player_analytics import calculate_evidence
    from recording_aggregate import usable_ids

    top = folder.resolve().parents[2]
    if revision is not None and not is_commit(top, revision):
        raise FinalizeError("Player evidence requires an available git commit")
    season, match_id = folder.parent.name, folder.name
    pilot_directory = rf"recordings/pilots/{re.escape(season)}/{re.escape(match_id)}(?:/[A-Za-z0-9_-]+)?"
    if evidence_dir != production_evidence_directory(season, match_id) and not (
            isinstance(evidence_dir, str) and re.fullmatch(pilot_directory, evidence_dir)):
        raise FinalizeError("Player evidence must be a tracked evidence directory for this match")
    video = top / "data/analytics/video"
    current = json.loads((video / "current.json").read_bytes())
    if not isinstance(current, dict) or "quarantined_match_ids" not in current or match_id not in (usable_ids(video) or set()):
        raise FinalizeError("Match reconciliation or quarantine status does not permit player publication")
    export = top / "recordings/matches" / season / match_id
    source = video / "matches" / f"{match_id}.json"
    manifest, rallies = export / "manifest.json", export / "rallies.csv"
    actions, anchors = (top / evidence_dir / name for name in ("player-actions.json", "anchors.json"))
    for path in (source, manifest, rallies, actions, anchors) if revision is not None else ():
        blob = subprocess.run(["git", "cat-file", "blob", f"{revision}:{path.relative_to(top)}"],
                              cwd=top, capture_output=True)
        if blob.returncode or blob.stdout != path.read_bytes():
            raise FinalizeError("Analytical inputs differ from the pinned evidence revision")
    analytics = json.loads(source.read_bytes())
    team = {k: v for k, v in metrics.items() if k not in ("source_revision", "recording_sha256", "player_analysis")}
    if not _same(team, analytics) or metrics["recording_sha256"] != analytics["source_sha256"]:
        raise FinalizeError("Archived team metrics differ from the player evidence source")
    for filename, expected in analytics["source_sha256"].items():
        if filename not in ("rallies.csv", "manifest.json", "observations.json") or digest(export / filename) != expected:
            raise FinalizeError("Current recording export differs from the player evidence source")
    extension = calculate_evidence(export, source, top / evidence_dir, bind=bind)
    extension["evidence_revision"] = revision
    extension["evidence_directory"] = evidence_dir
    return extension


def validate_player_analysis(folder, metrics, cutoff):
    extension = metrics["player_analysis"]
    if not isinstance(extension, dict):
        raise FinalizeError("Invalid player analysis")
    revision = extension.get("evidence_revision")
    expected = player_analysis(folder, metrics, extension.get("evidence_directory"), revision)
    if not _same(extension, expected):
        raise FinalizeError("Player analysis differs from the deterministic calculator outputs")
    try:
        until = dt.datetime.fromisoformat(cutoff)
        dates = [metrics["available_at"]]
        if revision is not None:
            dates.append(git(["show", "-s", "--format=%cI", revision], folder))
        if any(dt.datetime.fromisoformat(value) > until for value in dates):
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise FinalizeError("Player analysis requires an offset-aware evidence cutoff after its sources") from exc


def order(meta, kind):
    keys = ORDER[kind]
    extras = [k for k in meta if k not in keys]
    ordered = [k for k in keys if k in meta and k not in ("sha256", "qa")] + extras
    ordered += [k for k in keys if k in ("sha256", "qa") and k in meta]
    return {k: meta[k] for k in ordered}


def serialize(meta):
    return json.dumps(meta, indent=2, ensure_ascii=False) + "\n"


def write_atomic(path, text):
    data = text if isinstance(text, bytes) else text.encode("utf-8")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".metadata-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def check(folder):
    """Verify an existing archive without writing."""
    kind = kind_of(folder)
    path = folder / "metadata.json"
    if not path.is_file():
        raise FinalizeError(f"No metadata.json: {folder}")
    meta = json.loads(path.read_text(encoding="utf-8"))
    verify(folder, meta, kind)
    require_edition_fields(meta, kind, json.loads((folder / "metrics.json").read_text(encoding="utf-8")))
    return kind


def finalize(folder, fields, edition="original", repo=REPO):
    kind = kind_of(folder)
    if edition == "reconstructed" or fields.get("edition") == "reconstructed":
        raise FinalizeError("The finalizer creates only original and revised editions; legacy 'reconstructed' editions are verify-only")
    if edition not in ("original", "revised"):
        raise FinalizeError(f"Unsupported edition: {edition}")
    # Per-kind spellings: the CLI flags are kind-neutral aliases.
    for alias, name in (("previous_revision", PREVIOUS[kind]), ("knowledge_cutoff", CUTOFF[kind])):
        if alias in fields and alias != name:
            fields = {(name if k == alias else k): v for k, v in fields.items()}
    computed = hashes(folder)
    metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    check_metrics_shape(metrics, kind)
    path = folder / "metadata.json"
    info = repo_info(folder)
    existing = None
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            existing = {}
    elif info and git(["ls-tree", "-r", "--name-only", "HEAD", "--", info[1]], info[0]):
        raise FinalizeError("metadata.json is missing but this archive is tracked at HEAD; a published archive can only be replaced through a revised edition (restore metadata.json first)")

    if kind == "week":
        base = {"week": folder.name, "source_revision": metrics.get("source_revision")}
        if metrics.get("knowledge_cutoff"):
            base["knowledge_cutoff"] = metrics["knowledge_cutoff"]
    else:
        base = {"match_id": folder.name, "source_revision": metrics.get("source_revision"),
                "recording_sha256": metrics.get("recording_sha256"), "publication_scope": "team_only"}
    if kind == "match" and "player_analysis" in metrics:
        base["publication_scope"] = "team_and_hs11_players"
        cutoff = fields.get("evidence_cutoff") or (existing or {}).get("evidence_cutoff")
        if not cutoff and metrics["player_analysis"]["evidence_revision"] is None:
            cutoff = dt.datetime.now(dt.timezone.utc).isoformat()
            fields = {**fields, "evidence_cutoff": cutoff}
        validate_player_analysis(folder, metrics, cutoff)
        base["player_analysis_sha256"] = player_analysis_digest(metrics["player_analysis"])
        if metrics["player_analysis"]["evidence_revision"] is not None:
            verify_recording_evidence(info, metrics, folder)
    reserved = {**base, "sha256": computed}
    for key in RESERVED[kind] & fields.keys():
        if key not in reserved or fields[key] != reserved[key]:
            raise FinalizeError(f"Supplied {key} disagrees with the archived files")
    if kind == "week" and metrics.get("knowledge_cutoff") and fields.get("knowledge_cutoff") not in (None, metrics["knowledge_cutoff"]):
        raise FinalizeError("Supplied knowledge_cutoff disagrees with the one embedded in metrics.json")
    if "original_revision" in fields and not fields["original_revision"]:
        raise FinalizeError("original_revision cannot be cleared")

    if existing is not None and existing.get("sha256") == computed:
        verify(folder, existing, kind)
        require_edition_fields(existing, kind, metrics)
        return "unchanged"

    meta = {**base, "edition": edition, **{k: v for k, v in fields.items() if k not in RESERVED[kind]}}
    meta["edition"] = edition
    meta.setdefault("generated_at", dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    skill = meta.setdefault("authoring_skill", SKILLS[kind])
    if "authoring_skill_revision" not in meta:
        rev = git(["log", "-1", "--format=%H", "--", skill], repo)
        if not rev:
            raise FinalizeError("authoring_skill_revision not given and not derivable from git")
        meta["authoring_skill_revision"] = rev
    check_commit(meta["authoring_skill_revision"], "authoring_skill_revision")

    prev = PREVIOUS[kind]
    if existing is not None and edition != "revised":
        raise FinalizeError("metadata.json exists with different content hashes; refusing to overwrite without --edition revised")
    if edition == "revised":
        if existing is None:
            raise FinalizeError("A revised edition replaces an existing archive; no metadata.json found")
        require_edition_fields(meta, kind, metrics)
        if not info:
            raise FinalizeError("A revised edition must be finalized inside the git repository holding the previous edition")
        prev_meta = check_archive_commit(info, meta[prev], prev)
        if prev_meta.get("sha256") != existing.get("sha256"):
            raise FinalizeError(f"{prev} does not hold the current on-disk prior edition (sha256 entries differ)")
        old_original = prev_meta.get("original_revision")
        if old_original:
            if meta.get("original_revision", old_original) != old_original:
                raise FinalizeError("An existing original_revision cannot be replaced")
            meta["original_revision"] = old_original
        elif meta.get("original_revision"):
            check_archive_commit(info, meta["original_revision"], "original_revision")
        # Frozen evidence: metrics.json stays byte-identical unless a weekly revision only adds top-level keys
        # or the documented match recording-evidence path applies.
        frozen = commit_file(info, meta[prev], "metrics.json")
        recording_changed = kind == "match" and recording_fully_changed(prev_meta.get("recording_sha256"), metrics.get("recording_sha256"))
        if frozen != (folder / "metrics.json").read_bytes():
            if not (kind == "week" and strictly_additive(frozen, (folder / "metrics.json").read_bytes())):
                if kind == "match" and "player_analysis" in metrics:
                    prior_team = _exact_json(frozen)
                    new_team = _exact_json((folder / "metrics.json").read_bytes())
                    prior_team.pop("player_analysis", None)
                    del new_team["player_analysis"]
                    if metrics["player_analysis"]["evidence_revision"] is None:
                        # The base revision describes the feed, not an intermediate evidence commit.
                        prior_team.pop("source_revision", None)
                        new_team.pop("source_revision", None)
                    if not recording_changed and not _same(prior_team, new_team):
                        raise FinalizeError("A player revision may change only the reviewed player extension")
                elif not recording_changed:
                    raise FinalizeError("A revised edition must keep metrics.json byte-identical to the previous edition (a weekly one may only add new top-level keys)")
                if "player_analysis" not in metrics or metrics["player_analysis"]["evidence_revision"] is not None:
                    verify_recording_evidence(info, metrics, folder)
    meta["sha256"] = computed
    meta = order(meta, kind)
    verify(folder, meta, kind)

    if hashes(folder) != computed:
        raise FinalizeError("Archive files changed while finalizing; nothing written")
    prior = path.read_bytes() if path.is_file() else None
    write_atomic(path, serialize(meta))
    # Read-back: re-parse what is on disk and re-verify every hash and invariant; restore the prior metadata on failure.
    try:
        back = json.loads(path.read_text(encoding="utf-8"))
        if back != meta:
            raise FinalizeError("Read-back metadata differs from what was written")
        verify(folder, back, kind)
    except Exception as exc:
        if prior is None:
            path.unlink(missing_ok=True)
        else:
            write_atomic(path, prior)
        raise FinalizeError(f"Read-back failed (prior metadata restored): {exc}") from exc
    return "written"


def load_fields(args):
    fields = {}
    if args.fields:
        fields = json.loads(Path(args.fields).read_text(encoding="utf-8"))
        if not isinstance(fields, dict):
            raise FinalizeError("--fields must contain a JSON object")
    flags = {"editorial_reason": args.editorial_reason, "corrections": args.correction or None,
             "qa": json.loads(args.qa) if args.qa else None, "knowledge_cutoff": args.knowledge_cutoff,
             "evidence_cutoff": args.evidence_cutoff, "checked_at": args.checked_at,
             "generated_at": args.generated_at, "authoring_skill": args.authoring_skill,
             "authoring_skill_revision": args.authoring_skill_revision, "previous_revision": args.previous_revision,
             "original_revision": args.original_revision,
             "approved_source_commit": args.approved_source_commit}
    fields.update({k: v for k, v in flags.items() if v is not None})
    return fields


def archive_folders(root):
    found = []
    for top, name in (("reports", r"\d{4}-W\d{2}"), ("match-reviews", r"\d+")):
        found += sorted(p for p in (root / top).glob("*/*")
                        if p.is_dir() and re.fullmatch(r"\d{4}-\d{2}", p.parent.name) and re.fullmatch(name, p.name))
    return found


def same_numeric_value(a, b):
    """Compare exact parsed JSON values, allowing equivalent numeric spellings."""
    from decimal import Decimal
    if type(a) in (int, Decimal) and type(b) in (int, Decimal):
        return Decimal(a) == Decimal(b)
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same_numeric_value(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same_numeric_value(x, y) for x, y in zip(a, b))
    return a == b


def validate_report_source(root, folder, fields):
    """Check a new data snapshot against main, without the retired publisher."""
    kind = kind_of(folder)
    metrics = _exact_json((folder / "metrics.json").read_bytes())
    rev = metrics.get("source_revision")
    skill = fields.get("authoring_skill_revision")
    for value in (rev, skill):
        if not is_commit(root, value) or subprocess.run(
                ["git", "merge-base", "--is-ancestor", value, "HEAD"],
                cwd=root, capture_output=True).returncode:
            raise FinalizeError("Report source and authoring skill must be pinned to main")
    cutoff = dt.datetime.fromisoformat(fields[CUTOFF[kind]])
    if cutoff.utcoffset() is None:
        raise FinalizeError("Report cutoff must have a timezone")
    def source(path):
        value = git(["show", f"{rev}:{path}"], root)
        if value is None:
            raise FinalizeError("Pinned report source is missing")
        return _exact_json(value)
    if kind == "week":
        expected = source(f"data/analytics/history/{folder.parent.name}/{folder.name}.json")
        if not {"teams", "cutoff_exclusive"} <= metrics.keys() or any(
                k in metrics and not same_numeric_value(metrics[k], v) for k, v in expected.items()):
            raise FinalizeError("Weekly metrics differ from pinned league snapshot")
    else:
        mid = folder.name
        team = source(f"data/analytics/video/matches/{mid}.json")
        if not _same({k: v for k, v in metrics.items() if k not in
                      ("source_revision", "recording_sha256", "player_analysis")}, team):
            raise FinalizeError("Match metrics differ from pinned analytics")
        if not _same(metrics.get("recording_sha256"), team.get("source_sha256")):
            raise FinalizeError("Recording hashes differ from pinned analytics")
        if dt.datetime.fromisoformat(team["available_at"]) > cutoff:
            raise FinalizeError("Recording was unavailable at report cutoff")
        recon = source("data/analytics/video/reconciliation.json")
        current = source("data/analytics/video/current.json")
        if mid in current.get("quarantined_match_ids", []) or not any(
                x.get("match_id") == mid and x.get("state") == "verified"
                for x in recon["matches"]):
            raise FinalizeError("Pinned recording is not verified")
        # root is the detached PR-base checkout: do not publish a new snapshot
        # of evidence that has since been held, even when its old pin was valid.
        from recording_aggregate import usable_ids
        usable = usable_ids(root / "data/analytics/video")
        if usable is None or mid not in usable:
            raise FinalizeError("Recording is quarantined or not verified at PR base")
        extension = metrics.get("player_analysis")
        if extension is not None and extension.get("evidence_revision") is None:
            path = f"data/analytics/video/player-analysis/{mid}.json"
            if not _same(extension, source(path)):
                raise FinalizeError("Player analysis differs from pinned independent data product")
            changed = git(["log", "-1", "--format=%cI", rev, "--", path], root)
            if not changed or dt.datetime.fromisoformat(changed) > cutoff:
                raise FinalizeError("Player data product was unavailable at report cutoff")


def check_pr(root, base):
    """Finalize changed report archives against their prior edition in ordinary read-only CI.

    Authors without a checkout supply metadata fields in metadata.json. The CI
    log returns computed metadata; they commit it to the same PR, then normal
    exact-head CI validates and Pages deploys after merge. No bot writes or secrets.
    """
    root = Path(root).resolve()
    if not is_commit(root, base):
        raise FinalizeError("PR base must be an available commit")
    changes = subprocess.run(["git", "diff", "--name-only", "-z", f"{base}...HEAD"],
                             cwd=root, check=True, capture_output=True).stdout.decode("utf-8").split("\0")
    folders = sorted({str(Path(path).parent) for path in changes if re.fullmatch(
        r"(?:reports/\d{4}-\d{2}/\d{4}-W\d{2}|match-reviews/\d{4}-\d{2}/\d+)/[^/]+", path)})
    if not folders:
        return 0
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        wt = Path(tmp) / "base"
        subprocess.run(["git", "worktree", "add", "--detach", "--quiet", str(wt), base],
                       cwd=root, check=True, capture_output=True)
        try:
            for rel in folders:
                original = root / rel
                folder = wt / rel
                kind = kind_of(folder)
                for name in (*ARCHIVE_FILES, "metadata.json"):
                    p = original / name
                    if p.is_symlink() or not p.is_file():
                        raise FinalizeError(f"Missing regular archive file: {rel}/{name}")
                proposed = json.loads((original / "metadata.json").read_bytes())
                if not isinstance(proposed, dict):
                    raise FinalizeError("Report metadata must be an object")
                fields = {k: v for k, v in proposed.items() if k not in RESERVED[kind]}
                for key in ("generated_at", "authoring_skill_revision", CUTOFF[kind]):
                    if not fields.get(key):
                        raise FinalizeError(f"Report metadata needs {key}")
                prior = (folder / "metrics.json").read_bytes() if (folder / "metrics.json").is_file() else None
                folder.mkdir(parents=True, exist_ok=True)
                for name in ARCHIVE_FILES:
                    (folder / name).write_bytes((original / name).read_bytes())
                if prior != (folder / "metrics.json").read_bytes():
                    validate_report_source(wt, folder, fields)
                finalize(folder, fields, fields.get("edition", "original"), repo=wt)
                computed = json.loads((folder / "metadata.json").read_bytes())
                if not _same(proposed, computed):
                    # Metadata is already public on this PR. Do not write to its branch from CI.
                    print(f"FINALIZED_METADATA {rel}/metadata.json")
                    print(serialize(computed), end="")
                    print("END_FINALIZED_METADATA")
                    failed = True
                else:
                    print(f"OK report edition {rel}")
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                           cwd=root, check=True, capture_output=True)
    if failed:
        print("Commit the computed metadata above to the same PR, then recheck.", file=sys.stderr)
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", nargs="?", help="reports/<season>/<YYYY-Www> or match-reviews/<season>/<match_id>")
    ap.add_argument("--prepare-player-analysis", metavar="TRACKED_EVIDENCE_DIRECTORY",
                    help="write the verified player and rotation calculator outputs into this match's metrics.json")
    ap.add_argument("--evidence-revision", help="full commit of reviewed action and rotation inputs")
    ap.add_argument("--check-pr", metavar="BASE_SHA", help="finalize and verify changed report editions in ordinary PR CI")
    ap.add_argument("--check", action="store_true", help="verify only; write nothing")
    ap.add_argument("--all", action="store_true", help="with --check, verify every archive under --root")
    ap.add_argument("--root", default=str(REPO), help="repository root for --all (default: this repository)")
    ap.add_argument("--fields", help="JSON file of author-supplied metadata fields")
    ap.add_argument("--edition", default="original", help="original (default) or revised; legacy reconstructed is verify-only")
    ap.add_argument("--editorial-reason")
    ap.add_argument("--correction", action="append", help="repeatable")
    ap.add_argument("--previous-revision", help="git commit holding the prior edition (required for revised)")
    ap.add_argument("--original-revision")
    ap.add_argument("--approved-source-commit")
    ap.add_argument("--knowledge-cutoff", help="weekly reports")
    ap.add_argument("--evidence-cutoff", help="match reviews")
    ap.add_argument("--checked-at")
    ap.add_argument("--generated-at")
    ap.add_argument("--authoring-skill")
    ap.add_argument("--authoring-skill-revision")
    ap.add_argument("--qa", help="QA record as a JSON object")
    args = ap.parse_args(argv)
    try:
        if args.check_pr:
            return check_pr(Path(args.root), args.check_pr)
        if args.prepare_player_analysis or args.evidence_revision:
            if not (args.prepare_player_analysis and args.folder) or args.check or args.all:
                raise FinalizeError("Preparing player analysis requires a folder and evidence directory")
            folder = Path(args.folder)
            if kind_of(folder) != "match":
                raise FinalizeError("Player analysis belongs in a match review")
            path = folder / "metrics.json"
            if args.evidence_revision is None:
                top = folder.resolve().parents[2]
                source = top / "data/analytics/video/matches" / (folder.name + ".json")
                metrics = json.loads(source.read_bytes())
                metrics["source_revision"] = git(["rev-parse", "HEAD"], top)
                metrics["recording_sha256"] = metrics["source_sha256"]
            else:
                metrics = json.loads(path.read_text(encoding="utf-8"))
            metrics["player_analysis"] = player_analysis(folder, metrics, args.prepare_player_analysis, args.evidence_revision, bind=args.evidence_revision is None)
            write_atomic(path, serialize(metrics))
            return 0
        if args.all:
            if not args.check:
                raise FinalizeError("--all requires --check")
            folders = archive_folders(Path(args.root))
        elif args.folder:
            folders = [Path(args.folder)]
        else:
            raise FinalizeError("Give a folder, or --check --all")
        failed = 0
        for folder in folders:
            try:
                if args.check:
                    check(folder)
                    print(f"OK {folder}")
                else:
                    print(f"{finalize(folder, load_fields(args), args.edition)} {folder}")
            except (FinalizeError, ValueError, KeyError, OSError) as exc:
                failed += 1
                print(f"FAIL {folder}: {exc}", file=sys.stderr)
        return 1 if failed else 0
    except FinalizeError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
