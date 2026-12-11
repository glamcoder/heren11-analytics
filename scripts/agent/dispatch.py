#!/usr/bin/env python3
"""Bounded local task dispatcher (see docs/local-dispatcher.md).

Stdlib only. GitHub is reached only through the `gh` CLI. With no eligible work a pass makes
one `gh issue list` call and never starts an LLM. Commands: run-once, status, cancel, reset, approve.
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_CONFIG = "~/.config/hs11-dispatch/config.json"
PROMPT_PATH = Path(__file__).with_name("dispatch_prompt.md")
PERMISSION_MODES = {"default", "acceptEdits", "auto"}
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
LABEL_RE = re.compile(r"^[A-Za-z0-9_.: -]+$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
QUOTA_RE = re.compile(r"usage limit|rate limit|limit reached|quota exceeded|resets at", re.I)
QUOTA_TAIL_BYTES = 8192
SECRET_ENV_RE = re.compile(r"TOKEN|SECRET|PASSWORD|API_KEY|GH_|GITHUB_", re.I)
MAX_RUNTIME_CAP = 18000
MAX_SCOPE_CHARS = 4000
AGENT_LINE = "Agent: local dispatcher (Claude via CLI)"
TERMINAL = ("done", "failed", "cancelled")


class ConfigError(Exception):
    pass


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(msg):
    print(f"{iso(utcnow())} dispatch: {msg}", flush=True)


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (TypeError, ValueError):
        return False
    return True


def body_hash(body):
    return hashlib.sha256((body or "").encode("utf-8")).hexdigest()


def load_config(path):
    p = Path(path).expanduser()
    try:
        raw = json.loads(p.read_text())
    except (OSError, ValueError) as e:
        raise ConfigError(f"cannot read config {p}: {e}")
    if not isinstance(raw, dict):
        raise ConfigError("config must be a JSON object")
    c = dict(raw)
    c["config_path"] = p
    repo = c.get("repo")
    if not isinstance(repo, str) or not REPO_RE.match(repo):
        raise ConfigError("repo must be exactly 'owner/name'")
    c["enabled"] = c.get("enabled", False) is True
    tasks = c.get("tasks", {})
    if not isinstance(tasks, dict):
        raise ConfigError("tasks must be an object keyed by issue number")
    parsed = {}
    for k, v in tasks.items():
        if not str(k).isdigit() or int(k) <= 0 or not isinstance(v, dict):
            raise ConfigError("tasks keys must be positive issue numbers")
        scope, h = v.get("scope"), v.get("issue_body_sha256")
        if not isinstance(scope, str) or not scope.strip() or len(scope) > MAX_SCOPE_CHARS:
            raise ConfigError(f"tasks[{k}].scope must be non-empty text up to {MAX_SCOPE_CHARS} chars")
        if not isinstance(h, str) or not SHA_RE.match(h):
            raise ConfigError(f"tasks[{k}].issue_body_sha256 must be a sha256 hex digest")
        parsed[int(k)] = {"scope": scope, "issue_body_sha256": h}
    c["tasks"] = parsed
    allow = c.get("issue_allowlist", [])
    if not isinstance(allow, list) or not all(isinstance(i, int) and not isinstance(i, bool) and i > 0
                                              for i in allow):
        raise ConfigError("issue_allowlist must be a list of positive integers")
    c["issue_allowlist"] = sorted(set(allow) | set(parsed))
    for k, d in (("ready_label", "agent:ready"), ("claimed_label", "agent:claimed"),
                 ("cancel_label", "agent:cancel")):
        c[k] = c.get(k, d)
        if not isinstance(c[k], str) or not LABEL_RE.match(c[k]):
            raise ConfigError(f"invalid {k}")
    c["max_runtime_s"] = c.get("max_runtime_s", MAX_RUNTIME_CAP)
    if not isinstance(c["max_runtime_s"], (int, float)) or not 0 < c["max_runtime_s"] <= MAX_RUNTIME_CAP:
        raise ConfigError(f"max_runtime_s must be in (0, {MAX_RUNTIME_CAP}]")
    c["max_attempts"] = c.get("max_attempts", 2)
    if not isinstance(c["max_attempts"], int) or not 1 <= c["max_attempts"] <= 3:
        raise ConfigError("max_attempts must be 1..3")
    c["quota_backoff_s"] = c.get("quota_backoff_s", 1800)
    c["poll_s"] = c.get("poll_s", 45)
    c["kill_grace_s"] = c.get("kill_grace_s", 10)
    c["caffeinate"] = c.get("caffeinate", True) is True
    c["model"] = c.get("model", "opus")
    if not isinstance(c["model"], str) or not re.match(r"^[A-Za-z0-9_.\[\]-]+$", c["model"]):
        raise ConfigError("invalid model")
    c["permission_mode"] = c.get("permission_mode", "auto")
    if c["permission_mode"] not in PERMISSION_MODES:
        raise ConfigError(f"permission_mode must be one of {sorted(PERMISSION_MODES)}")
    cmd = c.get("claude_cmd", ["claude", "-p"])
    if not isinstance(cmd, list) or not cmd or not all(isinstance(a, str) for a in cmd):
        raise ConfigError("claude_cmd must be a non-empty list of strings")
    if any(a.startswith("--dangerously") or "bypassPermissions" in a for a in cmd):
        raise ConfigError("claude_cmd must not bypass permissions")
    c["claude_cmd"] = cmd
    auth = c.get("auth_cmd", [cmd[0], "auth", "status"])
    if not isinstance(auth, list) or not all(isinstance(a, str) for a in auth):
        raise ConfigError("auth_cmd must be a list of strings")
    c["auth_cmd"] = auth
    c["state_dir"] = Path(c.get("state_dir", "~/.local/state/hs11-dispatch")).expanduser()
    c["worktree_root"] = Path(c.get("worktree_root", "~/.local/share/hs11-dispatch/worktrees")).expanduser()
    c["repo_checkout"] = Path(c.get("repo_checkout", Path(__file__).resolve().parents[2])).expanduser()
    until = c.get("active_until")
    c["active_until_dt"] = None
    if until:
        try:
            dt = datetime.fromisoformat(until)
        except (TypeError, ValueError):
            raise ConfigError("active_until is not an ISO datetime")
        if dt.tzinfo is None:
            raise ConfigError("active_until needs a UTC offset")
        c["active_until_dt"] = dt
    return c


def default_gh(args, input=None):
    r = subprocess.run(["gh", *map(str, args)], capture_output=True, text=True, input=input, timeout=120)
    return r.returncode, r.stdout


def git(args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def remote_matches(url, repo):
    """True only for github.com/<repo> over https or ssh."""
    u = re.escape(repo)
    return bool(re.fullmatch(rf"(https://github\.com/|git@github\.com:|ssh://git@github\.com/){u}(\.git)?/?", url))


def worker_env():
    env = {k: v for k, v in os.environ.items() if not SECRET_ENV_RE.search(k)}
    cfg = [("commit.gpgsign", "false"), ("credential.https://github.com.helper", "!gh auth git-credential")]
    env["GIT_CONFIG_COUNT"] = str(len(cfg))
    for i, (k, v) in enumerate(cfg):
        env[f"GIT_CONFIG_KEY_{i}"] = k
        env[f"GIT_CONFIG_VALUE_{i}"] = v
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


class Dispatcher:
    def __init__(self, cfg, gh=default_gh, now=utcnow):
        self.c = cfg
        self.gh = gh
        self.now = now
        self.state = cfg["state_dir"]
        self._lock_fd = None

    # ---- local state -------------------------------------------------
    def task_path(self, n):
        return self.state / "tasks" / f"{n}.json"

    def read_task(self, n):
        try:
            return json.loads(self.task_path(n).read_text())
        except (OSError, ValueError):
            return None

    def write_task(self, n, rec):
        p = self.task_path(n)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, indent=2, sort_keys=True))
        os.replace(tmp, p)

    def disabled(self):
        return (not self.c["enabled"]) or (self.state / "DISABLED").exists()

    def expired(self):
        until = self.c["active_until_dt"]
        return until is None or until <= self.now()

    def backoff_until(self):
        try:
            return datetime.fromisoformat((self.state / "backoff_until").read_text().strip())
        except (OSError, ValueError):
            return None

    def set_backoff(self, seconds):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "backoff_until").write_text(iso(self.now() + timedelta(seconds=seconds)))

    def cancel_requested(self, n):
        return (self.state / "cancel" / str(n)).exists()

    # ---- lock (flock: the kernel drops it if we die) ----------------
    def lock_held_elsewhere(self):
        """Read-only probe; creates nothing."""
        p = self.state / "lock"
        if not p.exists():
            return False
        fd = os.open(p, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        finally:
            os.close(fd)
        return False

    def acquire_lock(self):
        self.state.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.state / "lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        self._lock_fd = fd
        return True

    def release_lock(self):
        if self._lock_fd is not None:
            os.close(self._lock_fd)  # closing drops the flock
            self._lock_fd = None

    # ---- GitHub (via gh only) ---------------------------------------
    def list_ready(self):
        rc, out = self.gh(["issue", "list", "--repo", self.c["repo"], "--label", self.c["ready_label"],
                           "--state", "open", "--limit", "100",
                           "--json", "number,title,labels,updatedAt"])
        if rc != 0:
            raise RuntimeError("gh issue list failed")
        return json.loads(out or "[]")

    def view(self, n, fields):
        rc, out = self.gh(["issue", "view", n, "--repo", self.c["repo"], "--json", fields])
        if rc != 0:
            return None
        return json.loads(out)

    def issue_labels(self, n):
        v = self.view(n, "labels")
        return None if v is None else {l["name"] for l in v.get("labels", [])}

    def edit_labels(self, n, add=None, remove=None):
        args = ["issue", "edit", n, "--repo", self.c["repo"]]
        if add:
            args += ["--add-label", add]
        if remove:
            args += ["--remove-label", remove]
        return self.gh(args)[0] == 0

    def comment(self, n, lines):
        return self.gh(["issue", "comment", n, "--repo", self.c["repo"], "--body", "\n".join(lines)])[0] == 0

    def restore_ready(self, n, rec):
        """Hand the issue back to the queue."""
        ok = self.edit_labels(n, add=self.c["ready_label"], remove=self.c["claimed_label"])
        rec["claim_key"] = self.current_key(n) or rec.get("claim_key")
        return ok

    def current_key(self, n):
        v = self.view(n, "updatedAt")
        return f"{n}:{v.get('updatedAt', '')}" if v else None

    # ---- selection ---------------------------------------------------
    def select(self):
        """Lowest-numbered eligible issue as (number, claim_key) or None."""
        excluded = {self.c["claimed_label"], self.c["cancel_label"]}
        cands = []
        for it in self.list_ready():
            n = it.get("number")
            labels = {l.get("name") for l in it.get("labels", [])}
            if n not in self.c["issue_allowlist"] or labels & excluded:
                continue
            rec = self.read_task(n)
            if rec:
                if rec.get("status") == "running" and pid_alive(rec.get("pid")):
                    continue
                if rec.get("status") in TERMINAL or rec.get("attempts", 0) >= self.c["max_attempts"]:
                    continue  # per issue number; only `reset <n>` clears this
            cands.append((n, f"{n}:{it.get('updatedAt', '')}"))
        for n, key in sorted(cands):
            err = self.check_approval(n)
            if err is None:
                return n, key
            log(err)
        return None

    def check_approval(self, n):
        t = self.c["tasks"].get(n)
        if not t:
            return (f"#{n} is allowlisted but has no approved scope; run: dispatch.py approve {n} "
                    "--scope-file <file>")
        v = self.view(n, "body")
        if v is None:
            return f"#{n}: could not read the issue body; skipping"
        if body_hash(v.get("body")) != t["issue_body_sha256"]:
            return (f"#{n}: issue body changed since owner approval; review it, then re-approve with: "
                    f"dispatch.py approve {n} --scope-file <file>")
        return None

    # ---- run ---------------------------------------------------------
    def run_once(self, dry_run=False):
        if self.disabled():
            log("disabled (config enabled=false or DISABLED file); nothing to do")
            return 0
        if self.expired():
            log("active_until missing or past; nothing to do")
            return 0
        bo = self.backoff_until()
        if bo and bo > self.now():
            log(f"backing off until {iso(bo)}")
            return 0
        if dry_run:
            if self.lock_held_elsewhere():
                log("dry-run: another run holds the lock")
                return 0
        elif not self.acquire_lock():
            log("another run holds the lock; exiting")
            return 0
        try:
            return self._pass(dry_run)
        finally:
            self.release_lock()

    def _pass(self, dry_run):
        c = self.c
        if not dry_run:
            self.reconcile()
        try:
            pick = self.select()
        except (RuntimeError, ValueError) as e:
            log(f"query failed: {e}")
            return 1
        if not pick:
            log("no eligible issue; no LLM started")
            return 0
        n, key = pick
        branch = f"dispatch/issue-{n}"
        if dry_run:
            log(f"dry-run: would claim #{n} (key {key}), worktree "
                f"{c['worktree_root'] / f'issue-{n}'}, branch {branch}; no changes made")
            return 0
        rc = subprocess.run(c["auth_cmd"], stdin=subprocess.DEVNULL, capture_output=True).returncode \
            if shutil.which(c["auth_cmd"][0]) or os.path.isabs(c["auth_cmd"][0]) else 127
        if rc != 0:
            self.set_backoff(c["quota_backoff_s"])
            log(f"claude is not authenticated (auth check exit {rc}); run `claude` interactively and "
                "log in again. Backing off.")
            return 1
        prev = self.read_task(n) or {}
        if prev.get("attempts", 0) >= c["max_attempts"]:
            return 0
        checkout = c["repo_checkout"]
        rc, url, _ = git(["config", "--get", "remote.origin.url"], cwd=checkout)
        if rc != 0 or not remote_matches(url, c["repo"]):
            log(f"repo_checkout origin does not match github.com/{c['repo']}; refusing")
            return 1
        rc, _, _ = git(["fetch", "origin", "main"], cwd=checkout)
        rc2, base, _ = git(["rev-parse", "origin/main"], cwd=checkout)
        if rc != 0 or rc2 != 0 or not re.fullmatch(r"[0-9a-f]{40}", base):
            log("git fetch/rev-parse of origin/main failed; not claiming")
            return 1
        run_id = f"{self.now().strftime('%Y%m%dT%H%M%S')}-{n}"
        (self.state / "cancel").mkdir(parents=True, exist_ok=True)
        (self.state / "cancel" / str(n)).unlink(missing_ok=True)  # only a new claim clears cancels
        rec = {"status": "running", "attempts": prev.get("attempts", 0) + 1, "claim_key": key,
               "started_at": iso(self.now()), "pid": None, "branch": branch, "log": None,
               "run_id": run_id, "base": base}
        self.write_task(n, rec)
        ok = self.edit_labels(n, add=c["claimed_label"], remove=c["ready_label"])
        ok = ok and self.comment(n, ["Status: claimed", AGENT_LINE, f"Run: {run_id}", f"Base: {base}",
                                     f"Branch: {branch}"])
        labels = self.issue_labels(n) if ok else None
        if not ok or labels is None or c["claimed_label"] not in labels or c["ready_label"] in labels:
            log(f"claim of #{n} not confirmed on GitHub; restoring and aborting")
            rec["status"] = "refused"
            self.restore_ready(n, rec)
            self.write_task(n, rec)
            return 1
        log(f"claimed #{n} run {run_id} base {base[:12]}")
        wt = c["worktree_root"] / f"issue-{n}"
        err = self.ensure_worktree(wt, branch)
        if err:
            log(f"worktree refused: {err}")
            rec["status"] = "refused"
            self.restore_ready(n, rec)
            self.write_task(n, rec)
            return 1
        block = self.prelaunch_block(n)
        if block:
            log(f"not launching #{n}: {block}")
            return self.settle(n, rec, block, None, 0)
        return self.launch(n, rec, wt)

    def prelaunch_block(self, n):
        if self.expired():
            return "stopped"
        if (self.state / "DISABLED").exists():
            return "stopped"
        if self.cancel_requested(n):
            return "cancelled"
        labels = self.issue_labels(n)
        if labels is not None and (self.c["cancel_label"] in labels or self.c["claimed_label"] not in labels):
            return "cancelled"
        return None

    def reconcile(self):
        d = self.state / "tasks"
        if not d.exists():
            return
        for p in d.glob("*.json"):
            rec = self.read_task(p.stem)
            if rec and rec.get("status") == "running" and not pid_alive(rec.get("pid")):
                rec["status"] = "failed"
                self.write_task(p.stem, rec)
                log(f"task #{p.stem} was running but its process is gone; marked failed")

    def worktrees_of(self, checkout):
        rc, out, _ = git(["worktree", "list", "--porcelain"], cwd=checkout)
        if rc != 0:
            return set()
        return {os.path.realpath(l[len("worktree "):]) for l in out.splitlines() if l.startswith("worktree ")}

    def ensure_worktree(self, wt, branch):
        checkout = self.c["repo_checkout"]
        if wt.exists():
            if os.path.realpath(wt) not in self.worktrees_of(checkout):
                return "existing path is not a worktree of repo_checkout"
            rc, out, _ = git(["status", "--porcelain"], cwd=wt)
            rc2, cur, _ = git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=wt)
            if rc != 0 or rc2 != 0 or cur != branch:
                return "existing worktree is not on the expected branch"
            if out:
                return "existing worktree is not clean"
            return None
        wt.parent.mkdir(parents=True, exist_ok=True)
        rc, _, _ = git(["rev-parse", "--verify", "-q", f"refs/heads/{branch}"], cwd=checkout)
        if rc == 0:
            if git(["merge-base", "--is-ancestor", branch, "origin/main"], cwd=checkout)[0] != 0:
                return f"branch {branch} has commits beyond origin/main; left untouched"
            if git(["worktree", "add", str(wt), branch], cwd=checkout)[0] != 0:
                return "git worktree add failed"
            if git(["merge", "--ff-only", "origin/main"], cwd=wt)[0] != 0:
                return "could not fast-forward the existing branch"
            return None
        rc, _, _ = git(["worktree", "add", "-b", branch, str(wt), "origin/main"], cwd=checkout)
        return None if rc == 0 else "git worktree add failed"

    def build_prompt(self, n, branch, base):
        text = PROMPT_PATH.read_text()
        for k, v in (("{issue}", str(int(n))), ("{repo}", self.c["repo"]), ("{branch}", branch),
                     ("{base}", base)):
            text = text.replace(k, v)
        return text.replace("{scope}", self.c["tasks"][n]["scope"])  # trusted local config, last

    def stop_reason(self, n, started_mono):
        c = self.c
        if time.monotonic() - started_mono > c["max_runtime_s"]:
            return "timeout"
        if self.expired():
            return "expired"
        if (self.state / "DISABLED").exists():
            return "stopped"
        if self.cancel_requested(n):
            return "cancelled"
        labels = self.issue_labels(n)
        if labels is not None and (c["cancel_label"] in labels or c["claimed_label"] not in labels):
            return "cancelled"
        return None

    def kill_group(self, proc):
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=self.c["kill_grace_s"])
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()

    def open_log(self, n, attempt):
        logdir = self.state / "logs"
        logdir.mkdir(parents=True, exist_ok=True)
        os.chmod(logdir, 0o700)
        path = logdir / f"issue-{n}-{self.now().strftime('%Y%m%dT%H%M%S%f')}-a{attempt}.log"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        return path, os.fdopen(fd, "wb")

    def launch(self, n, rec, wt):
        c = self.c
        logfile, lf = self.open_log(n, rec['attempts'])
        prompt = self.build_prompt(n, rec["branch"], rec["base"])
        cmd = c["claude_cmd"] + [prompt, "--model", c["model"], "--permission-mode", c["permission_mode"],
                                 "--output-format", "text"]
        shown = c["claude_cmd"] + ["<prompt from scripts/agent/dispatch_prompt.md>", "--model", c["model"],
                                   "--permission-mode", c["permission_mode"], "--output-format", "text"]
        t0 = time.monotonic()
        with lf:
            header = f"dispatcher: cwd {wt}\ndispatcher: command {json.dumps(shown)}\n".encode()
            lf.write(header)
            lf.flush()
            try:
                proc = subprocess.Popen(cmd, cwd=wt, stdin=subprocess.DEVNULL, stdout=lf,
                                        stderr=subprocess.STDOUT, env=worker_env(),
                                        start_new_session=True)
            except OSError as e:
                log(f"could not start claude: {e.__class__.__name__}")
                rec["status"] = "refused"
                self.restore_ready(n, rec)
                self.write_task(n, rec)
                return 1
            rec.update(pid=proc.pid, log=str(logfile))
            self.write_task(n, rec)
            keep_awake = None
            if c["caffeinate"] and sys.platform == "darwin" and shutil.which("caffeinate"):
                keep_awake = subprocess.Popen(["caffeinate", "-i", "-w", str(proc.pid)],
                                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL)
            reason = None
            try:
                while True:
                    try:
                        proc.wait(timeout=c["poll_s"])
                        break
                    except subprocess.TimeoutExpired:
                        reason = self.stop_reason(n, t0)
                        if reason:
                            log(f"stopping #{n}: {reason}")
                            break
            except Exception as e:  # watchdog failure: never leave the worker unsupervised
                log(f"watchdog error ({e.__class__.__name__}); stopping worker")
                reason = "error"
            finally:
                if proc.poll() is None:
                    self.kill_group(proc)
                if keep_awake:
                    keep_awake.terminate()
        code = proc.returncode
        duration = int(time.monotonic() - t0)
        quota = False
        if reason is None and code != 0:
            try:
                with open(logfile, "rb") as f:
                    f.seek(len(header))
                    data = f.read()[-QUOTA_TAIL_BYTES:]
                quota = bool(QUOTA_RE.search(data.decode(errors="replace")))
            except OSError:
                pass
        if quota:
            status = "quota_backoff"
        elif reason in ("cancelled", "stopped", "expired"):
            status = "cancelled" if reason == "cancelled" else "stopped"
        elif reason in ("timeout", "error"):
            status = "failed"
        else:
            status = "done" if code == 0 else "failed"
        return self.settle(n, rec, status, reason, code, duration)

    def settle(self, n, rec, status, reason, code, duration=0):
        c = self.c
        restore = status in ("quota_backoff", "stopped")
        if status == "quota_backoff":
            self.set_backoff(c["quota_backoff_s"])
        rec["status"] = status
        shown = "failed (runtime cap)" if reason == "timeout" else status
        ok = self.comment(n, [f"Status: {shown}", AGENT_LINE, f"Run: {rec['run_id']}",
                              f"Exit code: {code}", f"Branch: {rec['branch']}", f"Duration: {duration}s"])
        if restore:
            ok = self.restore_ready(n, rec) and ok
        elif status == "cancelled":
            ok = self.edit_labels(n, remove=c["claimed_label"]) and ok
        if not ok:
            log(f"warning: could not fully update GitHub for #{n}")
        self.write_task(n, rec)
        log(f"#{n} finished: {status} exit {code} after {duration}s; log {rec.get('log')}")
        return 0 if status in ("done", "quota_backoff", "cancelled", "stopped") else 1


def cmd_status(cfg):
    st = cfg["state_dir"]
    print(f"repo: {cfg['repo']}  enabled: {cfg['enabled']}  active_until: {cfg.get('active_until')}")
    print(f"approved tasks: {sorted(cfg['tasks'])}  allowlist: {cfg['issue_allowlist']}")
    print(f"DISABLED file: {(st / 'DISABLED').exists()}")
    d = Dispatcher(cfg)
    bo = d.backoff_until()
    print(f"backoff_until: {iso(bo) if bo else 'none'}")
    print(f"lock: {'held' if d.lock_held_elsewhere() else 'free'}")
    tdir = st / "tasks"
    for p in sorted(tdir.glob("*.json"), key=lambda q: int(q.stem)) if tdir.exists() else []:
        r = d.read_task(p.stem) or {}
        print(f"#{p.stem}: {r.get('status')} attempts={r.get('attempts')} branch={r.get('branch')} "
              f"log={r.get('log')}")
    return 0


def cmd_approve(cfg, n, scope_file, gh=default_gh):
    scope = Path(scope_file).expanduser().read_text().strip()
    if not scope or len(scope) > MAX_SCOPE_CHARS:
        print(f"scope file must be non-empty and at most {MAX_SCOPE_CHARS} characters", file=sys.stderr)
        return 2
    rc, out = gh(["issue", "view", n, "--repo", cfg["repo"], "--json", "body"])
    if rc != 0:
        print("could not read the issue body via gh", file=sys.stderr)
        return 1
    h = body_hash(json.loads(out).get("body"))
    path = cfg["config_path"]
    raw = json.loads(path.read_text())
    raw.setdefault("tasks", {})[str(n)] = {"scope": scope, "issue_body_sha256": h}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(raw, indent=2))
    os.replace(tmp, path)
    print(f"approved #{n}: body sha256 {h}; scope text recorded in {path}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run-once", "status", "cancel", "reset", "approve"):
        p = sub.add_parser(name)
        p.add_argument("--config", default=DEFAULT_CONFIG)
        if name == "run-once":
            p.add_argument("--dry-run", action="store_true")
        if name in ("cancel", "reset", "approve"):
            p.add_argument("issue", type=int)
        if name == "approve":
            p.add_argument("--scope-file", required=True)
    a = ap.parse_args(argv)
    try:
        cfg = load_config(a.config)
    except ConfigError as e:
        print(f"dispatch: config refused: {e}", file=sys.stderr)
        return 2
    if a.cmd == "status":
        return cmd_status(cfg)
    if a.cmd == "approve":
        return cmd_approve(cfg, a.issue, a.scope_file)
    if a.cmd == "reset":
        (cfg["state_dir"] / "tasks" / f"{a.issue}.json").unlink(missing_ok=True)
        print(f"local task state for #{a.issue} cleared (attempts and status reset)")
        return 0
    if a.cmd == "cancel":
        d = cfg["state_dir"] / "cancel"
        d.mkdir(parents=True, exist_ok=True)
        (d / str(a.issue)).write_text(iso(utcnow()))
        print(f"cancel requested for #{a.issue}; the watchdog stops it within one poll interval")
        return 0
    return Dispatcher(cfg).run_once(dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
