#!/usr/bin/env python3
"""Remote archive finalization: validate and publish an archive candidate from a Git commit.

Trusted code. The candidate commit is DATA: files are read with git plumbing and never executed or
imported. Standard library only. See docs/remote-archive-finalization.md.

  validate         read-only check of a candidate commit; writes result.json (and metadata.json when ok)
  publish          re-validate, then push one linear commit with the four archive files to the main branch
  dry-run-commit   re-validate, then add only the computed metadata.json on top of the candidate branch

Exit status: 0 ok, 1 rejected, 2 internal error.
"""
import argparse
import contextlib
import datetime as dt
import hashlib
import io
import json
import math
from decimal import Decimal
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import build_site
import check_public_privacy as privacy
import finalize_archive as fa

HEX40 = re.compile(r"[0-9a-f]{40}")
REF_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")
REQUEST = "archive-request.json"
FILES = tuple(build_site.ARCHIVE_FILES)
MAX_FILE = 3 * 1024 * 1024
MAX_REQUEST = 16 * 1024
MAX_QA = 8 * 1024
ARCHIVE_PATH = {"week": re.compile(r"reports/[0-9]{4}-[0-9]{2}/[0-9]{4}-W[0-9]{2}"),
                "match": re.compile(r"match-reviews/[0-9]{4}-[0-9]{2}/[0-9]{1,12}")}
TOP_KEYS = {"schema_version", "archive", "base_revision", "mode", "fields"}
COMMON_FIELDS = {"checked_at", "generated_at", "authoring_skill", "authoring_skill_revision", "qa"}
CUTOFF = dict(fa.CUTOFF)  # week: knowledge_cutoff, match: evidence_cutoff
TIMESTAMPS = {"checked_at", "generated_at", "knowledge_cutoff", "evidence_cutoff"}
BOT_ENV = {"GIT_AUTHOR_NAME": "github-actions[bot]", "GIT_COMMITTER_NAME": "github-actions[bot]",
           "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com",
           "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}


class Internal(Exception):
    """Unexpected failure (exit status 2)."""


def safe(text, limit=120):
    """Repo-relative text reduced to a harmless character set before it appears in any message."""
    s = re.sub(r"[^A-Za-z0-9._/-]", "?", str(text))
    return s[:limit] + ("..." if len(s) > limit else "")


def sh(repo, *args, env=None, data=None):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, input=data, env=env)


def out(repo, *args):
    r = sh(repo, *args)
    return r.stdout if r.returncode == 0 else None


