#!/usr/bin/env python3
"""Bounded local task dispatcher (see docs/local-dispatcher.md).

Stdlib only. GitHub is reached only through the `gh` CLI. With no eligible work a pass makes
one `gh issue list` call and never starts an LLM. Commands: run-once, status, cancel.
"""
import argparse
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
QUOTA_RE = re.compile(r"usage limit|limit reached|rate limit|quota|resets at", re.I)
QUOTA_LOG_MAX = 4000
MAX_RUNTIME_CAP = 18000
AGENT_LINE = "Agent: local dispatcher (Claude via CLI)"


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


def load_config(path):
    p = Path(path).expanduser()
    try:
        raw = json.loads(p.read_text())
    except (OSError, ValueError) as e:
        raise ConfigError(f"cannot read config {p}: {e}")
    if not isinstance(raw, dict):
        raise ConfigError("config must be a JSON object")
    c = dict(raw)
    repo = c.get("repo")
    if not isinstance(repo, str) or not REPO_RE.match(repo):
        raise ConfigError("repo must be exactly 'owner/name'")
    c["enabled"] = c.get("enabled", False) is True
    allow = c.get("issue_allowlist")
    if not isinstance(allow, list) or not all(isinstance(i, int) and not isinstance(i, bool) and i > 0
                                              for i in allow):
        raise ConfigError("issue_allowlist must be a list of positive integers")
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


