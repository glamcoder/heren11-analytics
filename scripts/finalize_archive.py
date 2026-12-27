"""Deterministic archive verifier and metadata writer for weekly reports and match reviews.

Standard library only. Report documents contain editorial, metrics and metadata.
Historical archives remain verifiable through the legacy directory interface.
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
from decimal import Decimal
from pathlib import Path

from report_verify import verify_files, verify_match, verify_week
import report_storage
import storage

REPO = Path(__file__).resolve().parent.parent
SKILLS = {"week": ".claude/skills/weekly-championship-intelligence/SKILL.md",
          "match": ".claude/skills/post-match-review/SKILL.md"}
ORDER = {
    "week": ["week", "edition", "source_revision", "knowledge_cutoff", "checked_at", "generated_at",
             "previous_revision", "approved_source_commit", "editorial_reason", "original_revision",
             "corrections", "authoring_skill", "authoring_skill_revision", "qa"],
    "match": ["match_id", "source_revision", "recording_sha256", "publication_scope", "generated_at",
              "edition", "evidence_cutoff", "authoring_skill", "authoring_skill_revision",
              "previous_report_revision", "editorial_reason", "corrections", "qa"],
}
RESERVED = {"week": {"week", "source_revision"},
            "match": {"match_id", "source_revision", "recording_sha256", "publication_scope"}}
PREVIOUS = {"week": "previous_revision", "match": "previous_report_revision"}
CUTOFF = {"week": "knowledge_cutoff", "match": "evidence_cutoff"}
SHA1 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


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


def git(args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def commit_file(top, rel, rev, name):
    """Bytes of <rel>/<name> at commit rev, or None."""
    document = report_storage.document_path(rel)
    r = subprocess.run(["git", "show", f"{rev}:{document}"], cwd=top, capture_output=True)
    if r.returncode == 0 and name in ("editorial.json", "metrics.json", "metadata.json"):
        return report_storage.section_bytes(r.stdout)[name.removesuffix(".json")]
    r = subprocess.run(["git", "show", f"{rev}:{rel}/{name}"], cwd=top, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def repo_info(folder):
    """Return (repo top, folder path relative to it) when inside a git work tree, else None."""
    top = git(["rev-parse", "--show-toplevel"], folder)
    if not top:
        return None
    return Path(top), folder.resolve().relative_to(Path(top).resolve()).as_posix()


def is_commit(top, rev):
    """True only when rev is a full 40-char hash naming an existing commit."""
    return (bool(SHA1.fullmatch(str(rev or "")))
            and git(["cat-file", "-t", rev], top) == "commit"
            and git(["rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"], top) == rev)


def check_commit(rev, label):
    if not SHA1.fullmatch(str(rev or "")):
        raise FinalizeError(f"{label} must be a full 40-character git commit hash")


def hex64_map(value):
    return isinstance(value, dict) and bool(value) and all(
        isinstance(k, str) and isinstance(v, str) and HEX64.fullmatch(v) for k, v in value.items())


def recording_fully_changed(old, new):
    return hex64_map(old) and hex64_map(new) and old.keys() == new.keys() and old != new


def _exact_json(raw):
    return json.loads(raw, parse_float=Decimal, parse_int=int, parse_constant=lambda c: ("const", c))


def _same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def same_numeric_value(a, b):
    if type(a) in (int, Decimal) and type(b) in (int, Decimal):
        return Decimal(a) == Decimal(b)
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same_numeric_value(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same_numeric_value(x, y) for x, y in zip(a, b))
    return a == b


def strictly_additive(old_bytes, new_bytes):
    """True when every top-level key of prior metrics.json stays exact and equal in new metrics.json."""
    try:
        old = _exact_json(old_bytes)
        new = _exact_json(new_bytes)
    except ValueError:
        return False
    return isinstance(old, dict) and isinstance(new, dict) and all(k in new and _same(old[k], new[k]) for k in old)


def check_metrics_shape(metrics, kind):
    if not isinstance(metrics, dict):
        raise FinalizeError("metrics.json must contain a JSON object")
    if kind == "match":
        if not isinstance(metrics.get("recording_sha256"), dict):
            raise FinalizeError("match metrics.json needs a recording_sha256 object")
        if not isinstance(metrics.get("official_result"), list):
            raise FinalizeError("match metrics.json needs an official_result list")


def require_edition_fields(meta, kind, metrics=None):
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


def check_archive_commit(top, rel, rev, label):
    check_commit(rev, label)
    if not is_commit(top, rev):
        raise FinalizeError(f"{label} {rev} is not a commit in this repository")
    raw = commit_file(top, rel, rev, "metadata.json")
    # Early weekly editions stored identity in analysis.json. Only an original
    # reference can use this format. A preceding edition still needs metadata.
    if raw is None and label == "original_revision" and Path(rel).parts[0] == "reports":
        try:
            analysis = json.loads(commit_file(top, rel, rev, "analysis.json") or b"null")
            metrics = json.loads(commit_file(top, rel, rev, "metrics.json") or b"null")
        except ValueError as exc:
            raise FinalizeError(f"{label} {rev} holds unreadable legacy weekly data") from exc
        if (isinstance(analysis, dict) and isinstance(metrics, dict)
                and analysis.get("week") == Path(rel).name
                and analysis.get("sections") and commit_file(top, rel, rev, "report.html")
                and SHA1.fullmatch(str(analysis.get("source_revision")))
                and analysis["source_revision"] == metrics.get("source_revision")):
            return {"week": analysis["week"], "source_revision": analysis["source_revision"]}
    if raw is None:
        raise FinalizeError(f"{label} {rev} is not a commit whose tree contains {rel}/metadata.json")
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise FinalizeError(f"{label} {rev} holds unreadable metadata.json") from exc


def _check_match_metrics_revision(top, rel, prev_rev, prev_meta, prior_metrics_bytes, folder, metrics, *, allow_reformatted=False):
    new_bytes = (folder / "metrics.json").read_bytes()
    if prior_metrics_bytes == new_bytes or (allow_reformatted and
            _same(_exact_json(prior_metrics_bytes), _exact_json(new_bytes))):
        return
    recording_changed = recording_fully_changed(prev_meta.get("recording_sha256"), metrics.get("recording_sha256"))
    if "player_analysis" in metrics:
        prior_team = _exact_json(prior_metrics_bytes)
        new_team = _exact_json(new_bytes)
        prior_team.pop("player_analysis", None)
        del new_team["player_analysis"]
        if metrics["player_analysis"].get("evidence_revision") is None:
            prior_team.pop("source_revision", None)
            new_team.pop("source_revision", None)
        if not recording_changed and not _same(prior_team, new_team):
            raise FinalizeError("A player revision may change only the reviewed player extension")
    elif not recording_changed:
        raise FinalizeError("A revised edition must keep metrics.json byte-identical to the previous edition (a weekly one may only add new top-level keys)")


def player_available_at(root, rev, season, mid, player, cutoff):
    """Trace the uninterrupted published value back to the cutoff, across layouts."""
    folder = f"data/{season}/matches/{mid}"
    modern = f"{folder}/statistics.json"
    legacy = f"data/analytics/video/player-analysis/{mid}.json"

    def comparable(value):
        if isinstance(value, dict) and value.get("evidence_directory") == f"recordings/player-evidence/{season}/{mid}":
            return {**value, "evidence_directory": folder}
        return value

    expected = comparable(player)
    history = git(["log", "--first-parent", "--format=%H %cI", rev, "--", modern, legacy], root)
    for entry in (history or "").splitlines():
        commit, timestamp = entry.split()
        raw = subprocess.run(["git", "show", f"{commit}:{modern}"], cwd=root, capture_output=True)
        if raw.returncode == 0:
            previous = _exact_json(raw.stdout).get("player_analysis")
        else:
            raw = subprocess.run(["git", "show", f"{commit}:{legacy}"], cwd=root, capture_output=True)
            if raw.returncode:
                return False
            previous = _exact_json(raw.stdout)
        if not _same(comparable(previous), expected):
            return False
        if dt.datetime.fromisoformat(timestamp) <= cutoff:
            return True
    return False


def validate_report_source(root, folder, fields, *, base="HEAD"):
    """Verify pinned metrics.json matches the repository source snapshot at source_revision."""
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

    def source(path, at=rev):
        r = subprocess.run(["git", "show", f"{at}:{path}"], cwd=root, capture_output=True)
        if r.returncode != 0:
            raise FinalizeError(f"Pinned report source is missing: {path}")
        return _exact_json(r.stdout)

    if kind == "week":
        expected = source(f"data/analytics/history/{folder.parent.name}/{folder.name}.json")
        if not {"teams", "cutoff_exclusive"} <= metrics.keys() or any(
                k in metrics and not same_numeric_value(metrics[k], v) for k, v in expected.items()):
            raise FinalizeError("Weekly metrics differ from pinned league snapshot")
    else:
        mid = folder.name
        statistics_path = f"data/{folder.parent.name}/matches/{mid}/statistics.json"
        modern = subprocess.run(["git", "cat-file", "-e", f"{rev}:{statistics_path}"], cwd=root, capture_output=True).returncode == 0
        statistics = source(statistics_path) if modern else None
        team = statistics["team"] if modern else source(f"data/analytics/video/matches/{mid}.json")
        if not _same({k: v for k, v in metrics.items() if k not in
                      ("source_revision", "recording_sha256", "player_analysis")}, team):
            raise FinalizeError("Match metrics differ from pinned analytics")
        if not _same(metrics.get("recording_sha256"), team.get("source_sha256")):
            raise FinalizeError("Recording hashes differ from pinned analytics")
        if dt.datetime.fromisoformat(team["available_at"]) > cutoff:
            raise FinalizeError("Recording was unavailable at report cutoff")
        recon = source("data/analytics/video/reconciliation.json")
        if not any(x.get("match_id") == mid and x.get("state") == "verified" for x in recon.get("matches", [])):
            raise FinalizeError("Pinned recording is not verified")
        # Also verify the match is still verified (not held) at the PR base branch.
        base_recon = source("data/analytics/video/reconciliation.json", at=base)
        if not any(x.get("match_id") == mid and x.get("state") == "verified" for x in base_recon.get("matches", [])):
            raise FinalizeError("Recording is not verified at PR base")
        extension = metrics.get("player_analysis")
        if extension is not None and extension.get("evidence_revision") is None:
            path = statistics_path if modern else f"data/analytics/video/player-analysis/{mid}.json"
            player = statistics["player_analysis"] if modern else source(path)
            if modern:
                # A source-only push can precede regeneration. Check the pinned tree,
                # never the possibly newer evidence in the local working copy.
                bound = {}
                for name in storage.PLAYER_INPUTS:
                    rel = Path(path).parent / name
                    blob = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=root, capture_output=True)
                    bound[name] = hashlib.sha256(blob.stdout).hexdigest() if blob.returncode == 0 else None
                if statistics.get("player_inputs") != bound:
                    raise FinalizeError("Stale player inputs at pinned revision")
            if not _same(extension, player):
                raise FinalizeError("Player analysis differs from pinned independent data product")
            if not player_available_at(root, rev, folder.parent.name, mid, player, cutoff):
                raise FinalizeError("Player data product was unavailable at report cutoff")


def order(meta, kind):
    keys = ORDER[kind]
    extras = [k for k in meta if k not in keys]
    ordered = [k for k in keys if k in meta and k != "qa"] + extras
    if "qa" in meta:
        ordered.append("qa")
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
    folder = Path(folder)
    if folder.suffix == ".json":
        with tempfile.TemporaryDirectory() as tmp:
            rel = report_storage.legacy_path(folder.relative_to(folder.parents[3]))
            return check(report_storage.unpack(folder, Path(tmp) / rel))
    kind = kind_of(folder)
    path = folder / "metadata.json"
    if not path.is_file():
        raise FinalizeError(f"No metadata.json: {folder}")
    meta = json.loads(path.read_text(encoding="utf-8"))
    verify(folder, meta, kind)
    require_edition_fields(meta, kind, json.loads((folder / "metrics.json").read_text(encoding="utf-8")))
    return kind


def finalize(folder, fields, edition="original", repo=REPO, *, _info=None):
    """Local convenience tool: write and verify archive metadata."""
    folder = Path(folder)
    if folder.suffix == ".json":
        folder = folder.resolve()
        top = folder.parents[3]
        rel = report_storage.legacy_path(folder.relative_to(top))
        with tempfile.TemporaryDirectory() as tmp:
            legacy = report_storage.unpack(folder, Path(tmp) / rel)
            sections = report_storage.read_document(folder)
            if not json.loads(sections["metadata"]):
                (legacy / "metadata.json").unlink()
            outcome = finalize(legacy, fields, edition, repo=top, _info=(top, rel.as_posix()))
            if outcome == "written":
                sections["metadata"] = (legacy / "metadata.json").read_bytes()
                write_atomic(folder, report_storage.combine(sections))
            return outcome
    kind = kind_of(folder)
    if edition == "reconstructed" or fields.get("edition") == "reconstructed":
        raise FinalizeError("The finalizer creates only original and revised editions; legacy 'reconstructed' editions are verify-only")
    if edition not in ("original", "revised"):
        raise FinalizeError(f"Unsupported edition: {edition}")
    for alias, name in (("previous_revision", PREVIOUS[kind]), ("knowledge_cutoff", CUTOFF[kind])):
        if alias in fields and alias != name:
            fields = {(name if k == alias else k): v for k, v in fields.items()}
    try:
        verify_files(folder, "" if kind == "week" else "match ", allow_editorial=True)
    except ValueError as exc:
        raise FinalizeError(str(exc)) from exc
    metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    check_metrics_shape(metrics, kind)

    path = folder / "metadata.json"
    info = _info or repo_info(folder)
    existing = None
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            existing = {}

    if kind == "week":
        base = {"week": folder.name, "source_revision": metrics.get("source_revision")}
        if metrics.get("knowledge_cutoff"):
            base["knowledge_cutoff"] = metrics["knowledge_cutoff"]
    else:
        base = {"match_id": folder.name, "source_revision": metrics.get("source_revision"),
                "recording_sha256": metrics.get("recording_sha256"),
                "publication_scope": "team_and_hs11_players" if "player_analysis" in metrics else "team_only"}
    for key in RESERVED[kind] & fields.keys():
        if key not in base or fields[key] != base[key]:
            raise FinalizeError(f"Supplied {key} disagrees with the archived files")
    if kind == "week" and metrics.get("knowledge_cutoff") and fields.get("knowledge_cutoff") not in (None, metrics["knowledge_cutoff"]):
        raise FinalizeError("Supplied knowledge_cutoff disagrees with the one embedded in metrics.json")
    if "original_revision" in fields and not fields["original_revision"]:
        raise FinalizeError("original_revision cannot be cleared")

    if existing is not None and edition != "revised":
        verify(folder, existing, kind)
        require_edition_fields(existing, kind, metrics)
        if all(existing.get(k) == v for k, v in fields.items() if k != "generated_at"):
            return "unchanged"
        raise FinalizeError("metadata.json already exists; refusing to overwrite without --edition revised")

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

    if edition == "revised":
        if existing is None:
            raise FinalizeError("A revised edition replaces an existing archive; no metadata.json found")
        require_edition_fields(meta, kind, metrics)
        if not info:
            raise FinalizeError("A revised edition must be finalized inside the git repository holding the previous edition")
        top, rel = info
        prev_key = PREVIOUS[kind]
        prev_meta = check_archive_commit(top, rel, meta[prev_key], prev_key)
        old_original = prev_meta.get("original_revision")
        if old_original:
            if meta.get("original_revision", old_original) != old_original:
                raise FinalizeError("An existing original_revision cannot be replaced")
            meta["original_revision"] = old_original
        elif meta.get("original_revision"):
            check_archive_commit(top, rel, meta["original_revision"], "original_revision")
        frozen = commit_file(top, rel, meta[prev_key], "metrics.json")
        if frozen is not None:
            if kind == "week":
                if frozen != (folder / "metrics.json").read_bytes() and not strictly_additive(frozen, (folder / "metrics.json").read_bytes()):
                    raise FinalizeError("A revised edition must keep metrics.json byte-identical to the previous edition (a weekly one may only add new top-level keys)")
            else:
                _check_match_metrics_revision(top, rel, meta[prev_key], prev_meta, frozen, folder, metrics,
                                              allow_reformatted=_info is not None)

    meta = order(meta, kind)
    verify(folder, meta, kind)
    prior = path.read_bytes() if path.is_file() else None
    write_atomic(path, serialize(meta))
    try:
        back = json.loads(path.read_text(encoding="utf-8"))
        verify(folder, back, kind)
    except Exception as exc:
        if prior is None:
            path.unlink(missing_ok=True)
        else:
            write_atomic(path, prior)
        raise FinalizeError(f"Read-back failed (prior metadata restored): {exc}") from exc
    return "written"


def check_pr(root, base):
    """Single-pass PR validation for changed report and match-review archives."""
    root = Path(root).resolve()
    if not is_commit(root, base):
        raise FinalizeError("PR base must be an available commit")
    changes = subprocess.run(["git", "diff", "--name-only", "-z", f"{base}...HEAD"],
                             cwd=root, check=True, capture_output=True).stdout.decode("utf-8").split("\0")
    folders = set()
    for path in changes:
        if report_storage.DOCUMENT_RE.fullmatch(path):
            folders.add(report_storage.legacy_path(path).as_posix())
        elif report_storage.LEGACY_RE.fullmatch(str(Path(path).parent)):
            folders.add(str(Path(path).parent))
    with tempfile.TemporaryDirectory() as tmp:
        return _check_pr_folders(root, base, sorted(folders), Path(tmp))


def _check_pr_folders(root, base, folders, tmp):
    if not folders:
        return 0
    for rel in folders:
        document = root / report_storage.document_path(rel)
        folder = root / rel
        if document.exists() or document.is_symlink():
            if folder.exists():
                raise FinalizeError(f"Duplicate archive: {rel}")
            folder = report_storage.unpack(document, tmp / rel)
            # Migration preserves the three authoritative objects exactly. Existing HTML
            # and Markdown remain accessible through their original Git commits.
            previous_doc = subprocess.run(["git", "cat-file", "-e", f"{base}:{report_storage.document_path(rel)}"], cwd=root, capture_output=True).returncode == 0
            old_sections = {key: commit_file(root, rel, base, f"{key}.json") for key in report_storage.SECTIONS}
            if not previous_doc and all(old_sections.values()) and all(
                    _same(_exact_json(raw), _exact_json((folder / f"{key}.json").read_bytes()))
                    for key, raw in old_sections.items()):
                check(folder)
                print(f"OK report migration {rel}")
                continue
        kind = kind_of(folder)
        meta_p = folder / "metadata.json"
        if meta_p.is_symlink() or not meta_p.is_file():
            raise FinalizeError(f"Missing regular archive file: {rel}/metadata.json")
        try:
            verify_files(folder, "" if kind == "week" else "match ", allow_editorial=True)
        except ValueError as exc:
            raise FinalizeError(str(exc)) from exc
        meta = json.loads((folder / "metadata.json").read_bytes())
        if not isinstance(meta, dict):
            raise FinalizeError("Report metadata must be an object")
        for key in ("generated_at", "authoring_skill_revision", CUTOFF[kind]):
            if not meta.get(key):
                raise FinalizeError(f"Report metadata needs {key}")
        check_commit(meta["authoring_skill_revision"], "authoring_skill_revision")
        metrics_bytes = (folder / "metrics.json").read_bytes()
        metrics = json.loads(metrics_bytes)
        check_metrics_shape(metrics, kind)
        verify(folder, meta, kind)
        require_edition_fields(meta, kind, metrics)

        prior_meta_raw = commit_file(root, rel, base, "metadata.json")
        prior_metrics_raw = commit_file(root, rel, base, "metrics.json")
        unchanged_metrics = prior_metrics_raw is not None and (
            prior_metrics_raw == metrics_bytes or (document.is_file() and
                _same(_exact_json(prior_metrics_raw), _exact_json(metrics_bytes))))
        if prior_meta_raw is not None or prior_metrics_raw is not None:
            if meta.get("edition") != "revised":
                raise FinalizeError(f"{rel} already exists at base; updating it requires edition='revised'")
            prev_meta = check_archive_commit(root, rel, meta[PREVIOUS[kind]], PREVIOUS[kind])
            base_meta = json.loads(prior_meta_raw) if prior_meta_raw is not None else {}
            for previous in (prev_meta, base_meta):
                if previous.get("original_revision") and meta.get("original_revision") != previous["original_revision"]:
                    raise FinalizeError("An existing original_revision cannot be replaced")
            if meta.get("original_revision"):
                check_archive_commit(root, rel, meta["original_revision"], "original_revision")
            if prior_metrics_raw is not None and not unchanged_metrics:
                if kind == "week":
                    if not strictly_additive(prior_metrics_raw, metrics_bytes):
                        raise FinalizeError(f"{rel}/metrics.json must keep existing keys unchanged in a revised weekly edition")
                else:
                    _check_match_metrics_revision(root, rel, meta[PREVIOUS[kind]], prev_meta, prior_metrics_raw, folder, metrics,
                                                  allow_reformatted=document.is_file())
        if not unchanged_metrics:
            validate_report_source(root, folder, meta, base=base)
        print(f"OK report edition {rel}")
    return 0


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
    found = report_storage.legacy_folders(root)
    for folder in found:
        if (root / report_storage.document_path(folder.relative_to(root))).exists():
            raise FinalizeError(f"Duplicate report archive: {folder}")
    return found + report_storage.documents(root)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", nargs="?", help="reports/<season>/weeks/<week>.json or reports/<season>/matches/<id>.json")
    ap.add_argument("--check-pr", metavar="BASE_SHA", help="single-pass check of changed report editions in PR CI")
    ap.add_argument("--check", action="store_true", help="verify only; write nothing")
    ap.add_argument("--all", action="store_true", help="with --check, verify every archive under --root")
    ap.add_argument("--root", default=str(REPO), help="repository root for --all (default: this repository)")
    ap.add_argument("--fields", help="JSON file of author-supplied metadata fields")
    ap.add_argument("--edition", default="original", help="original (default) or revised")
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
    except (FinalizeError, ValueError, KeyError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