def resolve(repo, rev):
    if not rev or str(rev).startswith("-"):
        return None
    o = out(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    return o.decode().strip() if o else None


def is_ancestor(repo, older, newer):
    return sh(repo, "merge-base", "--is-ancestor", older, newer).returncode == 0


def mainline(repo, main_sha):
    """Commits on the first-parent history of main (side-branch commits of merges are excluded)."""
    o = out(repo, "rev-list", "--first-parent", main_sha)
    if o is None:
        raise Internal("could not list main history")
    return set(o.decode().split())


def tree_entry(repo, rev, path):
    """(mode, type) of a path in a commit, or None."""
    o = out(repo, "ls-tree", "-z", rev, "--", path)
    if not o:
        return None
    meta = o.split(b"\0")[0].split(b"\t")[0].decode("ascii", "replace").split()
    return (meta[0], meta[1]) if len(meta) >= 2 else None


def read_blob(repo, rev, path, limit):
    """Blob bytes, or an error key: 'missing', 'special' (not a regular file) or 'big'."""
    entry = tree_entry(repo, rev, path)
    if entry is None:
        return None, "missing"
    if entry != ("100644", "blob"):
        return None, "special"
    size = out(repo, "cat-file", "-s", f"{rev}:{path}")
    if size is None or int(size) > limit:
        return None, "big"
    data = out(repo, "cat-file", "blob", f"{rev}:{path}")
    return (data, None) if data is not None else (None, "missing")


def aware(value):
    if not isinstance(value, str) or len(value) > 40:
        return False
    try:
        d = dt.datetime.fromisoformat(value)
    except ValueError:
        return False
    return d.tzinfo is not None and d.utcoffset() is not None


def _no_dups(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate key")
        d[k] = v
    return d


def _bad_const(_):
    raise ValueError("non-finite number")


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite number")
    return value


def parse_json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_no_dups, parse_constant=_bad_const,
                      parse_float=_finite_float)


def load_request(repo, sha, err):
    """Parse and check archive-request.json at the candidate; returns (request, kind) or (None, None)."""
    data, why = read_blob(repo, sha, REQUEST, MAX_REQUEST)
    if why:
        err({"missing": f"Missing {REQUEST} at the candidate",
             "special": f"{REQUEST} is not a regular file",
             "big": f"{REQUEST} is too large"}[why])
        return None, None
    try:
        req = parse_json(data)
    except ValueError:
        err(f"{REQUEST} is not valid UTF-8 JSON")
        return None, None
    if not isinstance(req, dict):
        err(f"{REQUEST} must contain a JSON object")
        return None, None
    if set(req) - TOP_KEYS:
        err(f"Unknown {REQUEST} keys: {len(set(req) - TOP_KEYS)}")
    if req.get("schema_version") != "1.0":
        err(f"Unsupported {REQUEST} schema_version")
    if req.get("mode") not in ("validate", "publish"):
        err(f"{REQUEST} mode must be validate or publish")
    if not isinstance(req.get("base_revision"), str) or not HEX40.fullmatch(req["base_revision"]):
        err(f"{REQUEST} base_revision must be a full 40-character commit hash")
    archive = req.get("archive")
    kind = next((k for k, rx in ARCHIVE_PATH.items() if isinstance(archive, str) and rx.fullmatch(archive)), None)
    if kind is None:
        err("archive must be reports/<YYYY-YY>/<YYYY-Www> or match-reviews/<YYYY-YY>/<match id>")
        return req, None
    check_fields(req.get("fields"), kind, err)
    return req, kind


def check_fields(fields, kind, err):
    if not isinstance(fields, dict):
        err(f"{REQUEST} fields must be an object")
        return
    allowed = COMMON_FIELDS | {CUTOFF[kind]}
    unsupported = 0
    for key in fields:
        if key == "edition":
            if fields[key] != "original":
                err("Only the original edition can be published remotely")
        elif key not in allowed:
            unsupported += 1
    if unsupported:
        err(f"Reserved or unsupported fields: {unsupported}")
    for key in ("generated_at", "authoring_skill_revision", CUTOFF[kind]):
        if key not in fields:
            err(f"Missing required field: {key}")
    for key in TIMESTAMPS & fields.keys() & allowed:
        if not aware(fields[key]):
            err(f"Field {key} must be an offset-aware ISO 8601 timestamp")
        elif key == CUTOFF[kind] and dt.datetime.fromisoformat(fields[key]) > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5):
            err(f"Field {key} must not be in the future")
    rev = fields.get("authoring_skill_revision")
    if rev is not None and not (isinstance(rev, str) and HEX40.fullmatch(rev)):
        err("Field authoring_skill_revision must be a full 40-character commit hash")
    if "authoring_skill" in fields and fields["authoring_skill"] != fa.SKILLS[kind]:
        err("Field authoring_skill must name the repository skill for this archive kind")
    if "qa" in fields:
        qa = fields["qa"]
        try:
            ok = isinstance(qa, dict) and len(json.dumps(qa)) <= MAX_QA
        except (TypeError, ValueError):
            ok = False
        if not ok:
            err("Field qa must be a JSON object of at most 8 KB")


def parse_changes(repo, base, sha):
    o = out(repo, "diff", "--raw", "--no-renames", "--no-abbrev", "--no-ext-diff", "-z", base, sha)
    if o is None:
        return None
    parts = o.split(b"\0")
    found, i = [], 0
    while i + 1 < len(parts) and parts[i]:
        meta = parts[i].decode("ascii", "replace").lstrip(":").split(" ")
        found.append((meta[4][:1], meta[1], parts[i + 1].decode("utf-8", "surrogateescape")))
        i += 2
    return found


