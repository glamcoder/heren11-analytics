"""Season match storage and disposable views for the original calculators.

The separate team and player products exist only during calculation.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile


def is_consolidated(root):
    return (Path(root) / "data/layout.json").is_file()


def matches(root):
    return sorted(Path(root).glob("data/????-??/matches/[0-9]*"))


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def save(path, raw):
    """Replace a complete product atomically, preserving unchanged files."""
    if path.is_file() and path.read_bytes() == raw:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        staging = Path(out.name)
        try:
            out.write(raw)
            out.flush()
            os.chmod(staging, 0o644)
            os.replace(staging, path)
        finally:
            staging.unlink(missing_ok=True)


PLAYER_INPUTS = ("player-actions.json", "anchors.json", "roster.json")


def player_inputs(folder):
    """Fingerprint all optional evidence inputs, including their absence."""
    folder = Path(folder)
    inputs = {}
    for name in PLAYER_INPUTS:
        try:
            inputs[name] = hashlib.sha256((folder / name).read_bytes()).hexdigest()
        except FileNotFoundError:
            inputs[name] = None
    return inputs


def player_inputs_stale(folder, doc):
    """Detect any evidence change since statistics were published."""
    return not isinstance(doc, dict) or doc.get("player_inputs") != player_inputs(folder)


def publish_statistics(root, video):
    """Combine the two verified calculations. Withdraw products for held games."""
    root = Path(root)
    for folder in matches(root):
        if not folder.name.isdecimal() or folder.is_symlink():
            raise ValueError(f"Invalid match directory {folder}")
        target = folder / "statistics.json"
        source = video / "matches" / f"{folder.name}.json"
        if not source.exists():
            target.unlink(missing_ok=True)
            continue
        team = json.loads(source.read_bytes())
        if team["season"] != folder.parent.parent.name:
            target.unlink(missing_ok=True)  # never leave a product from a mismatched season
            continue
        player = video / "player-analysis" / source.name
        extension = json.loads(player.read_bytes()) if player.exists() else None
        if extension:
            extension["evidence_directory"] = folder.relative_to(root).as_posix()
        save(target, encode({"team": team, "player_analysis": extension,
                             "player_inputs": player_inputs(folder)}))
