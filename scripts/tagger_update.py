"""Pull the latest published match data from GitHub into the hosted tagger.

The deployed code (/repo) is read-only and only changes on a deploy. With
TAGGER_DATA_DIR set, the "Pull from GitHub" button on the match list fetches
the base branch (main) and unpacks it as a new snapshot:

  DATA_DIR/git.git          shallow bare repository (fetch only)
  DATA_DIR/snapshots/<sha>  one unpacked commit; the tagger reads match data from it
  DATA_DIR/CURRENT          names the snapshot in use (switched atomically)

A page reading a match during a pull still sees the previous snapshot whole.
Tags never live here: they stay in the work folder. The tagger reads the newer
of the current snapshot and the deployed copy (by commit date), so a deploy of a
newer main is not hidden by an older pull.
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import tarfile
import threading
from pathlib import Path

from tagger_publish import auth_args, git_env, scrub

META = ".tagger-snapshot.json"


class UpdateError(RuntimeError):
    pass


def _date(value):
    try:
        return dt.datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def deployed_revision(repo):
    """{sha, date} of the deployed copy from REVISION / REVISION_DATE (written by deploy.sh)."""
    repo = Path(repo)
    read = lambda n: (repo / n).read_text(encoding="utf-8").strip() if (repo / n).is_file() else None
    return {"sha": read("REVISION"), "date": read("REVISION_DATE")}


class Updater:
    """One pull at a time; status() is what the page polls."""

    def __init__(self, data_dir, repo_slug, token=None, base="main", remote_url=None, fallback=None):
        self.data_dir = Path(data_dir)
        self.token, self.base = token, base
        self.remote_url = remote_url or f"https://github.com/{repo_slug}.git"
        self.fallback = Path(fallback) if fallback else None
        self.job = {"state": "idle"}
        self._lock = threading.Lock()

    # ------------------------------------------------------------ snapshot
    def _snapshot(self):
        cur = self.data_dir / "CURRENT"
        if not cur.is_file():
            return None, None
        name = cur.read_text(encoding="utf-8").strip()
        snap = self.data_dir / "snapshots" / name
        if not name or "/" in name or not (snap / META).is_file():
            return None, None
        return snap, json.loads((snap / META).read_text(encoding="utf-8"))

    def current(self):
        """(root, info): the snapshot when it is newer than the deployed copy, else (None, deployed info)."""
        snap, meta = self._snapshot()
        deployed = dict(deployed_revision(self.fallback), source="deploy") if self.fallback else None
        if snap is not None:
            mine, theirs = _date(meta.get("date")), _date((deployed or {}).get("date"))
            if theirs is None or mine is None or mine >= theirs:
                return snap, dict(meta, source="github")
        return None, deployed

    # --------------------------------------------------------------- job
    def status(self):
        with self._lock:
            out = dict(self.job)
        out["current"] = self.current()[1]
        return out

    def start(self, by=None, background=True):
        with self._lock:
            if self.job.get("state") == "running":
                raise UpdateError("a pull is already running")
            self.job = {"state": "running", "step": "fetching", "by": by,
                        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        if background:
            threading.Thread(target=self._run, daemon=True).start()
        else:
            self._run()
        return self.status()

    def _run(self):
        try:
            result = self.pull()
            with self._lock:
                self.job.update(state="done", step="done", **result,
                                finished_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
        except Exception as exc:  # shown on the page; never leak the token
            with self._lock:
                self.job.update(state="failed", error=scrub(str(exc), self.token)[-1500:])

    def git(self, *args, stdout=None):
        cmd = ["git", *auth_args(self.token, self.remote_url), "--git-dir", str(self.data_dir / "git.git"), *args]
        if stdout is not None:
            return subprocess.Popen(cmd, stdout=stdout, stderr=subprocess.PIPE, env=git_env())
        r = subprocess.run(cmd, capture_output=True, text=True, env=git_env(), check=False)
        if r.returncode != 0:
            raise UpdateError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-800:]}")
        return r.stdout.strip()

    def pull(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not (self.data_dir / "git.git" / "HEAD").is_file():
            self.git("init", "--quiet", "--bare")
        ref = f"refs/remotes/origin/{self.base}"
        self.git("fetch", "--quiet", "--no-tags", "--depth", "1", self.remote_url, f"+refs/heads/{self.base}:{ref}")
        sha = self.git("rev-parse", f"{ref}^{{commit}}")
        date = self.git("show", "-s", "--format=%cI", sha)
        before = self.current()[1] or {}
        snap, meta = self._snapshot()
        if meta and meta.get("sha") == sha:
            return {"changed": before.get("sha") != sha, "sha": sha, "date": date}

        with self._lock:
            self.job["step"] = "unpacking"
        snaps = self.data_dir / "snapshots"
        name = sha[:12]
        tmp = snaps / f".{name}.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        try:
            with self.git("archive", "--format=tar", sha, stdout=subprocess.PIPE) as proc:
                with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
                    kw = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
                    tar.extractall(tmp, **kw)
                err = proc.stderr.read().decode(errors="replace")
            if proc.returncode != 0:
                raise UpdateError(f"git archive failed: {err.strip()[-800:]}")
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        if not (tmp / "recordings/matches").is_dir() and not any((tmp / "data").glob("*/matches/*/manifest.json")):
            shutil.rmtree(tmp, ignore_errors=True)
            raise UpdateError(f"{self.base} has no published match data")
        (tmp / META).write_text(json.dumps({"sha": sha, "date": date, "pulled_at": dt.datetime.now(
            dt.timezone.utc).isoformat(timespec="seconds")}) + "\n", encoding="utf-8")
        final = snaps / name
        shutil.rmtree(final, ignore_errors=True)
        tmp.rename(final)
        cur = self.data_dir / ".CURRENT.tmp"
        cur.write_text(name + "\n", encoding="utf-8")
        os.replace(cur, self.data_dir / "CURRENT")
        self._prune(name, snap.name if snap else None)
        after = self.current()[1] or {}
        return {"changed": after.get("sha") != before.get("sha"), "sha": sha, "date": date}

    def _prune(self, current, previous):
        keep = {current, previous}
        for d in (self.data_dir / "snapshots").iterdir():
            if d.is_dir() and d.name not in keep:
                shutil.rmtree(d, ignore_errors=True)