def check_diff(repo, base, sha, folder, err):
    expected = {f"{folder}/{n}" for n in FILES}
    changes = parse_changes(repo, base, sha)
    if changes is None:
        err("Could not compute the candidate diff")
        return
    seen = set()
    for status, mode, path in changes:
        if path in expected:
            seen.add(path)
            if status != "A":
                err(f"Archive file must be an addition, not a modification: {safe(path)}")
            elif mode != "100644":
                err(f"Not a regular file: {safe(path)}")
        elif path == REQUEST:
            if status not in ("A", "M"):
                err(f"{REQUEST} may only be added or modified")
        else:
            err(f"Unexpected change outside the archive folder: {safe(path)}")
    for path in sorted(expected - seen):
        err(f"Missing archive file: {safe(path)}")


def same_value(a, b):
    """Structural JSON equality for authored copies of deterministic data: like finalize_archive._same
    (types must match, so strings, booleans and null never equal numbers), except that integers and
    decimals compare by exact numeric value, because a faithful JSON copy may write 4 for 4.0."""
    num = lambda v: isinstance(v, (int, Decimal)) and not isinstance(v, bool)
    if num(a) and num(b):
        return Decimal(a) == Decimal(b)
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same_value(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same_value(x, y) for x, y in zip(a, b))
    return a == b


def check_week(metrics, raw, week_path, fields, repo, line, err):
    rev = metrics.get("source_revision")
    if not (isinstance(rev, str) and rev in line):
        err("metrics.json source_revision is not a commit on the main branch")
    else:
        # Every value build_site.py renders on the homepage must equal the pinned league snapshot.
        _, season, week = week_path.split("/")
        mine = snap = None
        snap_raw = out(repo, "cat-file", "blob", f"{rev}:data/analytics/history/{season}/{week}.json")
        try:
            snap = fa._exact_json(snap_raw) if snap_raw is not None else None
            mine, theirs = fa._exact_json(raw), snap
            a, b = mine["teams"][build_site.TEAM], theirs["teams"][build_site.TEAM]
            same = (same_value(a["reconstructed_position"], b["reconstructed_position"])
                    and same_value(a["season"]["points"], b["season"]["points"])
                    and same_value(a["season"]["points_per_match"], b["season"]["points_per_match"])
                    and same_value(mine["cutoff_exclusive"], theirs["cutoff_exclusive"]))
        except (ValueError, KeyError, TypeError):
            same = False
        if not same:
            err("metrics.json standings do not match the league snapshot at source_revision")
        differing = []
        if isinstance(snap, dict) and isinstance(mine, dict):
            differing = sorted(k for k in snap if k in mine and not same_value(mine[k], snap[k]))
        if differing:  # key names come from the trusted snapshot, so naming them is safe
            err("metrics.json differs from the league snapshot at source_revision in: " + ", ".join(safe(k, 40) for k in differing))
    embedded = metrics.get("knowledge_cutoff")
    if embedded is not None:
        if not aware(embedded):
            err("metrics.json knowledge_cutoff is not an offset-aware timestamp")
        elif embedded != fields.get("knowledge_cutoff"):
            err("metrics.json knowledge_cutoff disagrees with the request")


