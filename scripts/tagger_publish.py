"""Publish one match's tags from the hosted tagger as a GitHub pull request.

Runs on the server (see docs/video-tagger.md, "Publishing from the website"):

  1. update a private working clone of the repository (PUBLISH_DIR) to the
     match's branch tagger/<id>, or start that branch from the latest main;
  2. copy in the match's private tags.jsonl / videos.json (gitignored there);
  3. compile, validate and install with the unchanged pipeline;
  4. commit, push the branch and open (or reuse) its pull request.

It never pushes to the base branch and never force-pushes. Merging stays a
human decision on GitHub. The token is sent only as an HTTP header to
github.com and is scrubbed from any error text shown on the page.
"""
import base64
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import authoring_bundle
import tag_compile

HELPER = ".agents/skills/volleyball-match-analysis/scripts/export_helper.py"
BOT = {"GIT_AUTHOR_NAME": "HS11 tagger", "GIT_AUTHOR_EMAIL": "hs11-tagger@users.noreply.github.com",
       "GIT_COMMITTER_NAME": "HS11 tagger", "GIT_COMMITTER_EMAIL": "hs11-tagger@users.noreply.github.com"}


class PublishError(RuntimeError):
    pass


def auth_args(token, remote_url):
    """git -c options sending the token as an HTTP header (never in the URL or on disk)."""
    if not (token and remote_url.startswith("https://")):
        return []
    cred = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return ["-c", f"http.extraHeader=Authorization: Basic {cred}"]


def git_env(extra=None):
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TZ")}
    env.setdefault("HOME", "/tmp")
    env["GIT_TERMINAL_PROMPT"] = "0"
    return {**env, **(extra or {})}


def scrub(text, token):
    """Remove the token, and its header form, from text shown on the page."""
    if token:
        text = text.replace(token, "***")
        text = text.replace(base64.b64encode(f"x-access-token:{token}".encode()).decode(), "***")
    return text


