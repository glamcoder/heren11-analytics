#!/usr/bin/env python3
"""Run an independent, read-only Codex review of a git diff (see docs/codex-review.md).

Stdlib only. Exit codes: 0 ok, 2 refused, 3 timeout, 4 codex_error/invalid_output.
"""
import argparse
import fnmatch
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
EXIT = {"ok": 0, "refused": 2, "timeout": 3, "codex_error": 4, "invalid_output": 4,
        "cleanup_failed": 4}
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "nit": 3}
PRIVATE_DIRS = (".private",)
PRIVATE_NAMES = ("team-profile.local.md",)
# Allowlist: under recordings/ only the approved anonymized export files are reviewable.
RECORDINGS_ALLOWED = re.compile(
    r"^recordings/matches/[^/]+/[^/]+/(manifest\.json|rallies\.csv|observations\.json|report\.md)$")
# Over-redacts on purpose: a path runs to the end of the line or a closing quote/bracket.
ABS_PATH_RE = re.compile(
    r"(?:~/|/(?:Users|home|private|var|tmp|opt|etc|root|mnt|Volumes|usr)/|[A-Za-z]:\\)[^\n`'\"|)>\]]*")
GIT_SAFE = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
            "-c", "protocol.file.allow=never"]
KILL_DRAIN_TIMEOUT = 10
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
    """Refusal with a fixed, path-free message; `detail` (raw git stderr) goes to diagnostics only."""

    def __init__(self, msg, detail=""):
        super().__init__(msg)
        self.detail = detail


class CodexError(Exception):
    """Codex executable missing or not runnable."""


class OutRefused(Refused):
    """Refusal about --out itself: nothing may be written there."""