def check_match(metrics, raw, match_id, fields, repo, main_sha, line, err):
    rev = metrics.get("source_revision")
    if not (isinstance(rev, str) and rev in line):
        err("metrics.json source_revision is not a commit on the main branch")
        return
    raw_analytics = out(repo, "cat-file", "blob", f"{rev}:data/analytics/video/matches/{match_id}.json")
    try:
        analytics = fa._exact_json(raw_analytics) if raw_analytics is not None else None
        exact = fa._exact_json(raw)
        got = {k: v for k, v in exact.items() if k not in ("source_revision", "recording_sha256", "player_analysis")}
    except ValueError:
        analytics = got = exact = None
    if not isinstance(analytics, dict) or not fa._same(got, analytics):
        err("metrics.json does not match data/analytics/video/matches/<id>.json at source_revision")
    elif not fa._same(exact.get("recording_sha256"), analytics.get("source_sha256")):
        err("metrics.json recording_sha256 does not equal the analytics source_sha256")
    if "player_analysis" in metrics:
        extension = metrics["player_analysis"]
        evidence_rev = extension.get("evidence_revision") if isinstance(extension, dict) else None
        if isinstance(extension, dict) and "evidence_revision" in extension and evidence_rev is None:
            # Content-bound data product comes from the recording processor/CI, not the author.
            product_path = f"data/analytics/video/player-analysis/{match_id}.json"
            product_raw = out(repo, "cat-file", "blob", f"{rev}:{product_path}")
            try:
                product = fa._exact_json(product_raw) if product_raw is not None else None
            except ValueError:
                product = None
            if product is None or exact is None or not fa._same(exact.get("player_analysis"), product):
                err("Player analysis does not match the independent data product at source_revision")
            published = out(repo, "log", "-1", "--format=%cI", rev, "--", product_path)
            available = published.decode().strip() if published else None
            cut = fields.get("evidence_cutoff")
            if not (aware(available) and aware(cut) and dt.datetime.fromisoformat(available) <= dt.datetime.fromisoformat(cut)):
                err("Player data product was not available at evidence_cutoff")
        elif not isinstance(evidence_rev, str) or evidence_rev not in line:
            err("Player evidence revision must be on the main branch history")
        production_dir = fa.production_evidence_directory(metrics.get("season"), match_id)
        if not isinstance(extension, dict) or extension.get("evidence_directory") != production_dir:
            err("Remote player publication requires production evidence in the match's player-evidence directory")
    if isinstance(analytics, dict):
        avail, cut = analytics.get("available_at"), fields.get("evidence_cutoff")
        if not (aware(avail) and aware(cut) and dt.datetime.fromisoformat(avail) <= dt.datetime.fromisoformat(cut)):
            err("The recording was not available at the evidence_cutoff")
    recon = out(repo, "cat-file", "blob", f"{rev}:data/analytics/video/reconciliation.json")
    try:
        rows = json.loads(recon)["matches"] if recon is not None else []
    except (ValueError, KeyError, TypeError):
        rows = []
    if not any(isinstance(r, dict) and r.get("match_id") == match_id and r.get("state") == "verified"
               for r in (rows if isinstance(rows, list) else [])):
        err("The match is not verified in reconciliation.json at source_revision")
    for where in (rev, main_sha):
        cur = out(repo, "cat-file", "blob", f"{where}:data/analytics/video/current.json")
        try:
            ids = json.loads(cur).get("quarantined_match_ids", []) if cur is not None else []
            bad = not isinstance(ids, list) or match_id in ids
        except (ValueError, AttributeError):
            bad = True
        if bad:
            err("The match is quarantined or its quarantine index is unreadable")
            break


DENYLIST_ENV = "ARCHIVE_PRIVACY_DENYLIST_FILE"


def load_denylist(repo):
    """Compiled private denylist pattern, or None. The path comes from the environment (a file under RUNNER_TEMP
    in the publisher; never a command-line argument), else the local .private/denylist.txt."""
    given = os.environ.get(DENYLIST_ENV)
    dpath = Path(given) if given else Path(repo) / privacy.DEFAULT_DENYLIST
    try:
        return privacy.build_pattern(privacy.load_denylist(dpath)) if dpath.is_file() else None
    except (OSError, ValueError):
        return None


def privacy_scan(repo, items, require_denylist=False):
    """Tripwire over (relative path, bytes) items using check_public_privacy's matching; returns (errors, warnings)."""
    deny = load_denylist(repo)
    health = privacy.build_pattern(privacy.HEALTH_TERMS)
    errors, warnings = [], []
    if deny is None:
        if require_denylist:
            errors.append("privacy denylist unavailable; publication refused")
        else:
            warnings.append("Denylist not available here; the denylist tripwire was skipped")
    for rel, data in items:
        if deny and deny.search(privacy.norm(rel)):
            errors.append("Privacy tripwire: denylist term in a path")
        for n, line in enumerate(privacy.norm(data.decode("utf-8")).splitlines(), 1):
            if deny and deny.search(line):
                errors.append(f"Privacy tripwire: denylist term in {safe(rel)}:{n}")
            if health.search(line):
                warnings.append(f"Health keyword in {safe(rel)}:{n}")
    return sorted(set(errors)), sorted(set(warnings))[:20]