def github_api(token, method, path, body=None):
    """Minimal GitHub REST call; returns parsed JSON."""
    req = urllib.request.Request(
        "https://api.github.com" + path, method=method,
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "hs11-tagger"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as exc:
        raise PublishError(f"GitHub {method} {path}: {exc.code} {exc.read()[:300].decode(errors='replace')}") from exc


class Publisher:
    """One publish job at a time (they share the working clone)."""

    def __init__(self, live_repo, season, token, repo_slug, workdir, base="main",
                 remote_url=None, api=None, env=None):
        self.live_repo, self.season = Path(live_repo), season
        self.token, self.slug, self.base = token, repo_slug, base
        self.workdir = Path(workdir)
        self.remote_url = remote_url or f"https://github.com/{repo_slug}.git"
        self.api = api or (lambda method, path, body=None: github_api(token, method, path, body))
        self.env = dict(env or {})
        self.jobs = {}
        self._lock = threading.Lock()
        self._running = None

    # ------------------------------------------------------------------ state
    def status(self, match_id):
        with self._lock:
            return dict(self.jobs.get(match_id) or {"state": "idle"})

    def _set(self, match_id, **kw):
        with self._lock:
            self.jobs.setdefault(match_id, {}).update(kw)

    def start(self, match_id, by=None, background=True):
        with self._lock:
            if self._running:
                raise PublishError(f"match {self._running} is being published; try again in a minute")
            self._running = match_id
            self.jobs[match_id] = {"state": "running", "step": "starting", "by": by,
                                   "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        if background:
            threading.Thread(target=self._run, args=(match_id,), daemon=True).start()
        else:
            self._run(match_id)
        return self.status(match_id)

    def _run(self, match_id):
        try:
            result = self.publish(match_id)
            self._set(match_id, state="done", step="done", **result)
        except Exception as exc:  # shown on the page; never leak the token
            self._set(match_id, state="failed", error=self.scrub(str(exc))[-1500:])
        finally:
            with self._lock:
                self._running = None

    def scrub(self, text):
        return scrub(text, self.token)

    # -------------------------------------------------------------- the job
    def git(self, *args, cwd=None, check=True):
        r = subprocess.run(["git", *auth_args(self.token, self.remote_url), *args], cwd=cwd or self.workdir, capture_output=True, text=True,
                           env={**self._base_env(), **BOT}, check=False)
        if check and r.returncode != 0:
            raise PublishError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-800:]}")
        return r

    def _base_env(self):
        return git_env(self.env)

    def run_py(self, *args):
        return subprocess.run([sys.executable, *args], cwd=self.workdir, capture_output=True, text=True,
                              env={**self._base_env(), "PYTHONDONTWRITEBYTECODE": "1"}, check=False)

    def publish(self, match_id):
        branch = f"tagger/{match_id}"
        tags = self.live_repo / "recordings/work" / match_id / "tagging"

        self._set(match_id, step="updating the publishing copy of the repository")
        if not (self.workdir / ".git").is_dir():
            self.workdir.mkdir(parents=True, exist_ok=True)
            self.git("clone", "--quiet", "--no-tags", self.remote_url, str(self.workdir), cwd=self.workdir.parent)
        self.git("fetch", "--quiet", "--prune", "origin")
        self.git("reset", "--quiet", "--hard")
        self.git("clean", "-fdq")  # untracked files; ignored ones (recordings/work) stay
        has_branch = self.git("rev-parse", "--verify", "--quiet", f"origin/{branch}", check=False).returncode == 0
        if has_branch:
            self.git("checkout", "--quiet", "-B", branch, f"origin/{branch}")
            merged = self.git("merge", "--quiet", "--no-edit", f"origin/{self.base}", check=False)
            if merged.returncode != 0:
                self.git("merge", "--abort", check=False)
                raise PublishError(f"{branch} no longer merges with {self.base}: resolve it on GitHub first")
        else:
            self.git("checkout", "--quiet", "-B", branch, f"origin/{self.base}")

        if not (self.workdir / "data/layout.json").is_file():
            raise PublishError("the publishing branch still uses the legacy layout; merge the storage upgrade into "
                               f"{self.base} before publishing tags")
        self._set(match_id, step="compiling the tags")
        dest = self.workdir / "recordings/work" / match_id / "tagging"
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        for name in ("tags.jsonl", "videos.json"):
            if (tags / name).is_file():
                shutil.copy2(tags / name, dest / name)
        # Tags from people, or AI pre-tags (from the base branch) that count without a person.
        if not tag_compile.has_tags(self.workdir, self.season, match_id):
            raise PublishError("this match has no tags yet")
        try:
            cand, report = tag_compile.build_candidate(self.workdir, self.season, match_id)
        except (tag_compile.TagError, tag_compile.roster_mod.RosterError, OSError, KeyError) as exc:
            raise PublishError(f"compile: {exc}") from exc

        if not self._changes_published(cand, match_id):
            # Already on the branch. A push whose pull request call failed is recovered here.
            pr = self._pr_for_pushed_branch(branch, match_id, report)
            return {"changed": False, "pr_url": pr["html_url"] if pr else None, "report": report,
                    "message": "nothing new to publish: the published data already matches these tags"}

        self._set(match_id, step="validating")
        r = self.run_py(HELPER, "validate", str(cand))
        try:
            summary = json.loads(r.stdout) if r.stdout.strip() else {}
        except ValueError:
            summary = {}
        state = (summary.get("reconciliation") or {}).get("state")
        if r.returncode != 0 or state != "verified":
            raise PublishError(f"validation did not pass (reconciliation: {state or 'unknown'}): "
                               f"{(r.stderr or r.stdout).strip()[-800:]}")

        self._set(match_id, step="installing (regenerating analytics, privacy check)")
        r = self.run_py(HELPER, "install", str(cand))
        if r.returncode != 0:
            raise PublishError(f"install failed: {(r.stderr or r.stdout).strip()[-800:]}")

        self._set(match_id, step="committing")
        self._stage_publication(match_id)
        if self.git("diff", "--cached", "--quiet", check=False).returncode == 0:
            pr = self._pr_for_pushed_branch(branch, match_id, report)
            return {"changed": False, "pr_url": pr["html_url"] if pr else None, "report": report,
                    "message": "nothing new to publish: the published data already matches these tags"}
        # Newly created sidecars enter the privacy scan after they are staged.
        r = self.run_py("scripts/check_public_privacy.py")
        if r.returncode != 0:
            raise PublishError(f"privacy check failed: {(r.stderr or r.stdout).strip()[-800:]}")
        title = self._title(match_id)
        self.git("commit", "--quiet", "-m", title + "\n\n" + self._summary(report, summary))

        self._set(match_id, step="pushing and opening the pull request")
        self.git("push", "--quiet", "origin", f"{branch}:refs/heads/{branch}")
        pr = self._find_pr(branch) or self._open_pr(branch, title, self._summary(report, summary))
        return {"changed": True, "pr_url": pr["html_url"], "report": report}

    def _stage_publication(self, match_id):
        """Keep the match and its regenerated public products in a single commit."""
        public_match = Path("data") / self.season / "matches" / match_id
        allowed = {str(public_match / name) for name in (
            "manifest.json", "rallies.csv", "observations.json", "player-actions.json", "anchors.json",
            "statistics.json")}
        allowed.update(f"data/analytics/video/{name}.json" for name in (
            "current", "coverage", "opponents", "reconciliation"))
        allowed.add("data/readiness.json")
        params, _ = authoring_bundle.params_from_readiness(self.workdir)
        if params is not None:
            allowed.add(authoring_bundle.bundle_path(params["season"], params["report_week"]))

        # Regeneration also recomputes other matches. If any of their products
        # differ, staging the indexes alone would leave the commit inconsistent.
        changed = set(self.git("diff", "--name-only", "--no-renames", "-z", "HEAD").stdout.split("\0"))
        changed.update(self.git("ls-files", "--others", "--exclude-standard", "-z").stdout.split("\0"))
        changed.discard("")
        if changed - allowed:
            raise PublishError("regeneration changed files outside this match and its public indexes; "
                               "regenerate and publish the base data before retrying")
        if changed:
            self.git("add", "--", *sorted(changed))

    def _title(self, match_id):
        manifest = json.loads((tag_compile.paths(self.workdir, self.season, match_id)["published"] / "manifest.json")
                              .read_text(encoding="utf-8"))
        return f"Tags: {manifest['match_date']} {manifest['opponent']} ({match_id})"

    def _open_pr(self, branch, title, summary):
        return self.api("POST", f"/repos/{self.slug}/pulls", {
            "title": title, "head": branch, "base": self.base,
            "body": summary + "\n\nOpened from the hosted HS11 tagger. Check the diff and CI before merging.",
            "maintainer_can_modify": True})

    def _pr_for_pushed_branch(self, branch, match_id, report):
        """The branch's open PR; opened now if the branch is ahead of the base without one."""
        pr = self._find_pr(branch)
        if pr is not None:
            return pr
        ahead = self.git("rev-list", "--count", f"origin/{self.base}..origin/{branch}", check=False)
        if ahead.returncode != 0 or ahead.stdout.strip() in ("", "0"):
            return None  # no branch, or nothing on it the base lacks
        self._set(match_id, step="opening the pull request")
        return self._open_pr(branch, self._title(match_id), self._summary(report, {}))

    def _changes_published(self, cand, match_id):
        """Whether the candidate differs from the published match in what tags decide.

        install stamps times and binds hashes, so comparing after install would
        always show changes; compare the rally log and the player evidence instead,
        without the hashes that install rebinds.
        """
        paths = tag_compile.paths(self.workdir, self.season, match_id)
        pub, ev = paths["published"], paths["evidence"]

        def text(path):
            return path.read_text(encoding="utf-8") if path.is_file() else None

        def evidence(path):
            if not path.is_file():
                return None
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc.pop("source_sha256", None)
            return doc

        return (text(cand / "export/rallies.csv") != text(pub / "rallies.csv")
                or any(evidence(cand / "player-evidence" / n) != evidence(ev / n)
                       for n in ("player-actions.json", "anchors.json")))

    def _find_pr(self, branch):
        owner = self.slug.split("/")[0]
        prs = self.api("GET", f"/repos/{self.slug}/pulls?state=open&head={owner}:{branch}")
        return prs[0] if prs else None

    @staticmethod
    def _summary(report, summary):
        rec = summary.get("reconciliation") or {}
        lines = [f"- Tagged rallies: {report.get('tagged_rallies')}",
                 f"- Player actions: {report.get('player_actions')}",
                 f"- Reconciliation: {rec.get('state', 'unknown')}"]
        if report.get("lineups"):
            lines.append(f"- Starting lineups: {report['lineups']}")
        return "\n".join(lines)
