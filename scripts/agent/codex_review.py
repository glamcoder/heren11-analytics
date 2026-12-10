#!/usr/bin/env python3
"""Run an independent, read-only Codex review of a git diff (see docs/codex-review.md).

Stdlib only. Exit codes: 0 ok, 2 refused, 3 timeout, 4 codex_error/invalid_output.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("codex_review_schema.json")
EXIT = {"ok": 0, "refused": 2, "timeout": 3, "codex_error": 4, "invalid_output": 4}
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "nit": 3}
PRIVATE_PREFIXES = ("recordings/video/", "recordings/work/", ".private/")
PRIVATE_NAMES = ("team-profile.local.md",)
PRIVATE_MEDIA = (".mp4", ".mov", ".jpg", ".png")
STDERR_TAIL = 2000

PROMPT = (
    "You are an independent code reviewer for a public repository. Read AGENTS.md (if present), "
    "docs/agent-collaboration.md, .codex-review/brief.md and .codex-review/diff.patch. "
    "Review ONLY the diff against the acceptance criteria, contracts and ADRs in the brief and repo. "
    "You may read any tracked file and run read-only commands; tests may fail to run in this "
    "read-only sandbox - if so, say so under limitations instead of guessing. Do not edit files. "
    "Report concrete findings with severity (high = correctness/security/privacy/data-loss defect; "
    "medium = likely bug or contract violation; low = minor; nit = style), file, line, rationale "
    "and reproduction. Do not repeat private data. Paths listed in .codex-review/meta.json "
    "excluded_from_diff were left out of the patch on purpose: review their current versions only "
    "and do not inspect their earlier versions in Git history. Read only inside the working "
    "directory. Return only JSON matching the provided schema."
)


class Refused(Exception):
    pass


class OutRefused(Refused):
    """Refusal about --out itself: nothing may be written there."""


def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    if check and r.returncode != 0:
        raise Refused(f"git {' '.join(args[:2])} failed: {r.stderr.strip()[:200]}")
    return r


def is_private(path):
    p = path.replace("\\", "/")
    if p.startswith(PRIVATE_PREFIXES) or p.rsplit("/", 1)[-1] in PRIVATE_NAMES:
        return True
    return p.startswith("recordings/") and p.lower().endswith(PRIVATE_MEDIA)


def validate_review(data):
    """Hand-written validator for codex_review_schema.json. Returns a list of errors."""
    errs = []

    def obj(d, keys, where):
        if not isinstance(d, dict):
            errs.append(f"{where}: not an object")
            return False
        if set(d) != set(keys):
            errs.append(f"{where}: keys must be exactly {sorted(keys)}")
            return False
        return True

    def strs(v, where):
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            errs.append(f"{where}: must be array of strings")

    if not obj(data, ["verdict", "summary", "findings", "checks_performed", "limitations"], "root"):
        return errs
    if data["verdict"] not in ("approve", "request_changes", "comment"):
        errs.append("verdict: invalid")
    if not isinstance(data["summary"], str):
        errs.append("summary: not a string")
    strs(data["checks_performed"], "checks_performed")
    strs(data["limitations"], "limitations")
    if not isinstance(data["findings"], list):
        errs.append("findings: not an array")
        return errs
    fkeys = ["severity", "category", "file", "line", "title", "rationale", "reproduction"]
    for i, f in enumerate(data["findings"]):
        w = f"findings[{i}]"
        if not obj(f, fkeys, w):
            continue
        if f["severity"] not in SEVERITY_ORDER:
            errs.append(f"{w}.severity: invalid")
        for k in ("category", "file", "title", "rationale", "reproduction"):
            if not isinstance(f[k], str):
                errs.append(f"{w}.{k}: not a string")
        if f["line"] is not None and (isinstance(f["line"], bool) or not isinstance(f["line"], int)):
            errs.append(f"{w}.line: must be integer or null")
    return errs


def md_cell(s):
    return re.sub(r"\s+", " ", str(s)).replace("|", "\\|").strip()


def render_md(meta, review):
    L = ["# Independent Codex review", "",
         f"- Model: `{meta['model']}` (effort `{meta['effort']}`)",
         f"- Codex CLI: `{meta['codex_version']}`",
         f"- Base: `{meta['base']}`", f"- Head: `{meta['head']}`",
         f"- Round: {meta['round']} of 2",
         *( [f"- Left out of the diff packet: {', '.join('`'+g+'`' for g in meta['excluded_paths'])}"]
            if meta.get('excluded_paths') else []),
         f"- Duration: {meta['duration_s']}s", f"- Status: {meta['status']}", ""]
    if review is None:
        L += [f"No review produced: {meta.get('reason', meta['status'])}", ""]
    else:
        L += [f"**Verdict: {review['verdict']}**", "", review["summary"], "", "## Findings", ""]
        fs = sorted(review["findings"],
                    key=lambda f: (SEVERITY_ORDER[f["severity"]], f["file"], f["line"] or 0))
        if not fs:
            L += ["No findings.", ""]
        else:
            L += ["| Severity | Location | Title | Rationale | Reproduction |", "|---|---|---|---|---|"]
            for f in fs:
                loc = f["file"] + (f":{f['line']}" if f["line"] is not None else "")
                L.append(f"| {f['severity']} | `{md_cell(loc)}` | {md_cell(f['title'])} | "
                         f"{md_cell(f['rationale'])} | {md_cell(f['reproduction'])} |")
            L.append("")
        L += ["## Checks performed", ""] + [f"- {c}" for c in review["checks_performed"]] + [""]
        L += ["## Limitations", ""] + [f"- {c}" for c in review["limitations"]] + [""]
    L += ["---", "Reviewer ran read-only; it did not edit, commit or merge.", ""]
    return "\n".join(L)


def parse_args(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--brief", required=True)
    ap.add_argument("--round", type=int, choices=[1, 2], default=1)
    ap.add_argument("--model", default="gpt-6.2-sol")
    ap.add_argument("--effort", default="high")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--max-diff-bytes", type=int, default=300000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--codex-bin", default=os.environ.get("CODEX_BIN", "codex"))
    ap.add_argument("--repo", default=os.getcwd())
    ap.add_argument("--exclude-path", action="append", default=[], metavar="GLOB",
                    help="git pathspec glob to leave out of diff.patch (repeatable); the reviewer "
                         "can still read the head version in the worktree")
    return ap.parse_args(argv)


def check_inputs(a):
    if a.effort not in ("low", "medium", "high", "xhigh", "max"):
        raise Refused(f"effort '{a.effort}' not allowed (ultra delegates to sub-agents)")
    if not 1 <= a.timeout <= 1800:
        raise Refused("timeout must be between 1 and 1800 seconds")
    top = git(Path(a.repo), "rev-parse", "--show-toplevel").stdout.strip()
    repo = Path(top).resolve()
    out = Path(a.out).resolve()
    if out == repo or repo in out.parents:
        raise OutRefused("--out must be outside the repository")
    brief = Path(a.brief)
    if not brief.is_file():
        raise Refused("--brief file not found")
    base = git(repo, "rev-parse", "--verify", a.base + "^{commit}").stdout.strip()
    head = git(repo, "rev-parse", "--verify", a.head + "^{commit}").stdout.strip()
    mb = git(repo, "merge-base", base, head).stdout.strip()
    if git(repo, "merge-base", "--is-ancestor", mb, head, check=False).returncode != 0:
        raise Refused("head is not a descendant of the merge-base")
    names = git(repo, "diff", "--name-only", "-z", f"{base}...{head}").stdout.split("\0")
    bad = [n for n in names if n and is_private(n)]
    if bad:
        raise Refused(f"diff touches private paths ({len(bad)} file(s)); first: {bad[0]}")
    spec = ["--", "."] + [f":(exclude,glob){g}" for g in a.exclude_path]
    diff = git(repo, "diff", "--binary", f"{base}...{head}", *spec).stdout
    if len(diff.encode()) > a.max_diff_bytes:
        raise Refused(f"diff larger than --max-diff-bytes ({a.max_diff_bytes})")
    if not diff.strip():
        raise Refused("diff is empty")
    return repo, out, brief, base, head, diff


def run_codex(a, wt, out_file):
    cmd = [a.codex_bin, "exec", "--model", a.model, "-c", f"model_reasoning_effort={a.effort}",
           "--sandbox", "read-only", "--ephemeral", "--ignore-user-config", "--color", "never",
           "--cd", str(wt), "--output-schema", str(SCHEMA_PATH), "-o", str(out_file), PROMPT]
    p = subprocess.Popen(cmd, cwd=wt, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, errors="replace",
                         start_new_session=True)
    try:
        _, err = p.communicate(timeout=a.timeout)
        return p.returncode, err or "", False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        _, err = p.communicate()
        return None, err or "", True


def codex_version(codex_bin):
    try:
        r = subprocess.run([codex_bin, "--version"], capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL)
        return (r.stdout.strip() or r.stderr.strip())[:200] or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def main(argv=None):
    a = parse_args(argv)
    started = now()
    meta = {"model": a.model, "effort": a.effort, "round": a.round, "base": a.base, "head": a.head,
            "codex_version": "unknown", "started_at": iso(started), "status": "refused",
            "excluded_paths": list(a.exclude_path)}
    out = Path(a.out).resolve()
    review, diagnostics, rc, wt, repo, write_out = None, "", None, None, None, True
    tmp = None
    try:
        try:
            repo, out, brief, base, head, diff = check_inputs(a)
            meta.update(base=base, head=head, codex_version=codex_version(a.codex_bin))
            tmp = Path(tempfile.mkdtemp(prefix="codex-review-")).resolve()
            wt = tmp / "wt"
            git(repo, "worktree", "add", "--detach", str(wt), head)
            pk = wt / ".codex-review"
            pk.mkdir()
            shutil.copyfile(brief, pk / "brief.md")
            (pk / "diff.patch").write_text(diff)
            (pk / "meta.json").write_text(
                json.dumps({"base": base, "head": head, "round": a.round,
                            "excluded_from_diff": list(a.exclude_path)}, indent=2))
            last = tmp / "last_message.json"
            rc, err, timed_out = run_codex(a, wt, last)
            diagnostics = err[-STDERR_TAIL:]
            if timed_out:
                meta["status"], meta["reason"] = "timeout", f"codex exceeded {a.timeout}s and was killed"
            elif rc != 0:
                meta["status"], meta["reason"] = "codex_error", f"codex exited with status {rc}"
            else:
                try:
                    data = json.loads(last.read_text())
                    errs = validate_review(data)
                except (OSError, ValueError) as e:
                    data, errs = None, [f"unreadable output: {type(e).__name__}"]
                if errs:
                    meta["status"], meta["reason"] = "invalid_output", "; ".join(errs[:5])
                else:
                    meta["status"], review = "ok", data
        except OutRefused as e:
            meta["status"], meta["reason"], write_out = "refused", str(e), False
        except Refused as e:
            meta["status"], meta["reason"] = "refused", str(e)
    finally:
        if wt is not None and repo is not None:
            git(repo, "worktree", "remove", "--force", str(wt), check=False)
            git(repo, "worktree", "prune", check=False)
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
    finished = now()
    meta.update(finished_at=iso(finished), duration_s=round((finished - started).total_seconds(), 1),
                exit_status=rc)
    if write_out:
        try:
            out.mkdir(parents=True, exist_ok=True)
            doc = dict(meta, review=review, diagnostics=diagnostics)
            (out / "review.json").write_text(json.dumps(doc, indent=2) + "\n")
            (out / "review.md").write_text(render_md(meta, review))
        except OSError as e:
            print(f"could not write output: {e}", file=sys.stderr)
    print(f"status={meta['status']}" + (f" ({meta['reason']})" if meta.get("reason") else ""))
    return EXIT[meta["status"]]


if __name__ == "__main__":
    sys.exit(main())