@contextlib.contextmanager
def temp_worktree(repo, rev):
    tmp = tempfile.mkdtemp(prefix="archive-candidate-")
    wt = Path(tmp) / "wt"
    try:
        r = sh(repo, "worktree", "add", "--detach", "--quiet", str(wt), rev)
        if r.returncode != 0:
            raise Internal("git worktree add failed")
        yield wt, Path(tmp)
    finally:
        sh(repo, "worktree", "remove", "--force", str(wt))
        shutil.rmtree(tmp, ignore_errors=True)
        sh(repo, "worktree", "prune")


def materialize(repo, main_sha, archive, kind, blobs, fields, res, commit_fn, require_denylist=False):
    """Finalize on a throwaway checkout of main; fills res (metadata, sha256, errors); runs commit_fn when clean."""
    err = res["errors"].append
    with temp_worktree(repo, main_sha) as (wt, tmp):
        folder = wt / archive
        folder.mkdir(parents=True)
        for name in FILES:
            (folder / name).write_bytes(blobs[name])
        try:
            fa.finalize(folder, {k: v for k, v in fields.items() if k != "edition"}, "original", repo=wt)
            fa.check(folder)
        except (fa.FinalizeError, ValueError, KeyError, TypeError, OSError):
            err("The finalizer rejected the archive")
            return
        metadata = (folder / "metadata.json").read_text(encoding="utf-8")
        site = tmp / "_site"
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                build_site.build(wt / "reports", site, wt / "site", wt / "match-reviews")
            parts = Path(archive).parts
            page = site / ("reports" if kind == "week" else "matches") / parts[1] / parts[2] / "report.html"
            href = page.relative_to(site).as_posix()
            if not page.is_file() or href not in (site / "index.html").read_text(encoding="utf-8"):
                raise ValueError
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            err("The site build did not list the archive as verified")
            return
        perr, pwarn = privacy_scan(repo, [(f"{archive}/{n}", blobs[n]) for n in FILES]
                                   + [(f"{archive}/metadata.json", metadata.encode("utf-8"))], require_denylist)
        res["warnings"].extend(pwarn)
        for e in perr:
            err(e)
        if res["errors"]:
            return  # a rejected result never carries metadata or other content-derived text
        res["metadata"] = metadata
        res["sha256"] = json.loads(metadata)["sha256"]
        if commit_fn:
            commit_fn(wt, res)