class Dispatcher:
    def __init__(self, cfg, gh=default_gh, now=utcnow):
        self.c = cfg
        self.gh = gh
        self.now = now
        self.state = cfg["state_dir"]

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

    def backoff_until(self):
        try:
            return datetime.fromisoformat((self.state / "backoff_until").read_text().strip())
        except (OSError, ValueError):
            return None

    def set_backoff(self, seconds):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "backoff_until").write_text(iso(self.now() + timedelta(seconds=seconds)))

    # ---- lock --------------------------------------------------------
    def lock_holder(self):
        try:
            return int((self.state / "lock" / "pid").read_text().strip())
        except (OSError, ValueError):
            return None

    def acquire_lock(self):
        self.state.mkdir(parents=True, exist_ok=True)
        lock = self.state / "lock"
        for _ in range(2):
            try:
                os.mkdir(lock)
            except FileExistsError:
                pid = self.lock_holder()
                if pid is not None and pid_alive(pid):
                    return False
                log(f"reclaiming stale lock (pid {pid})")
                shutil.rmtree(lock, ignore_errors=True)
                continue
            (lock / "pid").write_text(str(os.getpid()))
            return True
        return False

    def release_lock(self):
        shutil.rmtree(self.state / "lock", ignore_errors=True)

    # ---- GitHub (via gh only) ---------------------------------------
    def list_ready(self):
        rc, out = self.gh(["issue", "list", "--repo", self.c["repo"], "--label", self.c["ready_label"],
                           "--state", "open", "--limit", "100",
                           "--json", "number,title,labels,updatedAt"])
        if rc != 0:
            raise RuntimeError("gh issue list failed")
        return json.loads(out or "[]")

    def issue_labels(self, n):
        rc, out = self.gh(["issue", "view", n, "--repo", self.c["repo"], "--json", "labels"])
        if rc != 0:
            return None
        return {l["name"] for l in json.loads(out).get("labels", [])}

    def restore_ready(self, n, rec):
        """Hand the issue back to the queue; re-key so our own edits do not count as a new revision."""
        self.edit_labels(n, add=self.c["ready_label"], remove=self.c["claimed_label"])
        rc, out = self.gh(["issue", "view", n, "--repo", self.c["repo"], "--json", "updatedAt"])
        if rc == 0:
            rec["claim_key"] = f"{n}:{json.loads(out).get('updatedAt', '')}"

    def edit_labels(self, n, add=None, remove=None):
        args = ["issue", "edit", n, "--repo", self.c["repo"]]
        if add:
            args += ["--add-label", add]
        if remove:
            args += ["--remove-label", remove]
        self.gh(args)

    def comment(self, n, lines):
        self.gh(["issue", "comment", n, "--repo", self.c["repo"], "--body", "\n".join(lines)])

    # ---- selection ---------------------------------------------------
    def select(self):
        """Lowest-numbered eligible issue as (number, claim_key) or None."""
        allow = set(self.c["issue_allowlist"])
        excluded = {self.c["claimed_label"], self.c["cancel_label"]}
        cands = []
        for it in self.list_ready():
            n = it.get("number")
            labels = {l.get("name") for l in it.get("labels", [])}
            if n not in allow or labels & excluded:
                continue
            key = f"{n}:{it.get('updatedAt', '')}"
            rec = self.read_task(n)
            if rec:
                if rec.get("status") == "running" and pid_alive(rec.get("pid")):
                    continue
                if rec.get("claim_key") == key and rec.get("status") in ("done", "failed", "cancelled"):
                    continue
                if rec.get("claim_key") == key and rec.get("attempts", 0) >= self.c["max_attempts"]:
                    continue
            cands.append((n, key))
        return min(cands) if cands else None

    # ---- run ---------------------------------------------------------
    def run_once(self, dry_run=False):
        c = self.c
        if self.disabled():
            log("disabled (config enabled=false or DISABLED file); nothing to do")
            return 0
        until = c["active_until_dt"]
        if until is None or until <= self.now():
            log("active_until missing or past; nothing to do")
            return 0
        bo = self.backoff_until()
        if bo and bo > self.now():
            log(f"backing off until {iso(bo)}")
            return 0
        if dry_run:
            pid = self.lock_holder()
            if (self.state / "lock").exists() and pid is not None and pid_alive(pid):
                log("dry-run: another run holds the lock")
                return 0
        elif not self.acquire_lock():
            log("another run holds the lock; exiting")
            return 0
        try:
            return self._pass(dry_run)
        finally:
            if not dry_run:
                self.release_lock()

    def _pass(self, dry_run):
        c = self.c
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
        rec = self.read_task(n) or {}
        attempts = rec.get("attempts", 0) if rec.get("claim_key") == key else 0
        if attempts >= c["max_attempts"]:
            return 0
        rc, _, err = git(["fetch", "origin", "main"], cwd=c["repo_checkout"])
        rc2, base, _ = git(["rev-parse", "origin/main"], cwd=c["repo_checkout"])
        if rc != 0 or rc2 != 0 or not re.fullmatch(r"[0-9a-f]{40}", base):
            log("git fetch/rev-parse of origin/main failed; not claiming")
            return 1
        run_id = f"{self.now().strftime('%Y%m%dT%H%M%S')}-{n}"
        started = iso(self.now())
        rec = {"status": "running", "attempts": attempts + 1, "claim_key": key, "started_at": started,
               "pid": None, "branch": branch, "log": None, "run_id": run_id, "base": base}
        self.write_task(n, rec)
        self.edit_labels(n, add=c["claimed_label"], remove=c["ready_label"])
        self.comment(n, ["Status: claimed", AGENT_LINE, f"Run: {run_id}", f"Base: {base}",
                         f"Branch: {branch}"])
        log(f"claimed #{n} run {run_id} base {base[:12]}")
        wt = c["worktree_root"] / f"issue-{n}"
        err = self.ensure_worktree(wt, branch)
        if err:
            log(f"worktree refused: {err}")
            rec["status"] = "failed"
            self.restore_ready(n, rec)
            self.write_task(n, rec)
            return 1
        return self.launch(n, rec, wt)

    def reconcile(self):
        d = self.state / "tasks"
        if not d.exists():
            return
        for p in d.glob("*.json"):
            n = p.stem
            rec = self.read_task(n)
            if rec and rec.get("status") == "running" and not pid_alive(rec.get("pid")):
                rec["status"] = "failed"
                self.write_task(n, rec)
                log(f"task #{n} was running but its process is gone; marked failed")

    def ensure_worktree(self, wt, branch):
        c = self.c
        if wt.exists():
            rc, out, _ = git(["status", "--porcelain"], cwd=wt)
            rc2, cur, _ = git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=wt)
            if rc != 0 or rc2 != 0 or cur != branch:
                return "existing path is not the expected worktree"
            if out:
                return "existing worktree is not clean"
            return None
        wt.parent.mkdir(parents=True, exist_ok=True)
        rc, _, err = git(["worktree", "add", "-B", branch, str(wt), "origin/main"], cwd=c["repo_checkout"])
        return None if rc == 0 else "git worktree add failed"

    def child_env(self):
        env = dict(os.environ)
        cfg = [("commit.gpgsign", "false"),
               ("credential.https://github.com.helper", "!gh auth git-credential")]
        env["GIT_CONFIG_COUNT"] = str(len(cfg))
        for i, (k, v) in enumerate(cfg):
            env[f"GIT_CONFIG_KEY_{i}"] = k
            env[f"GIT_CONFIG_VALUE_{i}"] = v
        env["GIT_TERMINAL_PROMPT"] = "0"
        return env

    def build_prompt(self, n, branch, base):
        text = PROMPT_PATH.read_text()
        for k, v in (("{issue}", str(int(n))), ("{repo}", self.c["repo"]), ("{branch}", branch),
                     ("{base}", base)):
            text = text.replace(k, v)
        return text

    def stop_reason(self, n, started_mono):
        c = self.c
        if time.monotonic() - started_mono > c["max_runtime_s"]:
            return "timeout"
        if (self.state / "DISABLED").exists():
            return "stopped"
        if (self.state / "cancel" / str(n)).exists():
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

    def launch(self, n, rec, wt):
        c = self.c
        (self.state / "cancel").mkdir(parents=True, exist_ok=True)
        (self.state / "cancel" / str(n)).unlink(missing_ok=True)
        logdir = self.state / "logs"
        logdir.mkdir(parents=True, exist_ok=True)
        logfile = logdir / f"issue-{n}-{self.now().strftime('%Y%m%dT%H%M%S')}.log"
        prompt = self.build_prompt(n, rec["branch"], rec["base"])
        cmd = c["claude_cmd"] + [prompt, "--model", c["model"], "--permission-mode", c["permission_mode"],
                                 "--output-format", "text"]
        shown = c["claude_cmd"] + ["<prompt from scripts/agent/dispatch_prompt.md>", "--model", c["model"],
                                   "--permission-mode", c["permission_mode"], "--output-format", "text"]
        t0 = time.monotonic()
        with open(logfile, "wb") as lf:
            lf.write((f"dispatcher: cwd {wt}\ndispatcher: command {json.dumps(shown)}\n").encode())
            lf.flush()
            try:
                proc = subprocess.Popen(cmd, cwd=wt, stdin=subprocess.DEVNULL, stdout=lf,
                                        stderr=subprocess.STDOUT, env=self.child_env(),
                                        start_new_session=True)
            except OSError as e:
                log(f"could not start claude: {e.__class__.__name__}")
                rec["status"] = "failed"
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
            while True:
                try:
                    proc.wait(timeout=c["poll_s"])
                    break
                except subprocess.TimeoutExpired:
                    reason = self.stop_reason(n, t0)
                    if reason:
                        log(f"stopping #{n}: {reason}")
                        self.kill_group(proc)
                        break
            if keep_awake:
                keep_awake.terminate()
        code = proc.returncode
        duration = int(time.monotonic() - t0)
        try:
            size = logfile.stat().st_size
            tail = logfile.read_text(errors="replace")
        except OSError:
            size, tail = 0, ""
        restore = False
        if reason is None and QUOTA_RE.search(tail) and size < QUOTA_LOG_MAX:
            status, restore = "quota_backoff", True
            self.set_backoff(c["quota_backoff_s"])
        elif reason == "cancelled":
            status = "cancelled"
        elif reason == "stopped":
            status, restore = "stopped", True
        elif reason == "timeout":
            status = "failed"
        else:
            status = "done" if code == 0 else "failed"
        rec["status"] = status
        result = status if reason != "timeout" else "failed (runtime cap)"
        self.comment(n, [f"Status: {result}", AGENT_LINE, f"Run: {rec['run_id']}", f"Exit code: {code}",
                         f"Branch: {rec['branch']}", f"Duration: {duration}s"])
        if restore:
            self.restore_ready(n, rec)
        elif status == "cancelled":
            self.edit_labels(n, remove=c["claimed_label"])
        self.write_task(n, rec)
        log(f"#{n} finished: {status} exit {code} after {duration}s; log {logfile}")
        return 0 if status in ("done", "quota_backoff", "cancelled", "stopped") else 1