def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def git(repo, *args, check=True):
    r = subprocess.run(["git", *GIT_SAFE, "-C", str(repo), *args], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    if check and r.returncode != 0:
        raise Refused(f"git {args[0]} failed", r.stderr.strip()[:500])
    return r


def is_private(path):
    parts = [x for x in path.replace("\\", "/").lower().split("/") if x not in ("", ".")]
    if not parts:
        return False
    if parts[-1] in PRIVATE_NAMES:
        return True
    if ".." in parts:
        return True
    norm = "/".join(parts)
    for d in PRIVATE_DIRS:
        if norm == d or norm.startswith(d + "/"):
            return True
    return parts[0] == "recordings" and not RECORDINGS_ALLOWED.match(norm)


def redact(text, extra=()):
    """Remove local absolute paths (and any given concrete paths) from text bound for GitHub."""
    for e in sorted({str(x) for x in extra if x and len(str(x)) > 1}, key=len, reverse=True):
        text = text.replace(e, "<path>")
    return ABS_PATH_RE.sub("<path>", text)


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
    if not isinstance(data["verdict"], str) or data["verdict"] not in (
            "approve", "request_changes", "comment"):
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
        if not isinstance(f["severity"], str) or f["severity"] not in SEVERITY_ORDER:
            errs.append(f"{w}.severity: invalid")
        for k in ("category", "file", "title", "rationale", "reproduction"):
            if not isinstance(f[k], str):
                errs.append(f"{w}.{k}: not a string")
        if f["line"] is not None and (isinstance(f["line"], bool) or not isinstance(f["line"], int)):
            errs.append(f"{w}.line: must be integer or null")
    return errs


def md_cell(s):
    return re.sub(r"\s+", " ", str(s)).replace("|", "\\|").strip()


def render_md(meta, review, extra_paths=()):
    return redact(_render_md(meta, review), extra_paths)


def _render_md(meta, review):
    L = ["# Independent Codex review", "",
         f"- Model used: `{meta.get('model_used') or 'not reported by codex'}` "
         f"(requested `{meta['requested_model']}`)",
         f"- Effort used: `{meta.get('effort_used') or 'not reported by codex'}` "
         f"(requested `{meta['requested_effort']}`)",
         f"- Codex CLI: `{meta['codex_version']}`",
         f"- Auth mode: `{meta.get('auth_mode', 'unknown')}`",
         f"- Base: `{meta['base']}`", f"- Head: `{meta['head']}`",
         f"- Round: {meta['round']} of 2",
         *( [f"- Left out of the diff packet: {', '.join('`'+g+'`' for g in meta['excluded_paths'])}"]
            if meta.get('excluded_paths') else []),
         f"- Duration: {meta['duration_s']}s", f"- Status: {meta['status']}", ""]
    if review is None:
        L += [f"No review produced: {meta.get('reason', meta['status'])}", ""]
        if meta.get("hint"):
            L += [meta["hint"], ""]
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
    ap.add_argument("--max-brief-bytes", type=int, default=65536)
    ap.add_argument("--allow-binary", action="append", default=[], metavar="GLOB",
                    help="fnmatch glob of repo paths allowed to be binary (default: none)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--codex-bin", default=os.environ.get("CODEX_BIN", "codex"))
    ap.add_argument("--repo", default=os.getcwd())
    ap.add_argument("--allow-api-key", action="store_true",
                    help="allow a non-ChatGPT (e.g. API key) codex login; off by default")
    ap.add_argument("--exclude-path", action="append", default=[], metavar="GLOB",
                    help="git pathspec glob to leave out of diff.patch (repeatable); the reviewer "
                         "can still read the head version in the worktree")
    return ap.parse_args(argv)


def check_inputs(a):
    # --out containment comes first: any refusal before it writes nothing.
    try:
        top = git(Path(a.repo), "rev-parse", "--show-toplevel").stdout.strip()
    except Refused as e:
        raise OutRefused("not a git repository", e.detail)
    repo = Path(top).resolve()
    out = Path(a.out).resolve()
    if out == repo or repo in out.parents:
        raise OutRefused("--out must be outside the repository")
    if a.effort not in ("low", "medium", "high", "xhigh", "max"):
        raise Refused(f"effort '{a.effort}' not allowed (ultra delegates to sub-agents)")
    if not 1 <= a.timeout <= 1800:
        raise Refused("timeout must be between 1 and 1800 seconds")
    brief = Path(a.brief)
    if not brief.is_file():
        raise Refused("--brief file not found")
    if brief.stat().st_size > a.max_brief_bytes:
        raise Refused(f"brief larger than --max-brief-bytes ({a.max_brief_bytes})")
    for f in (Path(a.out), Path(a.out) / "review.json", Path(a.out) / "review.md"):
        if os.path.islink(f):
            raise OutRefused("--out or its review files must not be symlinks")
    base = git(repo, "rev-parse", "--verify", a.base + "^{commit}").stdout.strip()
    head = git(repo, "rev-parse", "--verify", a.head + "^{commit}").stdout.strip()
    mb = git(repo, "merge-base", base, head).stdout.strip()
    if git(repo, "merge-base", "--is-ancestor", mb, head, check=False).returncode != 0:
        raise Refused("head is not a descendant of the merge-base")
    # --no-renames: a rename shows as delete + add, so both the old and new path are gated.
    rng = f"{base}...{head}"
    names = git(repo, "diff", "--no-renames", "--name-only", "-z", rng).stdout.split("\0")
    if any(n and is_private(n) for n in names):
        raise Refused("diff touches private paths")
    tree = git(repo, "ls-tree", "-r", "-l", "-z", head).stdout.split("\0")
    tracked = {}
    for ent in tree:
        if ent and "\t" in ent:
            meta_, path = ent.split("\t", 1)
            tracked[path] = meta_.split()[3] if len(meta_.split()) > 3 else "-"
    if any(is_private(n) for n in tracked):
        raise Refused("repository tracks private paths at head; refusing (repo is misconfigured)")
    # Binary files (NUL bytes) are refused in the diff and the head tree unless explicitly allowed.
    def binary_ok(path):
        return any(fnmatch.fnmatchcase(path, g) for g in a.allow_binary)
    num = git(repo, "diff", "--no-renames", "--numstat", "-z", rng).stdout.split("\0")
    bin_diff = [e.split("\t", 2)[2] for e in num if e.startswith("-\t-\t") and e.count("\t") >= 2]
    textual = {n for n in git(repo, "grep", "-I", "--name-only", "-z", "-e", "", head, "--"
                              ).stdout.split("\0") if n}
    pref = head + ":"
    textual = {n[len(pref):] if n.startswith(pref) else n for n in textual}
    bin_tree = [n for n, size in tracked.items()
                if size not in ("0", "-") and n not in textual]
    if [n for n in bin_diff + bin_tree if not binary_ok(n)]:
        raise Refused("diff or head tree contains binary files; use --allow-binary GLOB only if intended")
    excluded = set()
    if a.exclude_path:
        globs = [f":(glob){g}" for g in a.exclude_path]
        excluded = {n for n in git(repo, "diff", "--no-renames", "--name-only", "-z", rng,
                                   "--", *globs).stdout.split("\0") if n}
        # A rename pair is excluded as a unit: if either side matches, the other side goes too,
        # so the source of an excluded destination is not left behind as a full-content deletion.
        ns = git(repo, "diff", "-M", "--name-status", "-z", rng).stdout.split("\0")
        k = 0
        while k < len(ns) and ns[k]:
            if ns[k].startswith(("R", "C")) and k + 2 < len(ns):
                old, new = ns[k + 1], ns[k + 2]
                if old in excluded or new in excluded:
                    excluded.update((old, new))
                k += 3
            else:
                k += 2
    if excluded:
        st = git(repo, "diff", "--no-renames", "--name-status", "-z", rng).stdout.split("\0")
        added = {st[k + 1] for k in range(0, len(st) - 1, 2) if st[k] == "A"}
        deleted = {st[k + 1] for k in range(0, len(st) - 1, 2) if st[k] == "D"}
        if excluded & added and deleted - excluded:
            raise Refused(f"an excluded path was added while {len(deleted - excluded)} deleted "
                          "path(s) are not excluded (possible rewritten rename); add the deleted "
                          "paths to --exclude-path")
    spec = ["--", "."] + [f":(exclude,literal){n}" for n in sorted(excluded)]
    diff = git(repo, "diff", "--no-renames", "--binary", rng, *spec).stdout
    if len(diff.encode()) > a.max_diff_bytes:
        raise Refused(f"diff larger than --max-diff-bytes ({a.max_diff_bytes})")
    if not diff.strip():
        raise Refused("diff is empty")
    return repo, out, brief, base, head, diff


def write_nofollow(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def kill_group(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        p.wait(timeout=10)
    except Exception:
        pass


def run_codex(a, wt, out_file):
    cmd = [a.codex_bin, "exec", "--model", a.model, "-c", f"model_reasoning_effort={a.effort}",
           "--sandbox", "read-only", "--ephemeral", "--ignore-user-config", "--color", "never",
           "--cd", str(wt), "--output-schema", str(SCHEMA_PATH), "-o", str(out_file), PROMPT]
    try:
        p = subprocess.Popen(cmd, cwd=wt, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, errors="replace",
                             start_new_session=True)
    except OSError:
        raise CodexError("codex executable not found or not runnable")
    try:
        _, err = p.communicate(timeout=a.timeout)
        return p.returncode, err or "", False
    except subprocess.TimeoutExpired:
        kill_group(p)
        try:
            _, err = p.communicate(timeout=KILL_DRAIN_TIMEOUT)
        except subprocess.TimeoutExpired:  # a surviving grandchild holds the pipes: never hang
            err = ""
            for f in (p.stdout, p.stderr):
                if f:
                    f.close()
        return None, err or "", True
    except BaseException:  # e.g. KeyboardInterrupt: never leave the reviewer running
        kill_group(p)
        for f in (p.stdout, p.stderr):
            if f:
                f.close()
        raise


PROBE_TIMEOUT = 30


def probe(codex_bin, *args):
    """Return (returncode, stdout, stderr); returncode is None when the probe timed out."""
    try:
        r = subprocess.run([codex_bin, *args], capture_output=True, text=True, timeout=PROBE_TIMEOUT,
                           stdin=subprocess.DEVNULL, errors="replace")
    except OSError:
        raise CodexError("codex executable not found or not runnable")
    except subprocess.SubprocessError:
        return None, "", ""
    return r.returncode, r.stdout, r.stderr


def codex_version(codex_bin):
    rc, out, err = probe(codex_bin, "--version")
    text = (out.strip() or err.strip()).splitlines()
    return text[0][:200] if rc == 0 and text else "unknown"


def reported(stderr, key):
    m = re.search(rf"^\s*{key}:\s*(\S+)", stderr or "", re.MULTILINE | re.IGNORECASE)
    return m.group(1)[:100] if m else None


def auth_mode(codex_bin, allow_api_key):
    rc, out, err = probe(codex_bin, "login", "status")
    low = (out + "\n" + err).lower()
    # codex-cli 0.175.0 prints its login status on stderr; accept the exact line on either
    # stream, but only when no line on either stream mentions an API key (ambiguity refuses).
    lines = [l.strip() for l in (out + "\n" + err).splitlines()]
    if (rc == 0 and "Logged in using ChatGPT" in lines
            and not any("api key" in l.lower() for l in lines)):
        return "chatgpt"
    if rc != 0 or "logged in" not in low or "not logged in" in low:
        raise Refused("could not verify codex login; run `codex login` and check `codex login status`")
    if not allow_api_key:
        raise Refused("codex is not verifiably logged in with ChatGPT (subscription); "
                      "use --allow-api-key only if intended")
    return "api_key" if "api" in low else "unknown"


def main(argv=None):
    a = parse_args(argv)
    started = now()
    meta = {"requested_model": a.model, "requested_effort": a.effort, "model_used": None,
            "effort_used": None, "round": a.round, "base": a.base, "head": a.head,
            "codex_version": "unknown", "auth_mode": "unknown", "started_at": iso(started),
            "status": "refused", "excluded_paths": list(a.exclude_path)}
    out = Path(a.out).resolve()
    review, diagnostics, rc, wt, repo, write_out = None, "", None, None, None, True
    tmp = None
    try:
        try:
            repo, out, brief, base, head, diff = check_inputs(a)
            meta.update(base=base, head=head)
            meta["codex_version"] = codex_version(a.codex_bin)
            meta["auth_mode"] = auth_mode(a.codex_bin, a.allow_api_key)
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
            meta["model_used"], meta["effort_used"] = reported(err, "model"), reported(err, "reasoning effort")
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
            meta["status"], meta["reason"], diagnostics = "refused", str(e), e.detail
        except CodexError as e:
            meta["status"], meta["reason"] = "codex_error", str(e)
            meta["hint"] = "Setup check: run `codex --version`, then `codex login` and `codex login status`."
    finally:
        cleanup_ok = True
        if wt is not None and repo is not None:
            r = git(repo, "worktree", "remove", "--force", str(wt), check=False)
            if r.returncode != 0:
                shutil.rmtree(wt, ignore_errors=True)
                git(repo, "worktree", "prune", check=False)
            listed = git(repo, "worktree", "list", "--porcelain", check=False).stdout
            registered = {str(Path(l[9:]).resolve()) for l in listed.splitlines()
                          if l.startswith("worktree ")}
            cleanup_ok = str(wt.resolve()) not in registered
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
    if not cleanup_ok:
        meta["status"], meta["reason"] = "cleanup_failed", "temporary worktree could not be removed"
        print("cleanup_failed: temporary git worktree still registered; run `git worktree prune`",
              file=sys.stderr)
        render_review = None
    else:
        render_review = review
    finished = now()
    meta.update(finished_at=iso(finished), duration_s=round((finished - started).total_seconds(), 1),
                exit_status=rc)
    code = EXIT[meta["status"]]
    if write_out:
        try:
            out.mkdir(parents=True, exist_ok=True)
            doc = dict(meta, review=review, diagnostics=diagnostics)
            write_nofollow(out / "review.json", json.dumps(doc, indent=2) + "\n")
            write_nofollow(out / "review.md",
                           render_md(meta, render_review, [repo, tmp, wt, out, Path.home()]))
        except OSError:
            print("output_write_failed: could not write review.json/review.md", file=sys.stderr)
            code = 4
    print(f"status={meta['status']}" + (f" ({meta['reason']})" if meta.get("reason") else ""))
    return code


if __name__ == "__main__":
    sys.exit(main())
