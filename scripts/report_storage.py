"""One-document report archive storage and compatibility with historical layouts."""
import json
import re
import shutil
from decimal import Decimal
from pathlib import Path

SECTIONS = ("editorial", "metrics", "metadata")
LEGACY_RE = re.compile(r"(?:reports/(\d{4}-\d{2})/(\d{4}-W\d{2})|match-reviews/(\d{4}-\d{2})/(\d+))")
DOCUMENT_RE = re.compile(r"reports/(\d{4}-\d{2})/(weeks/(\d{4}-W\d{2})|matches/(\d+))\.json")


def document_path(legacy):
    match = LEGACY_RE.fullmatch(str(legacy))
    if not match:
        raise ValueError(f"Invalid legacy report path: {legacy}")
    season, week, match_season, mid = match.groups()
    return Path("reports") / (season or match_season) / ("weeks" if week else "matches") / f"{week or mid}.json"


def legacy_path(document):
    match = DOCUMENT_RE.fullmatch(str(document))
    if not match:
        raise ValueError(f"Invalid report document path: {document}")
    season, _, week, mid = match.groups()
    return Path("reports" if week else "match-reviews") / season / (week or mid)


def documents(root):
    return sorted(p for p in (Path(root) / "reports").glob("*/*/*.json")
                  if DOCUMENT_RE.fullmatch(p.relative_to(root).as_posix()))


def legacy_folders(root):
    root = Path(root)
    return sorted(p for top in ("reports", "match-reviews") for p in (root / top).glob("*/*")
                  if p.is_dir() and LEGACY_RE.fullmatch(p.relative_to(root).as_posix()))


def section_bytes(raw):
    """Extract exact JSON sections, retaining numerical representations and precision."""
    data = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    decoder = json.JSONDecoder(parse_float=Decimal)
    whitespace_re = re.compile(r"[ \t\n\r]*")

    def whitespace(i):
        return whitespace_re.match(data, i).end()
    pos = whitespace(0)
    if data[pos:pos + 1] != "{":
        raise ValueError("Report document must be an object")
    pos = whitespace(pos + 1)
    sections = {}
    while data[pos:pos + 1] != "}":
        key, pos = decoder.raw_decode(data, pos)
        pos = whitespace(pos)
        if data[pos:pos + 1] != ":" or key not in SECTIONS or key in sections:
            raise ValueError(f"Invalid or duplicate report section: {key!r}")
        start = whitespace(pos + 1)
        value, pos = decoder.raw_decode(data, start)
        if not isinstance(value, dict):
            raise ValueError(f"Report section {key} must be an object")
        # Undo the document envelope indentation when composing or materializing.
        section = data[start:pos]
        closing_indent = section.rsplit("\n", 1)[-1][:-1] if "\n" in section else ""
        if closing_indent and not closing_indent.strip():
            section = section.replace("\n" + closing_indent, "\n")
        sections[key] = (section + "\n").encode("utf-8")
        pos = whitespace(pos)
        if data[pos:pos + 1] == ",":
            pos = whitespace(pos + 1)
            if data[pos:pos + 1] == "}":
                raise ValueError("Trailing comma in report document")
        elif data[pos:pos + 1] != "}":
            raise ValueError("Invalid report document")
    if set(sections) != set(SECTIONS) or data[pos + 1:].strip():
        raise ValueError("Report document must contain editorial, metrics and metadata")
    return sections


def combine(sections):
    """Compose a document from existing JSON objects without rounding metrics."""
    lines = []
    for key in SECTIONS:
        value = sections[key].decode("utf-8").strip()
        lines.append(f'  "{key}": ' + value.replace("\n", "\n  "))
    raw = ("{\n" + ",\n".join(lines) + "\n}\n").encode("utf-8")
    section_bytes(raw)
    return raw


def read_document(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing regular report document: {path}")
    return section_bytes(path.read_bytes())


def unpack(document, folder):
    sections = read_document(document)
    folder.mkdir(parents=True, exist_ok=True)
    for key, raw in sections.items():
        (folder / f"{key}.json").write_bytes(raw)
    return folder


def materialize(root, dest):
    """Populate a separate directory with the historical three-file archive layout."""
    root, dest = Path(root).resolve(), Path(dest).resolve()
    if root == dest:
        raise ValueError("Report materialization requires a separate directory")
    for folder in legacy_folders(root):
        relative = folder.relative_to(root)
        if (root / document_path(relative)).exists():
            raise ValueError(f"Duplicate report archive: {relative}")
        shutil.copytree(folder, dest / relative, dirs_exist_ok=True, symlinks=True)
    for doc in documents(root):
        unpack(doc, dest / legacy_path(doc.relative_to(root)))
    return dest
