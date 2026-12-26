"""Publish one match's tags from the hosted tagger as a GitHub pull request.

Runs on the server (see docs/video-tagger.md, "Publishing from the website"):

  1. update a private working clone of the repository (PUBLISH_DIR) and check
     out the latest main;
  2. copy in the match's private tags.jsonl / videos.json (gitignored there);
  3. compile, validate and install with the unchanged pipeline. What the match's
     open pull request already holds goes on top of main first, rally by rally
     (tag_compile.carry_over), then the tags neither of them has;
  4. commit the result, push it to that pull request's branch, or to a new
     branch when the last one was merged or closed, and open or update the
     pull request.

Nothing is merged by git, so publishing cannot run into a merge conflict: a new
commit on an open pull request holds main plus the tags, and has both as parents.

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

# The files of a match that publishing writes.
PRODUCTS = ("manifest.json", "rallies.csv", "observations.json", "player-actions.json", "anchors.json",
            "statistics.json", tag_compile.MARKS, tag_compile.team_sheet.NAME)
HELPER = ".agents/skills/volleyball-match-analysis/scripts/export_helper.py"
BOT = {"GIT_AUTHOR_NAME": "HS11 tagger", "GIT_AUTHOR_EMAIL": "hs11-tagger@users.noreply.github.com",
       "GIT_COMMITTER_NAME": "HS11 tagger", "GIT_COMMITTER_EMAIL": "hs11-tagger@users.noreply.github.com"}


# The part of a pull request's text this tool writes; anything around it is left alone.
BODY_START, BODY_END = "<!-- tagger:start -->", "<!-- tagger:end -->"


class PublishError(RuntimeError):
    """kind tells the page what to say: "tags" (a tag needs a fix), "empty" (no tags yet),
    or None (whoever runs the tagger has to look)."""

    def __init__(self, message, kind=None):
        super().__init__(message)
        self.kind = kind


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
            self._set(match_id, state="failed", error=self.scrub(str(exc))[-1500:],
                      kind=getattr(exc, "kind", None))
        finally:
            with self._lock:
                self._running = None

    def scrub(self, text):
        return scrub(text, self.token)

    # -------------------------------------------------------------- the job
    def git(self, *args, cwd=None, check=True):
        r = subprocess.run(["git", *auth_args(self.token, self.remote_url), *args], cwd=cwd or self.workdir, capture_output=True, text=True,
                           encoding="utf-8", env={**self._base_env(), **BOT}, check=False)
        if check and r.returncode != 0:
            raise PublishError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()[-800:]}")
        return r

    def _base_env(self):
        return git_env(self.env)

    def run_py(self, *args):
        return subprocess.run([sys.executable, *args], cwd=self.workdir, capture_output=True, text=True,
                              env={**self._base_env(), "PYTHONDONTWRITEBYTECODE": "1"}, check=False)

    def publish(self, match_id):
        for _ in range(3):
            result = self._publish(match_id)
            if result is not None:
                return result
        raise PublishError("the pull request kept being merged or closed while publishing")

    def _publish(self, match_id):
        """One attempt; None when the pull request was merged or closed meanwhile."""
        tags = self.live_repo / "recordings/work" / match_id / "tagging"
        base = f"origin/{self.base}"

        self._set(match_id, step="updating the publishing copy of the repository")
        if not (self.workdir / ".git").is_dir():
            self.workdir.mkdir(parents=True, exist_ok=True)
            self.git("clone", "--quiet", "--no-tags", self.remote_url, str(self.workdir), cwd=self.workdir.parent)
        self.git("fetch", "--quiet", "--prune", "origin")
        self.git("reset", "--quiet", "--hard")
        self.git("clean", "-fdq")  # untracked files; ignored ones (recordings/work) stay
        self.git("checkout", "--quiet", "--detach", base)
        if not (self.workdir / "data/layout.json").is_file():
            raise PublishError("the publishing branch still uses the legacy layout; merge the storage upgrade into "
                               f"{self.base} before publishing tags")

        branch, pr = self._target(match_id)
        tip = f"origin/{branch}" if self._exists(f"origin/{branch}") else None
        before = self._units(base, match_id)
        sent = self._sent(match_id, base, tip, before) if tip else None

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
            raise PublishError("this match has no tags yet", kind="empty")
        try:
            cand, report = tag_compile.build_candidate(self.workdir, self.season, match_id, sent=sent)
        except tag_compile.TagError as exc:
            raise PublishError(str(exc), kind="tags") from exc
        except (tag_compile.roster_mod.RosterError, OSError, KeyError) as exc:
            raise PublishError(f"compile: {exc}") from exc
        body = self._body(tag_compile.published_changes(before, self._candidate_units(cand)))

        if not self._differs(cand, tip or base, match_id) and (tip is None or self._merges(tip, base)):
            # Already there. A push whose pull request call failed is recovered here.
            if tip:
                pr = self._sync_pr(pr, branch, match_id, body)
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
        # Newly created sidecars enter the privacy scan after they are staged.
        r = self.run_py("scripts/check_public_privacy.py")
        if r.returncode != 0:
            raise PublishError(f"privacy check failed: {(r.stderr or r.stdout).strip()[-800:]}")
        commit = self._commit(self._title(match_id), base, tip)

        self._set(match_id, step="pushing and opening the pull request")
        self.git("push", "--quiet", "origin", f"{commit}:refs/heads/{branch}")
        if pr and self.api("GET", f"/repos/{self.slug}/pulls/{pr['number']}")["state"] != "open":
            return None  # merged or closed just before the push, so this commit isn't in it: start over
        pr = self._sync_pr(pr, branch, match_id, body)
        return {"changed": True, "pr_url": pr["html_url"], "report": report}

    # ------------------------------------------------- branch and pull request
    def _exists(self, ref):
        return self.git("rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0

    def _target(self, match_id):
        """(branch, its open pull request or None): the match's open pull request, else the
        first branch name without one. A name whose pull request was merged or closed is
        never used again; a branch pushed without a pull request is picked up."""
        owner, n = self.slug.split("/")[0], 1
        while True:
            branch = f"tagger/{match_id}" + (f"-{n}" if n > 1 else "")
            prs = self.api("GET", f"/repos/{self.slug}/pulls?state=all&head={owner}:{branch}")
            opened = next((pr for pr in prs if pr["state"] == "open"), None)
            if opened or not prs:
                return branch, opened
            n += 1

    def _sync_pr(self, pr, branch, match_id, body):
        """Open the branch's pull request, or bring the tagger's part of its text up to date."""
        if pr is None:
            return self.api("POST", f"/repos/{self.slug}/pulls", {
                "title": self._title(match_id), "head": branch, "base": self.base, "body": body,
                "maintainer_can_modify": True})
        old = (pr.get("body") or "").replace("\r\n", "\n")
        if BODY_START in old and BODY_END in old:
            new = old[:old.index(BODY_START)] + body + old[old.index(BODY_END) + len(BODY_END):]
        else:
            new = f"{old}\n\n{body}".strip()
        if new != old:
            self.api("PATCH", f"/repos/{self.slug}/pulls/{pr['number']}", {"body": new})
        return pr

    def _commit(self, title, base, tip):
        """Commit the staged files on top of the base, and of the open pull request if there is one."""
        parents = [tip] if tip else []
        if not tip or self.git("merge-base", "--is-ancestor", base, tip, check=False).returncode != 0:
            parents.append(base)
        tree = self.git("write-tree").stdout.strip()
        commit = self.git("commit-tree", tree, *(x for p in parents for x in ("-p", p)), "-m", title).stdout.strip()
        self.git("reset", "--quiet", "--hard", commit)
        return commit

    def _merges(self, tip, base):
        """Whether GitHub can merge the open pull request as it is."""
        return (self.git("merge-base", "--is-ancestor", base, tip, check=False).returncode == 0
                or self.git("merge-tree", "--write-tree", base, tip, check=False).returncode == 0)

    # ------------------------------------------------------- comparing versions
    def _file(self, ref, match_id, name):
        r = self.git("show", f"{ref}:data/{self.season}/matches/{match_id}/{name}", check=False)
        return r.stdout if r.returncode == 0 else None

    def _units(self, ref, match_id):
        return tag_compile.load_units(lambda name: self._file(ref, match_id, name))

    @staticmethod
    def _candidate_file(cand, name):
        folder = {"rallies.csv": "export", tag_compile.MARKS: ".", tag_compile.team_sheet.NAME: "."}.get(name, "player-evidence")
        path = cand / folder / name
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def _candidate_units(self, cand):
        return tag_compile.load_units(lambda name: self._candidate_file(cand, name))

    def _sent(self, match_id, base, tip, now):
        """What the open pull request holds beyond the base branch."""
        start = self.git("merge-base", base, tip).stdout.strip()
        match = f"data/{self.season}/matches/{match_id}/"
        ours = [match + name for name in PRODUCTS]
        other = [f for f in self.git("diff", "--name-only", "--no-renames", "-z", start, tip).stdout.split("\0")
                 if f and f not in ours and f != "data/readiness.json"
                 and not f.startswith(("data/analytics/video/", "data/authoring/"))]
        if other:
            raise PublishError("the open pull request also changes files the tagger does not write, and updating it "
                               f"would drop them; merge or close it first: {', '.join(sorted(other)[:5])}")
        return tag_compile.carry_over(self._units(start, match_id), self._units(tip, match_id), now)

    def _stage_publication(self, match_id):
        """Keep the match and its regenerated public products in a single commit."""
        public_match = Path("data") / self.season / "matches" / match_id
        allowed = {str(public_match / name) for name in PRODUCTS}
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

    def _differs(self, cand, ref, match_id):
        """Whether the candidate differs from a published version in what tags decide.

        install stamps times and binds hashes, so comparing after install would
        always show changes; compare the rally log and the player evidence instead,
        without the hashes that install rebinds. The record of included tags counts too:
        a tag saved again with the same values must be known as published, or it would
        undo a correction made after it.
        """
        def content(text, name):
            if text is None or name == "rallies.csv":
                return text
            doc = json.loads(text)
            doc.pop("source_sha256", None)
            return doc

        return (any(content(self._candidate_file(cand, n), n) != content(self._file(ref, match_id, n), n)
                    for n in ("rallies.csv", "player-actions.json", "anchors.json", tag_compile.team_sheet.NAME))
                or self._candidate_units(cand)["marks"] != self._units(ref, match_id)["marks"])

    @staticmethod
    def _body(changes):
        """The tagger's part of the pull request text: every published value it would replace."""
        lines = [BODY_START, "Tags from the hosted HS11 tagger. Check the diff and CI before merging.", "",
                 f"- Rallies with a new ending: {changes['new']}",
                 f"- Other rallies updated: {changes['changed']}",
                 f"- Line-ups and substitutions updated: {'set ' + ', '.join(changes['sheets']) if changes['sheets'] else 'none'}", "",
                 "### Published values this replaces", ""]
        lines += [f"- {line}" for line in changes["lines"]] or ["None."]
        return "\n".join([*lines, BODY_END])