def validate(repo, candidate_sha, main_ref, commit_fn=None, require_denylist=False):
    res = {"ok": False, "errors": [], "warnings": [], "archive": None, "kind": None, "candidate_sha": candidate_sha,
           "base_revision": None, "main_sha": None, "mode": None, "metadata": None, "sha256": {}}
    err = res["errors"].append
    if not (isinstance(candidate_sha, str) and HEX40.fullmatch(candidate_sha) and resolve(repo, candidate_sha) == candidate_sha):
        err("The candidate is not a commit in this repository")
        return res
    main_sha = resolve(repo, main_ref)
    if main_sha is None:
        raise Internal("main ref does not resolve")
    res["main_sha"] = main_sha
    req, kind = load_request(repo, candidate_sha, err)
    if req is None:
        return res
    res["mode"] = req.get("mode") if req.get("mode") in ("validate", "publish") else None
    if kind is None or res["errors"]:
        return res
    archive, base, fields = req["archive"], req["base_revision"], req["fields"]
    res.update(archive=archive, kind=kind, base_revision=base)
    line = mainline(repo, main_sha)
    if base not in line:
        err("base_revision is not on the main branch history")
    if resolve(repo, base) != base or not is_ancestor(repo, base, candidate_sha):
        err("base_revision is not an ancestor of the candidate")
    rev = fields["authoring_skill_revision"]
    if rev not in line:
        err("authoring_skill_revision is not a commit on the main branch")
    if res["errors"]:
        return res
    done = existing_publication(repo, candidate_sha, main_sha)
    if done:  # recovery after a partial publication: main already holds exactly this archive
        check_diff(repo, base, candidate_sha, archive, err)  # extra paths are still rejected
        if res["errors"]:
            return res
        res.update(done[1])
        res.update(already_published=True, main_commit=done[0])
        return res
    for where, label in ((main_sha, "the main branch"), (base, "base_revision")):
        if tree_entry(repo, where, archive) is not None:
            err(f"The archive folder already exists on {label}: {safe(archive)}")
    check_diff(repo, base, candidate_sha, archive, err)
    blobs = {}
    for name in FILES:
        data, why = read_blob(repo, candidate_sha, f"{archive}/{name}", MAX_FILE)
        if why:
            err({"missing": "Missing archive file", "special": "Not a regular file",
                 "big": "File exceeds the 3 MB limit"}[why] + f": {safe(f'{archive}/{name}')}")
            continue
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            err(f"File is not valid UTF-8: {safe(f'{archive}/{name}')}")
            continue
        if b"\0" in data:
            err(f"File contains a NUL byte: {safe(f'{archive}/{name}')}")
            continue
        blobs[name] = data
    if len(blobs) == len(FILES):
        try:
            metrics = parse_json(blobs["metrics.json"])
        except ValueError:
            metrics = None
        if not isinstance(metrics, dict):
            err("metrics.json must be a valid JSON object")
        elif kind == "week":
            check_week(metrics, blobs["metrics.json"], archive, fields, repo, line, err)
        else:
            check_match(metrics, blobs["metrics.json"], Path(archive).name, fields, repo, main_sha, line, err)
    if res["errors"]:
        return res
    materialize(repo, main_sha, archive, kind, blobs, fields, res, commit_fn, require_denylist)
    res["ok"] = not res["errors"]
    return res


def write_result(out_dir, res, extra=None):
    if not out_dir:
        return
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(json.dumps({**res, **(extra or {})}, indent=2) + "\n", encoding="utf-8")
    if res["ok"] and res["metadata"]:
        (out_dir / "metadata.json").write_text(res["metadata"], encoding="utf-8")


