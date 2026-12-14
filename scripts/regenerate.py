#!/usr/bin/env python3
"""Run the deterministic analytics, readiness, and authoring-bundle pipeline."""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_step(script, args, *, cwd, ok_codes=(0,)):
    cmd = [sys.executable, str(HERE / script), *args]
    res = subprocess.run(cmd, cwd=cwd)
    if res.returncode not in ok_codes:
        raise RuntimeError(f"{script} failed with exit code {res.returncode}")
    return res.returncode


def regenerate(mode, *, fetched_at=None, root=Path(".")):
    cwd = Path(root).resolve()
    if mode == "sync":
        if not fetched_at:
            raise ValueError("--fetched-at is required for --mode sync")
        run_step("analyze.py", [], cwd=cwd)
        run_step("analyze_recordings.py", [], cwd=cwd)
        run_step("readiness.py", ["--fetched-at", fetched_at], cwd=cwd, ok_codes=(0, 10))
    elif mode == "recordings":
        run_step("analyze_recordings.py", [], cwd=cwd)
        run_step("readiness.py", ["--carry-fetched-at"], cwd=cwd, ok_codes=(0, 10))
    else:
        raise ValueError(f"Unsupported mode: {mode}")
    run_step("authoring_bundle.py", ["--from-readiness"], cwd=cwd)
    run_step("authoring_bundle.py", ["--check-latest"], cwd=cwd)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=("sync", "recordings"), default="recordings")
    ap.add_argument("--fetched-at", help="ISO 8601 UTC timestamp for sync mode")
    ap.add_argument("--root", type=Path, default=Path("."))
    args = ap.parse_args(argv)
    try:
        regenerate(args.mode, fetched_at=args.fetched_at, root=args.root)
    except (ValueError, RuntimeError) as exc:
        print(f"REGENERATE_ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
