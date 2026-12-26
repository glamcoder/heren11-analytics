#!/usr/bin/env python3
"""Private Gemini YouTube evidence extraction. See --help."""
import argparse
import hashlib
import json
import math
import os
import logging
from pathlib import Path
import time
from urllib.parse import urlparse

LOG = logging.getLogger("gemini")
RETRYABLE = {429, 500, 502, 503, 504}

def retry_delay(attempt, base, cap):
    """Zero-based failed attempt; bounded exponential backoff."""
    return min(cap, base * 2 ** attempt)

ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = ROOT / ".claude/skills/gemini-video-evidence/prompt.md"

# JSON Schema is deliberately private interchange, not a production schema.
def enum(*values):
    return {"type": "string", "enum": list(values)}

def obj(**fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}

def array(items):
    return {"type": "array", "items": items}

def nullable(schema):
    return {"anyOf": [schema, {"type": "null"}]}

NUMBER = {"type": "number"}
TEXT = {"type": "string"}
INT = {"type": "integer"}
CONF = enum("high", "medium", "low", "unknown")
SIDE = enum("near", "far", "unknown")
CONTACT = obj(timestamp=NUMBER, team=SIDE,
              jersey_number=nullable(INT),
              action=enum("serve", "reception", "set", "attack", "block", "dig", "unknown"),
              outcome=enum("successful", "error", "continued_play", "unknown"),
              identity_source=enum("directly_observed", "tracked", "unknown"),
              identity_confidence=CONF, action_confidence=CONF, outcome_confidence=CONF,
              reception_quality=nullable({"type": "integer", "minimum": 0, "maximum": 3}),
              attack_outcome=nullable(enum("kill", "error", "blocked_terminal", "continued", "unknown")),
              identity_anchor_time=nullable(NUMBER))
SCHEMA = obj(
    ball_contacts=array(CONTACT),
    scoreboard_changes=array(obj(timestamp=NUMBER, home_points=INT, guest_points=INT,
                                 home_sets=INT, guest_sets=INT, confidence=CONF,
                                 status=enum("normal", "correction", "unexplained", "unknown"))),
    rally_segments=array(obj(start=nullable(NUMBER), end=nullable(NUMBER),
                             serving=SIDE, winner=SIDE, confidence=CONF,
                             competitive=enum("yes", "no", "unknown"))),
    orientation=array(obj(timestamp=NUMBER, hs11=SIDE, confidence=CONF)),
    rotation_evidence=array(obj(timestamp=NUMBER, label=enum("R1","R2","R3","R4","R5","R6","unknown"),
                                confidence=CONF, basis=enum("visible_formation","visible_zone_one","unknown"))),
    lineup_evidence=array(obj(timestamp=NUMBER, numbers=array(INT), confidence=CONF)),
    unresolved=array(TEXT), visibility_limitations=array(TEXT))


def timestamp(value):
    try:
        parts = value.split(":")
        if len(parts) > 3 or any(float(p) < 0 for p in parts):
            raise ValueError()
        result = sum(float(p) * 60 ** i for i, p in enumerate(reversed(parts)))
        if not math.isfinite(result):
            raise ValueError()
        return result
    except ValueError:
        raise argparse.ArgumentTypeError("Use seconds or HH:MM:SS") from None

def windows(start, end, size):
    while start < end:
        stop = min(start + size, end)
        yield start, stop
        start = stop

def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)

def validate_schema(data, schema, location="root"):
    if "anyOf" in schema:
        for option in schema["anyOf"]:
            try:
                validate_schema(data, option, location)
                return
            except ValueError:
                pass
        raise ValueError(location + ": no matching type")
    kind = schema["type"]
    valid = {"object": isinstance(data, dict), "array": isinstance(data, list),
             "string": isinstance(data, str), "integer": type(data) is int,
             "number": type(data) in (float, int), "null": data is None}[kind]
    if not valid:
        raise ValueError(location + ": invalid type")
    if kind == "number" and not math.isfinite(data):
        raise ValueError(location + ": nonfinite")
    if "enum" in schema and data not in schema["enum"]:
        raise ValueError(location + ": invalid enum")
    if "minimum" in schema and data < schema["minimum"] or "maximum" in schema and data > schema["maximum"]:
        raise ValueError(location + ": outside range")
    if kind == "object":
        if set(data) != set(schema["required"]):
            raise ValueError(location + ": unexpected fields")
        for key, value in data.items():
            validate_schema(value, schema["properties"][key], location + "." + key)
    if kind == "array":
        for index, value in enumerate(data):
            validate_schema(value, schema["items"], f"{location}[{index}]")