def stage_commit(wt, paths, message, base_rev, expect):
    """Commit exactly the given paths on top of base_rev; verify the diff is exactly `expect`; return the sha."""
    sh(wt, "-c", "core.autocrlf=false", "add", "--", *paths)
    staged = (out(wt, "diff", "--cached", "--name-status", "--no-renames", "-z") or b"").decode("utf-8", "surrogateescape").split("\0")
    pairs = sorted(zip(staged[0::2], staged[1::2]))
    if pairs != sorted(expect):
        raise Internal("staged changes differ from the expected archive files")
    env = {**os.environ, **BOT_ENV}
    r = sh(wt, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", message, env=env)
    if r.returncode != 0:
        raise Internal("git commit failed")
    head = out(wt, "rev-parse", "HEAD").decode().strip()
    if out(wt, "rev-parse", "HEAD^").decode().strip() != base_rev:
        raise Internal("commit parent differs from the expected base")
    return head


def trailer(message, res):
    return f"{message}\n\nArchive-Candidate: {res['candidate_sha']}\nArchive-Base: {res['base_revision']}\n"


def fetch_tip(repo, remote, branch):
    r = sh(repo, "fetch", "--quiet", remote, f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}")
    if r.returncode != 0:
        raise Internal("could not fetch the main branch")
    tip = resolve(repo, f"refs/remotes/{remote}/{branch}")
    if tip is None:
        raise Internal("main branch tip does not resolve")
    return tip


def branch_head(repo, remote, branch):
    r = sh(repo, "ls-remote", remote, f"refs/heads/{branch}")
    parts = r.stdout.decode("ascii", "replace").split()
    return parts[0] if r.returncode == 0 and parts else None


def existing_publication(repo, candidate_sha, tip):
    """Idempotent recovery: (commit, result) when main already holds exactly this candidate's archive, else None."""
    errors = []
    req, kind = load_request(repo, candidate_sha, errors.append)
    if errors or kind is None:
        return None
    archive, fields = req["archive"], req["fields"]
    if tree_entry(repo, tip, archive) is None:
        return None
    blobs = {}
    for name in FILES:
        mine, why = read_blob(repo, candidate_sha, f"{archive}/{name}", MAX_FILE)
        if why or mine != out(repo, "cat-file", "blob", f"{tip}:{archive}/{name}"):
            return None
        blobs[name] = mine
    raw = out(repo, "cat-file", "blob", f"{tip}:{archive}/metadata.json")
    try:
        meta = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if (meta.get("sha256") != {n: hashlib.sha256(blobs[n]).hexdigest() for n in FILES} or meta.get("edition") != "original"
            or any(meta.get(k) != v for k, v in fields.items() if k != "edition")):
        return None
    log = out(repo, "log", "--diff-filter=A", "--format=%H", tip, "--", f"{archive}/metadata.json")
    commits = log.decode().split() if log else []
    if not commits:
        return None
    res = {"ok": True, "errors": [], "warnings": [], "archive": archive, "kind": kind, "candidate_sha": candidate_sha,
           "base_revision": req["base_revision"], "main_sha": tip, "mode": req["mode"], "metadata": raw.decode("utf-8"),
           "sha256": meta["sha256"]}
    return commits[-1], res


def gh_pr_check(github_repo, pr, base):
    """Default PR authorization check: returns f(candidate_sha, candidate_branch) -> bool using `gh api`."""
    def check(candidate_sha, candidate_branch):
        r = subprocess.run(["gh", "api", f"repos/{github_repo}/pulls/{pr}"], capture_output=True)
        if r.returncode != 0:
            return False
        try:
            data = json.loads(r.stdout)
            return (data["state"] == "open" and data["base"]["ref"] == base and data["head"]["sha"] == candidate_sha
                    and data["head"]["ref"] == candidate_branch)
        except (ValueError, KeyError, TypeError):
            return False
    return check


def publish(repo, candidate_sha, main_ref, remote, branch, max_attempts, message, candidate_branch, pr_check=None):
    """Returns (main commit sha, result); (None, result) when the candidate is rejected."""
    tip = fetch_tip(repo, remote, branch)
    done = existing_publication(repo, candidate_sha, tip)
    if done:
        return done
    first = validate(repo, candidate_sha, main_ref, require_denylist=True)
    if not first["ok"]:
        return None, first
    for _ in range(max_attempts):
        tip = fetch_tip(repo, remote, branch)
        done = existing_publication(repo, candidate_sha, tip)
        if done:
            return done
        pushed = {}

        def commit_fn(wt, res, tip=tip):
            folder = res["archive"]
            paths = [f"{folder}/{n}" for n in (*FILES, "metadata.json")]
            head = stage_commit(wt, paths, trailer(message, res), tip, [("A", p) for p in paths])
            for n in FILES:  # the committed bytes must be exactly the validated candidate bytes
                if out(wt, "cat-file", "blob", f"HEAD:{folder}/{n}") != out(repo, "cat-file", "blob", f"{res['candidate_sha']}:{folder}/{n}"):
                    raise Internal("committed bytes differ from the candidate")
            if pr_check is not None and not pr_check(candidate_sha, candidate_branch):
                res["errors"].append("Stale candidate: the pull request is closed, retargeted or no longer at the validated commit")
                res["metadata"], res["sha256"] = None, {}
                return
            if branch_head(repo, remote, candidate_branch) != candidate_sha:
                res["errors"].append("Stale candidate: the candidate branch no longer points at the validated commit")
                res["metadata"], res["sha256"] = None, {}
                return
            if sh(wt, "push", "--quiet", remote, f"HEAD:refs/heads/{branch}").returncode == 0:
                pushed["commit"] = head

        res = validate(repo, candidate_sha, tip, commit_fn, require_denylist=True)
        if not res["ok"]:
            return None, res
        if "commit" in pushed:
            return pushed["commit"], res
    raise Internal("push did not succeed within the allowed attempts")


def dry_run_commit(repo, candidate_sha, main_ref, remote, branch, message):
    """Add only metadata.json on top of the candidate using plumbing; the candidate tree is never checked out."""
    res = validate(repo, candidate_sha, main_ref)
    if not res["ok"] or res.get("already_published"):
        return None, res
    path = f"{res['archive']}/metadata.json"
    with tempfile.TemporaryDirectory(prefix="archive-index-") as d:
        env = {**os.environ, **BOT_ENV, "GIT_INDEX_FILE": str(Path(d) / "index")}

        def g(*args, data=None):
            r = sh(repo, *args, env=env, data=data)
            if r.returncode != 0:
                raise Internal("git plumbing failed")
            return r.stdout.decode("utf-8", "replace").strip()

        g("read-tree", candidate_sha)
        blob = g("hash-object", "-w", "--stdin", data=res["metadata"].encode("utf-8"))
        g("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}")
        head = g("-c", "commit.gpgsign=false", "commit-tree", g("write-tree"), "-p", candidate_sha,
                 "-m", trailer(message, res))
    if (out(repo, "diff", "--name-status", "--no-renames", candidate_sha, head) or b"").decode().strip() != f"A\t{path}":
        raise Internal("dry-run commit differs from the expected change")
    r = sh(repo, "push", "--quiet", f"--force-with-lease=refs/heads/{branch}:{candidate_sha}", remote, f"{head}:refs/heads/{branch}")
    if r.returncode != 0:
        raise Internal("the candidate branch moved or the push was rejected")
    return head, res


def ref_arg(value, label):
    if not REF_NAME.fullmatch(value) or ".." in value or value.endswith(("/", ".lock")):
        raise argparse.ArgumentTypeError(f"invalid {label}")
    return value


def repo_slug(value):
    if not re.fullmatch(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", value):
        raise argparse.ArgumentTypeError("invalid github repo")
    return value


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "publish", "dry-run-commit"):
        p = sub.add_parser(name)
        p.add_argument("--repo", default=".")
        p.add_argument("--candidate-sha", required=True)
        p.add_argument("--main-ref", default="origin/main")
        p.add_argument("--out-dir")
        if name != "validate":
            p.add_argument("--remote", default="origin", type=lambda v: ref_arg(v, "remote"))
            p.add_argument("--branch", required=True, type=lambda v: ref_arg(v, "branch"))
            p.add_argument("--message", default="Archive candidate")
        if name == "publish":
            p.add_argument("--max-attempts", type=int, default=3)
            p.add_argument("--candidate-branch", required=True, type=lambda v: ref_arg(v, "candidate branch"))
            p.add_argument("--pr", required=True, type=int)
            p.add_argument("--github-repo", required=True, type=repo_slug)
    args = ap.parse_args(argv)
    try:
        commit = None
        if args.cmd == "validate":
            res = validate(args.repo, args.candidate_sha, args.main_ref)
        elif args.cmd == "publish":
            commit, res = publish(args.repo, args.candidate_sha, args.main_ref, args.remote, args.branch,
                                  max(1, args.max_attempts), args.message, args.candidate_branch,
                                  gh_pr_check(args.github_repo, args.pr, args.branch))
        else:
            if not args.branch.startswith("archive/"):
                raise Internal("dry-run-commit only writes to archive/ branches")
            commit, res = dry_run_commit(args.repo, args.candidate_sha, args.main_ref, args.remote, args.branch, args.message)
        write_result(args.out_dir, res, {"main_commit": commit} if args.cmd == "publish" and commit else None)
        if args.cmd == "validate" or not res["ok"]:
            print(json.dumps(res, indent=2))
        elif commit:
            print(commit)
        return 0 if res["ok"] else 1
    except Internal as exc:
        print(f"INTERNAL ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - never leak details of untrusted content
        print(f"INTERNAL ERROR: {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
