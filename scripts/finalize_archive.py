"""Deterministic archive finalizer: writes and verifies metadata.json for a weekly report or match review.

Standard library only. It never touches report.html, report.md or metrics.json.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from build_site import ARCHIVE_FILES, digest, verify_match, verify_week

REPO = Path(__file__).resolve().parent.parent
SKILLS = {"week": ".claude/skills/weekly-championship-intelligence/SKILL.md",
          "match": ".claude/skills/post-match-review/SKILL.md"}
# Key order mirrors the existing tracked metadata files; unknown author keys land just before sha256.
ORDER = {
    "week": ["week", "edition", "source_revision", "knowledge_cutoff", "checked_at", "generated_at",
             "previous_revision", "approved_source_commit", "editorial_reason", "original_revision",
             "corrections", "authoring_skill", "authoring_skill_revision", "sha256", "qa"],
    "match": ["match_id", "source_revision", "recording_sha256", "publication_scope", "generated_at",
              "edition", "evidence_cutoff", "authoring_skill", "authoring_skill_revision",
              "previous_report_revision", "editorial_reason", "corrections", "sha256"],
}
# Fields the tool computes; an author-supplied value must equal the computed one.
RESERVED = {"week": {"week", "source_revision", "sha256"},
            "match": {"match_id", "source_revision", "recording_sha256", "publication_scope", "sha256"}}
PREVIOUS = {"week": "previous_revision", "match": "previous_report_revision"}
CUTOFF = {"week": "knowledge_cutoff", "match": "evidence_cutoff"}
SHA1 = re.compile(r"[0-9a-f]{40}")


class FinalizeError(Exception):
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
    except (ValueError, KeyError) as exc:
        raise FinalizeError(f"{type(exc).__name__}: {exc}") from exc


def hashes(folder):
    for name in ARCHIVE_FILES:
        if not (folder / name).is_file():
            raise FinalizeError(f"Missing archive file: {folder / name}")
    return {name: digest(folder / name) for name in ARCHIVE_FILES}


def git(args, cwd):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def check_commit(rev, folder, label):
    if not SHA1.fullmatch(rev or ""):
        raise FinalizeError(f"{label} must be a full 40-character git commit hash")
    if git(["rev-parse", "--is-inside-work-tree"], folder) == "true" and git(["cat-file", "-e", rev + "^{commit}"], folder) is None:
        raise FinalizeError(f"{label} is not a commit in this repository: {rev}")


def order(meta, kind):
    keys = ORDER[kind]
    extras = [k for k in meta if k not in keys]
    ordered = [k for k in keys if k in meta and k not in ("sha256", "qa")] + extras
    ordered += [k for k in keys if k in ("sha256", "qa") and k in meta]
    return {k: meta[k] for k in ordered}


def serialize(meta):
    return json.dumps(meta, indent=2, ensure_ascii=False) + "\n"


def write_atomic(path, text):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".metadata-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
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
    verify(folder, json.loads(path.read_text(encoding="utf-8")), kind)
    return kind


def finalize(folder, fields, edition="original", repo=REPO):
    kind = kind_of(folder)
    # Per-kind spellings: the CLI flags are kind-neutral aliases.
    for alias, name in (("previous_revision", PREVIOUS[kind]), ("knowledge_cutoff", CUTOFF[kind])):
        if alias in fields and alias != name:
            fields = {(name if k == alias else k): v for k, v in fields.items()}
    computed = hashes(folder)
    metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    path = folder / "metadata.json"
    existing = None
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            existing = {}
    if existing is not None and existing.get("sha256") == computed:
        verify(folder, existing, kind)
        return "unchanged"

    if kind == "week":
        base = {"week": folder.name, "edition": edition, "source_revision": metrics.get("source_revision")}
        if metrics.get("knowledge_cutoff"):
            base["knowledge_cutoff"] = metrics["knowledge_cutoff"]
    else:
        base = {"match_id": folder.name, "source_revision": metrics.get("source_revision"),
                "recording_sha256": metrics.get("recording_sha256"), "publication_scope": "team_only",
                "edition": edition}
    reserved = {**base, "sha256": computed}
    for key in RESERVED[kind] & fields.keys():
        if fields[key] != reserved[key]:
            raise FinalizeError(f"Supplied {key} disagrees with the archived files: {fields[key]!r} != {reserved[key]!r}")
    meta = {**base, **{k: v for k, v in fields.items() if k not in RESERVED[kind]}}
    meta["edition"] = edition
    meta.setdefault("generated_at", dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    skill = meta.setdefault("authoring_skill", SKILLS[kind])
    if "authoring_skill_revision" not in meta:
        rev = git(["log", "-1", "--format=%H", "--", skill], repo)
        if not rev:
            raise FinalizeError("authoring_skill_revision not given and not derivable from git")
        meta["authoring_skill_revision"] = rev
    if not SHA1.fullmatch(str(meta["authoring_skill_revision"])):
        raise FinalizeError("authoring_skill_revision must be a full 40-character git commit hash")

    if edition not in ("original", "revised"):
        raise FinalizeError(f"Unsupported edition: {edition}")
    prev = PREVIOUS[kind]
    if existing is not None:
        if edition != "revised":
            raise FinalizeError("metadata.json exists with different content hashes; refusing to overwrite without --edition revised")
    if edition == "revised":
        if existing is None:
            raise FinalizeError("A revised edition replaces an existing archive; no metadata.json found")
        for key in ("editorial_reason", prev, CUTOFF[kind]):
            if not meta.get(key):
                raise FinalizeError(f"Revised edition requires {key}")
        check_commit(meta[prev], folder, prev)
        if kind == "week":
            if existing.get("original_revision") and "original_revision" not in meta:
                meta["original_revision"] = existing["original_revision"]
            if meta.get("original_revision"):
                check_commit(meta["original_revision"], folder, "original_revision")
    meta["sha256"] = computed
    meta = order(meta, kind)
    verify(folder, meta, kind)

    write_atomic(path, serialize(meta))
    # Read-back: re-parse what is on disk and re-verify every hash and invariant.
    try:
        back = json.loads(path.read_text(encoding="utf-8"))
        if back != meta:
            raise FinalizeError("Read-back metadata differs from what was written")
        verify(folder, back, kind)
    except (ValueError, OSError) as exc:
        raise FinalizeError(f"Read-back failed: {exc}") from exc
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
    for top in ("reports", "match-reviews"):
        found += sorted(p for p in (root / top).glob("*/*") if p.is_dir() and (p / "metadata.json").is_file())
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", nargs="?", help="reports/<season>/<YYYY-Www> or match-reviews/<season>/<match_id>")
    ap.add_argument("--check", action="store_true", help="verify only; write nothing")
    ap.add_argument("--all", action="store_true", help="with --check, verify every archive under --root")
    ap.add_argument("--root", default=str(REPO), help="repository root for --all (default: this repository)")
    ap.add_argument("--fields", help="JSON file of author-supplied metadata fields")
    ap.add_argument("--edition", default="original", choices=["original", "revised"])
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
