"""Print a one-line summary of the committed data/readiness.json (for the job summary)."""
import json
import sys

KEYS = ("ready", "report_week", "blocking", "warnings", "fetch_age_hours", "fresh_until", "source_revision")

try:
    data = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "data/readiness.json", encoding="utf-8"))
    print("READINESS_PUBLISHED", json.dumps({k: data.get(k) for k in KEYS}, sort_keys=True))
except (OSError, ValueError) as exc:
    print("READINESS_PUBLISHED unavailable:", exc)
