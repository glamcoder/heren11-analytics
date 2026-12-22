#!/usr/bin/env python3
"""Tell the Pages workflow whether published statistics lag behind the recordings.

Prints a GitHub step output (stale=true|false); the reasons go to stderr.
"""
import argparse
import sys
from pathlib import Path

from readiness import recording_stale_codes


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--root", type=Path, default=Path("."))
    codes = sorted(recording_stale_codes(p.parse_args(argv).root))
    for code in codes:
        print(f"DEPLOY_GATE: {code}", file=sys.stderr)
    if codes:
        print("DEPLOY_GATE: skipped; the site deploys after \"Analyze recordings\"", file=sys.stderr)
    print(f"stale={'true' if codes else 'false'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