def cmd_status(cfg):
    st = cfg["state_dir"]
    print(f"repo: {cfg['repo']}  enabled: {cfg['enabled']}  active_until: {cfg.get('active_until')}")
    print(f"allowlist: {cfg['issue_allowlist']}")
    print(f"DISABLED file: {(st / 'DISABLED').exists()}")
    d = Dispatcher(cfg)
    bo = d.backoff_until()
    print(f"backoff_until: {iso(bo) if bo else 'none'}")
    pid = d.lock_holder()
    print(f"lock: {'held by pid %s (%s)' % (pid, 'alive' if pid_alive(pid) else 'stale') if pid else 'free'}")
    for p in sorted((st / "tasks").glob("*.json"), key=lambda q: int(q.stem)) if (st / "tasks").exists() else []:
        r = d.read_task(p.stem) or {}
        print(f"#{p.stem}: {r.get('status')} attempts={r.get('attempts')} branch={r.get('branch')} "
              f"log={r.get('log')}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run-once", "status", "cancel"):
        p = sub.add_parser(name)
        p.add_argument("--config", default=DEFAULT_CONFIG)
        if name == "run-once":
            p.add_argument("--dry-run", action="store_true")
        if name == "cancel":
            p.add_argument("issue", type=int)
    a = ap.parse_args(argv)
    try:
        cfg = load_config(a.config)
    except ConfigError as e:
        print(f"dispatch: config refused: {e}", file=sys.stderr)
        return 2
    if a.cmd == "status":
        return cmd_status(cfg)
    if a.cmd == "cancel":
        d = cfg["state_dir"] / "cancel"
        d.mkdir(parents=True, exist_ok=True)
        (d / str(a.issue)).write_text(iso(utcnow()))
        print(f"cancel requested for #{a.issue}; the watchdog stops it within one poll interval")
        return 0
    return Dispatcher(cfg).run_once(dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