def validate_candidate(data, start=None, end=None):
    validate_schema(data, SCHEMA)
    for name in ("ball_contacts", "scoreboard_changes", "orientation",
                 "rotation_evidence", "lineup_evidence"):
        for event in data[name]:
            if start is not None and not start <= event["timestamp"] <= end:
                raise ValueError("Event outside clip")
    for event in data["ball_contacts"]:
        number = event["jersey_number"]
        if number is not None and not 0 <= number <= 999:
            raise ValueError("Invalid jersey")
        if (number is None) != (event["identity_source"] == "unknown"):
            raise ValueError("Identity source mismatch")
        if event["identity_source"] == "tracked":
            anchor = event["identity_anchor_time"]
            if anchor is None or anchor > event["timestamp"]:
                raise ValueError("Tracked identity lacks earlier anchor")
        if event["action"] != "reception" and event["reception_quality"] is not None:
            raise ValueError("Reception grade on other action")
        if event["action"] != "attack" and event["attack_outcome"] is not None:
            raise ValueError("Attack outcome on other action")
    for event in data["rally_segments"]:
        lo, hi = event["start"], event["end"]
        for t in (lo, hi):
            if t is not None and start is not None and not start <= t <= end:
                raise ValueError("Rally boundary outside clip")
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("Reversed rally")
    return data

def merge_chunks(chunks):
    """Keep raw candidates intact; flag near duplicates, never guess equivalence.

    The nonoverlapping core owns each timestamp. Overlap evidence is preserved
    separately for verification, rather than counting it twice.
    """
    result = {key: [] for key in SCHEMA["required"]}
    overlap = []
    for index, chunk in enumerate(chunks):
        candidate = chunk["candidate"]
        start, end = chunk["core_start"], chunk["core_end"]
        for key, values in candidate.items():
            for value in values:
                t = value.get("timestamp", value.get("start")) if isinstance(value, dict) else None
                if t is not None and not (start <= t < end or
                                          index == len(chunks)-1 and t == end):
                    overlap.append({"chunk": index, "kind": key, "evidence": value})
                else:
                    result[key].append(value)
    for key in ("ball_contacts", "scoreboard_changes", "orientation",
                "rotation_evidence", "lineup_evidence"):
        result[key].sort(key=lambda event: event["timestamp"])
    # Exact duplicate removal is safe only for identical records.
    for key, values in result.items():
        seen = set()
        result[key] = [v for v in values if not (json.dumps(v, sort_keys=True) in seen
                        or seen.add(json.dumps(v, sort_keys=True)))]
    result["overlap_evidence"] = overlap
    result["coverage"] = {"contacts": len(result["ball_contacts"]),
                          "attributed": sum(c["jersey_number"] is not None for c in result["ball_contacts"]),
                          "scoreboard_events": len(result["scoreboard_changes"])}
    return result

