#!/usr/bin/env python3
"""Copy tag logs between the hosted tagger (NAS) and this checkout.

  apps/deploy/sync_tags.py status            line counts on each side
  apps/deploy/sync_tags.py pull [--match-id ID] [--dry-run]
  apps/deploy/sync_tags.py push [--match-id ID] [--dry-run]

A log (recordings/work/<id>/tagging/tags.jsonl) is append-only and replays in
order of each event's server time, so syncing only ever appends the lines one
side is missing. Nothing is overwritten or removed. videos.json is copied only
when the other side has none; differing copies are reported, not replaced.

`pull` is the usual direction: bring the team's tags home, then compile and
install here. Use `push` to seed the NAS with tags made locally; do it while
nobody is tagging.

Reads NAS_SSH and NAS_DIR from apps/deploy/remote.env.
"""
import argparse
import atexit
import io
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import tag_compile  # noqa: E402

LOCAL_WORK = REPO / "recordings/work"
MATCH_ID = re.compile(r"^\d{5,9}$")
FILES = ("tags.jsonl", "videos.json")


def read_remote_env(path=None):
    path = Path(path or os.environ.get("TAGGER_REMOTE_ENV") or HERE / "remote.env")
    if not path.is_file():
        sys.exit(f"missing {path} (copy remote.env.example and fill it in)")
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip("\"'")
    if not env.get("NAS_SSH") or not re.fullmatch(r"/[\w./-]+", env.get("NAS_DIR", "")):
        sys.exit("remote.env needs NAS_SSH and an absolute NAS_DIR")
    return env


def lines_of(text):
    return [ln for ln in text.splitlines() if ln.strip()]


def missing(source, target):
    """Lines of source not in target, in source order."""
    have = set(target)
    return [ln for ln in source if ln not in have]


def plan(local, remote, direction):
    """Per match: lines to append and videos.json to copy, for one direction.

    local/remote: {match_id: {"tags.jsonl": text, "videos.json": text}}.
    """
    src, dst = (remote, local) if direction == "pull" else (local, remote)
    out, notes = {}, []
    for mid in sorted(src):
        add = missing(lines_of(src[mid].get("tags.jsonl", "")), lines_of(dst.get(mid, {}).get("tags.jsonl", "")))
        if add:
            # The merged log must still replay: refuse to spread a broken line.
            tag_compile.replay(lines_of(dst.get(mid, {}).get("tags.jsonl", "")) + add)
        videos = None
        sv, dv = src[mid].get("videos.json"), dst.get(mid, {}).get("videos.json")
        if sv is not None and dv is None:
            videos = sv
        elif sv is not None and sv.strip() != dv.strip():
            notes.append(f"{mid}: videos.json differs on the two sides; left as is")
        if add or videos is not None:
            out[mid] = {"append": add, "videos": videos}
    return out, notes


def read_local(match_id=None):
    out = {}
    for d in sorted(LOCAL_WORK.glob("*/tagging")) if LOCAL_WORK.is_dir() else []:
        mid = d.parent.name
        if not MATCH_ID.match(mid) or (match_id and mid != match_id):
            continue
        files = {f: (d / f).read_text(encoding="utf-8") for f in FILES if (d / f).is_file()}
        if files:
            out[mid] = files
    return out


def connect(env):
    """Log in once; ssh() then reuses this connection, so a password is asked for only once."""
    folder = tempfile.mkdtemp(prefix="hs11-ssh.", dir="/tmp")  # short: socket paths are limited to about 100 characters
    env["SSH_OPTS"] = ["-o", f"ControlPath={folder}/s"]

    def close():
        subprocess.run(["ssh", *env["SSH_OPTS"], "-O", "exit", env["NAS_SSH"]], capture_output=True, check=False)
        shutil.rmtree(folder, ignore_errors=True)

    atexit.register(close)
    if subprocess.run(["ssh", *env["SSH_OPTS"], "-o", "ControlMaster=yes", "-o", "ControlPersist=120", "-fN",
                       env["NAS_SSH"]], check=False).returncode != 0:
        sys.exit(f"SSH to {env['NAS_SSH']} failed")


