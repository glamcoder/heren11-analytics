"""Run one SELECT written by an LLM in a process of its own: sqlbox.py DATABASE, limits and SQL as JSON on stdin.

A single SQL function call can't be interrupted from inside, and memory limits inside SQLite don't cover
Python. A separate process can be stopped at any moment and has its own memory limit. Standard library only.
"""
import json
import resource
import sqlite3
import sys
from pathlib import Path


def authorize(action, arg1, arg2, _db, _trigger):
    """Reading our own tables and nothing else."""
    if action == sqlite3.SQLITE_READ:
        # Names of WITH tables come through here too, so this lists what is internal, not what is allowed.
        return sqlite3.SQLITE_DENY if (arg1 or "").lower().startswith(("sqlite_", "reports_fts", "pragma_")) else sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_DENY if arg2 in ("load_extension", "fts5", "zeroblob", "randomblob") else sqlite3.SQLITE_OK
    return sqlite3.SQLITE_OK if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE) else sqlite3.SQLITE_DENY


def run(database, sql, max_rows, max_chars):
    db = sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 200_000)
    db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 100)
    db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
    db.execute("PRAGMA temp_store = MEMORY")
    db.set_authorizer(authorize)
    try:
        cursor = db.execute(sql)
        if not cursor.description:
            return {"error": "only SELECT queries are possible"}
        rows, size = [], 0
        for r in cursor:
            row = [v.hex()[:100] if isinstance(v, bytes) else v for v in r]
            size += len(json.dumps(row, ensure_ascii=False))
            if len(rows) == max_rows or size > max_chars:
                return {"columns": [c[0] for c in cursor.description], "rows": rows, "cut": True}
            rows.append(row)
        return {"columns": [c[0] for c in cursor.description], "rows": rows, "cut": False}
    except (sqlite3.Error, sqlite3.Warning) as exc:
        if "prohibited" in str(exc) or "not authorized" in str(exc):
            return {"error": "only SELECT on the described tables is possible"}
        return {"error": f"SQL error: {exc}"}


if __name__ == "__main__":
    job = json.load(sys.stdin)
    for limit, value in ((resource.RLIMIT_AS, job["memory"]), (resource.RLIMIT_CPU, job["seconds"] + 1)):
        try:
            resource.setrlimit(limit, (value, value))
        except (ValueError, OSError):  # macOS has no usable address space limit; the server runs on Linux
            pass
    try:
        answer = run(sys.argv[1], job["sql"], job["rows"], job["chars"])
    except MemoryError:
        answer = {"error": "the query needs too much memory. Aggregate, or select fewer columns"}
    json.dump(answer, sys.stdout)