def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", required=True, help="Public YouTube video URL")
    p.add_argument("--match-id", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--start", type=timestamp, default=0)
    p.add_argument("--end", type=timestamp, required=True)
    p.add_argument("--fps", type=float, default=5)
    p.add_argument("--chunk-seconds", type=float, default=180)
    p.add_argument("--overlap-seconds", type=float, default=15)
    p.add_argument("--video-id", default="part1")
    p.add_argument("--thinking-level", choices=["minimal", "low", "medium", "high", "default"], default="medium")
    p.add_argument("--temperature", type=float)
    p.add_argument("--seed", type=int)
    p.add_argument("--max-output-tokens", type=int)
    p.add_argument("--assemble-only", action="store_true")
    p.add_argument("--resolution", choices=["low", "medium", "high"])
    p.add_argument("--retries", type=int, default=5, help="Additional attempts after the first (default: 5)")
    p.add_argument("--retry-delay", type=float, default=15, help="Initial retry delay in seconds")
    p.add_argument("--retry-max-delay", type=float, default=120, help="Maximum retry delay in seconds")
    p.add_argument("--quiet", action="store_true", help="Only log warnings and errors")
    p.add_argument("--run-id", default="gemini")
    p.add_argument("--dry-run", action="store_true")
    return p

def main():
    p = parser()
    a = p.parse_args()
    logging.basicConfig(level=logging.WARNING if a.quiet else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    run_started = time.monotonic()
    u = urlparse(a.url)
    if u.scheme != "https" or u.hostname not in {"youtube.com", "www.youtube.com", "youtu.be", "m.youtube.com"}:
        p.error("Expected HTTPS YouTube URL")
    if not a.match_id.isascii() or not a.match_id.isdigit():
        p.error("Expected numeric match ID")
    for value in (a.run_id, a.video_id):
        if not value or not all(c.isascii() and (c.isalnum() or c in "_-") for c in value):
            p.error("Invalid run or video ID")
    if not (a.end > a.start >= 0 and math.isfinite(a.fps) and 0 < a.fps <= 30
            and math.isfinite(a.chunk_seconds) and 1 <= a.chunk_seconds <= 600
            and 0 <= a.overlap_seconds < a.chunk_seconds
            and 0 <= a.retries <= 20
            and math.isfinite(a.retry_delay) and math.isfinite(a.retry_max_delay)
            and 0 <= a.retry_delay <= a.retry_max_delay <= 600):
        p.error("Invalid interval, fps, chunk size or retries")
    prompt_template = PROMPT_PATH.read_text()
    plan = {k: v for k, v in vars(a).items() if k not in {"dry_run", "retries", "assemble_only", "retry_delay", "retry_max_delay", "quiet"}}
    plan["prompt_sha256"] = hashlib.sha256(prompt_template.encode()).hexdigest()
    plan["schema_sha256"] = hashlib.sha256(json.dumps(SCHEMA, sort_keys=True).encode()).hexdigest()
    out = ROOT / "recordings" / "work" / a.match_id / a.run_id
    core_windows = list(windows(a.start, a.end, a.chunk_seconds))
    LOG.info("Model=%s | interval=%g-%gs | fps=%g | thinking=%s | resolution=%s",
             a.model, a.start, a.end, a.fps, a.thinking_level, a.resolution or "default")
    LOG.info("Plan: %d chunks | core=%gs | overlap=%gs | up to %d attempts per chunk",
             len(core_windows), a.chunk_seconds, a.overlap_seconds, a.retries + 1)
    LOG.info("Private workspace: %s", out.relative_to(ROOT))
    if a.dry_run:
        print(json.dumps({"directory": str(out), "windows": list(windows(a.start, a.end, a.chunk_seconds))}, indent=2))
        return
    if not a.assemble_only:
        LOG.info("Loading Google GenAI SDK and checking API credentials")
        from google import genai
        from google.genai import types
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            p.error("Set GEMINI_API_KEY or GOOGLE_API_KEY")
    out.mkdir(parents=True, exist_ok=True)
    if not out.resolve().is_relative_to((ROOT / "recordings" / "work").resolve()):
        p.error("Output must remain inside private work directory")
    plan_path = out / "plan.json"
    if plan_path.exists():
        LOG.info("Checking existing run plan for resume")
        if json.loads(plan_path.read_text()) != plan:
            p.error("Run parameters/contracts changed; choose another --run-id")
    else:
        write_json(plan_path, plan)
        LOG.info("Saved new run plan")
    client = None if a.assemble_only else genai.Client(api_key=key)
    chunks = []
    for index, (core_start, core_end) in enumerate(core_windows):
        start = max(a.start, core_start - a.overlap_seconds)
        end = min(a.end, core_end + a.overlap_seconds)
        path = out / f"chunk-{index:04d}.json"
        LOG.info("Chunk %d/%d (index %d): core %g-%gs; requested video %g-%gs",
                 index + 1, len(core_windows), index, core_start, core_end, start, end)
        if path.exists():
            saved = json.loads(path.read_text())
            if (saved["start"], saved["end"], saved["core_start"], saved["core_end"]) != (start, end, core_start, core_end):
                p.error("Checkpoint interval mismatch")
            validate_candidate(saved["candidate"], start, end)
            chunks.append(saved)
            LOG.info("Checkpoint validated; skipping completed chunk %d", index)
            continue
        if a.assemble_only:
            p.error("Missing checkpoint; run extraction first")
        prompt = prompt_template + f"\nVideo interval: {start:g} to {end:g} absolute seconds; FPS {a.fps:g}."
        part = types.Part(
            file_data=types.FileData(file_uri=a.url, mime_type="video/mp4"),
            video_metadata=types.VideoMetadata(start_offset=f"{start:g}s",
                                               end_offset=f"{end:g}s", fps=a.fps))
        config = {"response_mime_type": "application/json", "response_json_schema": SCHEMA}
        for name in ("temperature", "seed", "max_output_tokens"):
            if getattr(a, name) is not None:
                config[name] = getattr(a, name)
        if a.thinking_level != "default":
            config["thinking_config"] = types.ThinkingConfig(thinking_level=a.thinking_level.upper())
        if a.resolution:
            config["media_resolution"] = "MEDIA_RESOLUTION_" + a.resolution.upper()
        for attempt in range(a.retries + 1):
            attempt_started = time.monotonic()
            LOG.info("Chunk %d: sending API request, attempt %d/%d (waiting for response)",
                     index, attempt + 1, a.retries + 1)
            try:
                response = client.models.generate_content(
                    model=a.model, contents=[types.Content(role="user", parts=[part, types.Part(text=prompt)])],
                    config=types.GenerateContentConfig(**config))
                LOG.info("Chunk %d: response received after %.1fs; validating JSON",
                         index, time.monotonic() - attempt_started)
                candidate = validate_candidate(json.loads(response.text or ""), start, end)
                usage = response.usage_metadata
                saved = {"start": start, "end": end, "core_start": core_start,
                         "core_end": core_end, "candidate": candidate,
                         "usage": usage.model_dump(mode="json") if usage else None}
                write_json(path, saved)
                chunks.append(saved)
                LOG.info("Chunk %d: saved %s | contacts=%d | scoreboard events=%d | rally segments=%d",
                         index, path.name, len(candidate["ball_contacts"]),
                         len(candidate["scoreboard_changes"]), len(candidate["rally_segments"]))
                if usage:
                    LOG.info("Tokens: input=%s | output=%s | thinking=%s | total=%s",
                             getattr(usage, "prompt_token_count", None),
                             getattr(usage, "candidates_token_count", None),
                             getattr(usage, "thoughts_token_count", None),
                             getattr(usage, "total_token_count", None))
                break
            except Exception as exc:
                code = getattr(exc, "code", None)
                write_json(out / f"error-{index:04d}.json",
                           {"attempt": attempt + 1, "type": type(exc).__name__, "code": code})
                LOG.warning("Chunk %d: attempt %d/%d failed after %.1fs (%s, HTTP %s)",
                            index, attempt + 1, a.retries + 1,
                            time.monotonic() - attempt_started, type(exc).__name__, code)
                if code not in RETRYABLE or attempt == a.retries:
                    raise SystemExit(f"Chunk {index} failed ({type(exc).__name__}, {code}); resume same command") from None
                delay = retry_delay(attempt, a.retry_delay, a.retry_max_delay)
                LOG.warning("Transient API error; retrying in %gs", delay)
                time.sleep(delay)
    LOG.info("Assembling %d validated chunks", len(chunks))
    merged = merge_chunks(chunks)
    write_json(out / "raw-evidence.json", merged)
    LOG.info("Finished in %.1fs | contacts=%d | attributed=%d | scoreboard events=%d",
             time.monotonic() - run_started, merged["coverage"]["contacts"],
             merged["coverage"]["attributed"], merged["coverage"]["scoreboard_events"])
    print("Raw evidence saved privately to raw-evidence.json. Reconcile and validate before binding or publication.", flush=True)

if __name__ == "__main__":
    main()