def ssh(env, command, data=None):
    r = subprocess.run(["ssh", *env.get("SSH_OPTS", []), env["NAS_SSH"], command], input=data, capture_output=True, check=False)
    if r.returncode != 0:
        sys.exit(f"ssh failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def read_remote(env, match_id=None):
    work = f"{env['NAS_DIR']}/work"
    raw = ssh(env, f"cd {shlex.quote(work)} 2>/dev/null || exit 0; "
                   f"find . -path './*/tagging/tags.jsonl' -o -path './*/tagging/videos.json' | tar -cf - -T -")
    out = {}
    if not raw:
        return out
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for m in tar.getmembers():
            parts = Path(m.name).parts[-3:]
            if not m.isfile() or len(parts) != 3 or parts[1] != "tagging" or parts[2] not in FILES:
                continue
            mid = parts[0]
            if MATCH_ID.match(mid) and (not match_id or mid == match_id):
                out.setdefault(mid, {})[parts[2]] = tar.extractfile(m).read().decode("utf-8")
    return out


def apply_pull(changes):
    for mid, c in changes.items():
        d = LOCAL_WORK / mid / "tagging"
        d.mkdir(parents=True, exist_ok=True)
        if c["append"]:
            log = d / "tags.jsonl"
            existing = log.read_text(encoding="utf-8") if log.is_file() else ""
            with log.open("a", encoding="utf-8") as fh:
                if existing and not existing.endswith("\n"):
                    fh.write("\n")
                fh.write("\n".join(c["append"]) + "\n")
        if c["videos"] is not None:
            (d / "videos.json").write_text(c["videos"], encoding="utf-8")


def apply_push(env, changes):
    for mid, c in changes.items():
        d = shlex.quote(f"{env['NAS_DIR']}/work/{mid}/tagging")
        if c["append"]:
            body = ("\n".join(c["append"]) + "\n").encode("utf-8")
            # Start on a fresh line even if the remote file lacks a final newline.
            ssh(env, f"mkdir -p {d} && f={d}/tags.jsonl && "
                     f"{{ [ -s \"$f\" ] && [ \"$(tail -c1 \"$f\")\" != \"\" ] && echo; cat; }} >> \"$f\"", body)
        if c["videos"] is not None:
            ssh(env, f"mkdir -p {d} && cat > {d}/videos.json", c["videos"].encode("utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("status", "pull", "push"))
    ap.add_argument("--match-id")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if args.match_id and not MATCH_ID.match(args.match_id):
        sys.exit("--match-id must be digits")
    env = read_remote_env()
    connect(env)
    local, remote = read_local(args.match_id), read_remote(env, args.match_id)

    if args.command == "status":
        print(f"{'match':<10} {'local':>6} {'NAS':>6} {'pull':>6} {'push':>6}")
        for mid in sorted(set(local) | set(remote)):
            lo, re_ = lines_of(local.get(mid, {}).get("tags.jsonl", "")), lines_of(remote.get(mid, {}).get("tags.jsonl", ""))
            print(f"{mid:<10} {len(lo):>6} {len(re_):>6} {len(missing(re_, lo)):>6} {len(missing(lo, re_)):>6}")
        return 0

    try:
        changes, notes = plan(local, remote, args.command)
    except tag_compile.TagError as exc:
        sys.exit(f"refusing to sync: {exc}")
    for n in notes:
        print("note:", n)
    if not changes:
        print("Nothing to", args.command)
        return 0
    for mid, c in changes.items():
        extra = " + videos.json" if c["videos"] is not None else ""
        print(f"{args.command} {mid}: {len(c['append'])} new line(s){extra}")
    if args.dry_run:
        return 0
    if args.command == "pull":
        apply_pull(changes)
    else:
        apply_push(env, changes)
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
