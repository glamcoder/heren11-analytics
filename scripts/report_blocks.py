"""Validation of composable report blocks. Standard library only. The website renders them (website/src/components/blocks)."""
import re
from urllib.parse import parse_qs, urlsplit


class EditorialError(ValueError):
    """Raised when an editorial.json payload violates the block schema."""


_INLINE_TOKEN = re.compile(
    r"`([^`]+)`"
    r"|\[([^\]]+)\]\(([^)\s]+)\)"
    r"|\*\*(.+?)\*\*"
)
_SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")

_VALID_BLOCK_TYPES = frozenset({
    "prose",
    "callout",
    "courtside_card",
    "priority_list",
    "card_grid",
    "table",
    "bar_chart",
    "phase_stack",
    "drawer",
    "widget",
    "video_embed",
})
_WEEKLY_BLOCK_TYPES = _VALID_BLOCK_TYPES - {"video_embed"}
_YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"})
_YOUTUBE_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
_CALLOUT_TONES = frozenset({"muted", "info", "key", "warn"})
_CARD_ACCENTS = frozenset({"none", "warn", "bad", "good", "plan"})
_PILL_TONES = frozenset({"neutral", "primary", "good", "warn"})
_BAR_TONES = frozenset({"us", "them", "muted", "gap"})
_PHASE_KINDS = frozenset({"serve", "rec", "fa", "tr", "unk"})
_ROW_CLASSES = frozenset({"ours", "row-opp"})
MAX_DRAWER_DEPTH = 4


def is_safe_href(href):
    """Allow https/http URLs, fragments, and relative paths; reject script/data URIs."""
    if not isinstance(href, str):
        return False
    cleaned = href.strip()
    if not cleaned or any(ord(c) < 32 for c in cleaned):
        return False
    if cleaned.startswith("//"):
        return False
    match = _SCHEME_RE.match(cleaned)
    if match:
        return match.group(1).lower() in ("https", "http")
    # Also ensure control-char / whitespace tricks like "java\nscript:" never pass
    if ":" in cleaned.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]:
        return False
    return True


def _validate_safe_href(href, path):
    if not is_safe_href(href):
        raise EditorialError(f"{path}: unsafe or empty link href: {href!r}")


def youtube_video_id(url):
    """Return the 11-character YouTube video id for a public watch/short/live URL, else None."""
    if not isinstance(url, str) or not is_safe_href(url):
        return None
    parts = urlsplit(url.strip())
    if parts.scheme.lower() != "https":
        return None
    host = parts.netloc.lower()
    if host not in _YOUTUBE_HOSTS:
        return None
    path = parts.path.rstrip("/")
    segments = [seg for seg in path.split("/") if seg]
    if host in ("youtu.be", "www.youtu.be"):
        if len(segments) == 1 and _YOUTUBE_ID_RE.fullmatch(segments[0]):
            return segments[0]
        return None
    if len(segments) == 2 and segments[0] in ("watch", "shorts", "live", "embed") and _YOUTUBE_ID_RE.fullmatch(segments[1]):
        return segments[1]
    if len(segments) == 1 and segments[0] == "watch":
        vid = (parse_qs(parts.query).get("v") or [""])[0]
        if _YOUTUBE_ID_RE.fullmatch(vid):
            return vid
    return None


def _validate_inline_links(text, path):
    for match in _INLINE_TOKEN.finditer(text):
        if match.group(3) is not None:
            _validate_safe_href(match.group(3), f"{path} inline link")


def validate_bi_text(value, path, *, require_bilingual=True):
    """Validate neutral strings or strict {en, ru} bilingual text objects."""
    if isinstance(value, str):
        if require_bilingual:
            raise EditorialError(f"{path}: expected bilingual {{en, ru}} object, got plain string")
        if not value.strip():
            raise EditorialError(f"{path}: string must be non-empty")
        _validate_inline_links(value, path)
        return value
    if not isinstance(value, dict):
        raise EditorialError(f"{path}: expected string or {{en, ru}} object")
    if set(value.keys()) != {"en", "ru"}:
        raise EditorialError(f"{path}: bilingual object must have exact keys 'en' and 'ru', got {sorted(value.keys())}")
    for lang in ("en", "ru"):
        item = value[lang]
        if not isinstance(item, str) or not item.strip():
            raise EditorialError(f"{path}.{lang}: must be a non-empty string")
        _validate_inline_links(item, f"{path}.{lang}")
    return value


def _check_keys(obj, required, optional, path):
    if not isinstance(obj, dict):
        raise EditorialError(f"{path}: expected JSON object")
    missing = [k for k in required if k not in obj]
    if missing:
        raise EditorialError(f"{path}: missing required field(s): {', '.join(missing)}")
    unknown = set(obj.keys()) - set(required) - set(optional)
    if unknown:
        raise EditorialError(f"{path}: unsupported field(s): {', '.join(sorted(unknown))}")


def _validate_link(link, path):
    _check_keys(link, ("label", "href"), (), path)
    validate_bi_text(link["label"], f"{path}.label", require_bilingual=True)
    _validate_safe_href(link["href"], f"{path}.href")


def validate_blocks(blocks, *, allowed_widgets, path="blocks", depth=0, allowed_types=None):
    """Validate a list of composable report blocks recursively."""
    if depth > MAX_DRAWER_DEPTH:
        raise EditorialError(f"{path}: drawer nesting exceeds maximum depth {MAX_DRAWER_DEPTH}")
    if not isinstance(blocks, list):
        raise EditorialError(f"{path}: expected list of blocks")
    valid_types = _VALID_BLOCK_TYPES if allowed_types is None else frozenset(allowed_types)
    for idx, block in enumerate(blocks):
        bpath = f"{path}[{idx}]"
        if not isinstance(block, dict):
            raise EditorialError(f"{bpath}: expected block object")
        btype = block.get("type")
        if btype not in valid_types:
            raise EditorialError(f"{bpath}: unsupported block type {btype!r}")

        if btype == "video_embed":
            _check_keys(block, ("type", "url"), ("title",), bpath)
            if youtube_video_id(block["url"]) is None:
                raise EditorialError(f"{bpath}.url: expected a public https YouTube video URL, got {block['url']!r}")
            if "title" in block:
                validate_bi_text(block["title"], f"{bpath}.title", require_bilingual=True)

        elif btype == "prose":
            _check_keys(block, ("type", "text"), ("tone",), bpath)
            validate_bi_text(block["text"], f"{bpath}.text", require_bilingual=True)
            tone = block.get("tone", "body")
            if tone not in ("body", "muted", "small"):
                raise EditorialError(f"{bpath}.tone: invalid value {tone!r}")

        elif btype == "callout":
            _check_keys(block, ("type", "body"), ("tone", "title"), bpath)
            tone = block.get("tone", "muted")
            if tone not in _CALLOUT_TONES:
                raise EditorialError(f"{bpath}.tone: invalid value {tone!r}")
            if "title" in block:
                validate_bi_text(block["title"], f"{bpath}.title", require_bilingual=True)
            validate_bi_text(block["body"], f"{bpath}.body", require_bilingual=True)

        elif btype == "courtside_card":
            _check_keys(block, ("type", "items"), ("tag",), bpath)
            if "tag" in block:
                validate_bi_text(block["tag"], f"{bpath}.tag", require_bilingual=True)
            items = block["items"]
            if not isinstance(items, list) or not items:
                raise EditorialError(f"{bpath}.items: must be a non-empty list")
            for j, item in enumerate(items):
                validate_bi_text(item, f"{bpath}.items[{j}]", require_bilingual=True)

        elif btype == "priority_list":
            _check_keys(block, ("type", "items"), ("title", "ordered"), bpath)
            if "title" in block:
                validate_bi_text(block["title"], f"{bpath}.title", require_bilingual=True)
            if "ordered" in block and type(block["ordered"]) is not bool:
                raise EditorialError(f"{bpath}.ordered: must be boolean")
            items = block["items"]
            if not isinstance(items, list) or not items:
                raise EditorialError(f"{bpath}.items: must be a non-empty list")
            for j, item in enumerate(items):
                validate_bi_text(item, f"{bpath}.items[{j}]", require_bilingual=True)

        elif btype == "card_grid":
            _check_keys(block, ("type", "cards"), ("columns",), bpath)
            cols = block.get("columns", 2)
            if cols not in (1, 2):
                raise EditorialError(f"{bpath}.columns: must be 1 or 2")
            cards = block["cards"]
            if not isinstance(cards, list) or not cards:
                raise EditorialError(f"{bpath}.cards: must be a non-empty list")
            for j, card in enumerate(cards):
                cpath = f"{bpath}.cards[{j}]"
                _check_keys(card, ("title", "body"), ("tag", "bullets", "pill", "accent", "link", "links"), cpath)
                if "tag" in card:
                    validate_bi_text(card["tag"], f"{cpath}.tag", require_bilingual=False)
                validate_bi_text(card["title"], f"{cpath}.title", require_bilingual=False)
                validate_bi_text(card["body"], f"{cpath}.body", require_bilingual=True)
                accent = card.get("accent", "none")
                if accent not in _CARD_ACCENTS:
                    raise EditorialError(f"{cpath}.accent: invalid value {accent!r}")
                if "pill" in card:
                    ppath = f"{cpath}.pill"
                    _check_keys(card["pill"], ("text",), ("tone",), ppath)
                    validate_bi_text(card["pill"]["text"], f"{ppath}.text", require_bilingual=True)
                    ptone = card["pill"].get("tone", "neutral")
                    if ptone not in _PILL_TONES:
                        raise EditorialError(f"{ppath}.tone: invalid value {ptone!r}")
                if "bullets" in card:
                    bullets = card["bullets"]
                    if not isinstance(bullets, list) or not bullets:
                        raise EditorialError(f"{cpath}.bullets: must be a non-empty list")
                    for k, item in enumerate(bullets):
                        validate_bi_text(item, f"{cpath}.bullets[{k}]", require_bilingual=True)
                if "link" in card:
                    _validate_link(card["link"], f"{cpath}.link")
                if "links" in card:
                    links = card["links"]
                    if not isinstance(links, list) or not links:
                        raise EditorialError(f"{cpath}.links: must be a non-empty list")
                    for k, lnk in enumerate(links):
                        _validate_link(lnk, f"{cpath}.links[{k}]")

        elif btype == "table":
            _check_keys(block, ("type", "columns", "rows"), ("title", "caption", "fit"), bpath)
            if "title" in block:
                validate_bi_text(block["title"], f"{bpath}.title", require_bilingual=True)
            if "caption" in block:
                validate_bi_text(block["caption"], f"{bpath}.caption", require_bilingual=True)
            if "fit" in block and type(block["fit"]) is not bool:
                raise EditorialError(f"{bpath}.fit: must be boolean")
            cols = block["columns"]
            if not isinstance(cols, list) or len(cols) < 2:
                raise EditorialError(f"{bpath}.columns: need at least 2 columns")
            for j, col in enumerate(cols):
                validate_bi_text(col, f"{bpath}.columns[{j}]", require_bilingual=False)
            rows = block["rows"]
            if not isinstance(rows, list):
                raise EditorialError(f"{bpath}.rows: expected list")
            for j, row in enumerate(rows):
                rpath = f"{bpath}.rows[{j}]"
                if isinstance(row, dict):
                    _check_keys(row, ("cells",), ("row_class",), rpath)
                    if "row_class" in row and row["row_class"] not in _ROW_CLASSES:
                        raise EditorialError(f"{rpath}.row_class: invalid value {row['row_class']!r}")
                    cells = row["cells"]
                elif isinstance(row, list):
                    cells = row
                else:
                    raise EditorialError(f"{rpath}: expected list or {{cells, row_class?}}")
                if not isinstance(cells, list) or len(cells) != len(cols):
                    raise EditorialError(f"{rpath}: row cell count {len(cells) if isinstance(cells, list) else '?'} != {len(cols)}")
                for k, cell in enumerate(cells):
                    validate_bi_text(cell, f"{rpath}[{k}]", require_bilingual=False)

        elif btype == "bar_chart":
            _check_keys(block, ("type", "rows"), ("title", "subtitle", "max"), bpath)
            if "title" in block:
                validate_bi_text(block["title"], f"{bpath}.title", require_bilingual=True)
            if "subtitle" in block:
                validate_bi_text(block["subtitle"], f"{bpath}.subtitle", require_bilingual=True)
            if "max" in block and (isinstance(block["max"], bool) or not isinstance(block["max"], (int, float)) or block["max"] <= 0):
                raise EditorialError(f"{bpath}.max: must be positive number")
            rows = block["rows"]
            if not isinstance(rows, list) or not rows:
                raise EditorialError(f"{bpath}.rows: must be a non-empty list")
            for j, row in enumerate(rows):
                rpath = f"{bpath}.rows[{j}]"
                _check_keys(row, ("label", "value", "display"), ("ref", "tone"), rpath)
                validate_bi_text(row["label"], f"{rpath}.label", require_bilingual=False)
                validate_bi_text(row["display"], f"{rpath}.display", require_bilingual=False)
                if isinstance(row["value"], bool) or not isinstance(row["value"], (int, float)) or row["value"] < 0:
                    raise EditorialError(f"{rpath}.value: must be non-negative number")
                if "ref" in row and (isinstance(row["ref"], bool) or not isinstance(row["ref"], (int, float)) or row["ref"] < 0):
                    raise EditorialError(f"{rpath}.ref: must be non-negative number")
                if "tone" in row and row["tone"] not in _BAR_TONES:
                    raise EditorialError(f"{rpath}.tone: invalid value {row['tone']!r}")

        elif btype == "phase_stack":
            _check_keys(block, ("type", "rows"), ("title",), bpath)
            if "title" in block:
                validate_bi_text(block["title"], f"{bpath}.title", require_bilingual=True)
            rows = block["rows"]
            if not isinstance(rows, list) or not rows:
                raise EditorialError(f"{bpath}.rows: must be a non-empty list")
            for j, row in enumerate(rows):
                rpath = f"{bpath}.rows[{j}]"
                _check_keys(row, ("label", "segments"), ("note",), rpath)
                validate_bi_text(row["label"], f"{rpath}.label", require_bilingual=False)
                if "note" in row:
                    validate_bi_text(row["note"], f"{rpath}.note", require_bilingual=True)
                segs = row["segments"]
                if not isinstance(segs, list) or not segs:
                    raise EditorialError(f"{rpath}.segments: must be a non-empty list")
                for k, seg in enumerate(segs):
                    spath = f"{rpath}.segments[{k}]"
                    _check_keys(seg, ("kind", "count"), ("label",), spath)
                    if seg["kind"] not in _PHASE_KINDS:
                        raise EditorialError(f"{spath}.kind: invalid value {seg['kind']!r}")
                    if type(seg["count"]) is not int or seg["count"] < 1:
                        raise EditorialError(f"{spath}.count: must be positive integer")
                    if "label" in seg:
                        validate_bi_text(seg["label"], f"{spath}.label", require_bilingual=False)

        elif btype == "drawer":
            _check_keys(block, ("type", "summary", "blocks"), ("id", "meta", "open"), bpath)
            if "id" in block:
                if not isinstance(block["id"], str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", block["id"]):
                    raise EditorialError(f"{bpath}.id: invalid HTML id {block['id']!r}")
            validate_bi_text(block["summary"], f"{bpath}.summary", require_bilingual=True)
            if "meta" in block:
                validate_bi_text(block["meta"], f"{bpath}.meta", require_bilingual=True)
            if "open" in block and type(block["open"]) is not bool:
                raise EditorialError(f"{bpath}.open: must be boolean")
            if not block["blocks"]:
                raise EditorialError(f"{bpath}.blocks: drawer cannot be empty")
            validate_blocks(
                block["blocks"],
                allowed_widgets=allowed_widgets,
                path=f"{bpath}.blocks",
                depth=depth + 1,
                allowed_types=allowed_types,
            )

        elif btype == "widget":
            _check_keys(block, ("type", "widget"), ("caption", "params"), bpath)
            if block["widget"] not in allowed_widgets:
                raise EditorialError(f"{bpath}.widget: unsupported widget {block['widget']!r}")
            if "caption" in block:
                validate_bi_text(block["caption"], f"{bpath}.caption", require_bilingual=True)
            if "params" in block and not isinstance(block["params"], dict):
                raise EditorialError(f"{bpath}.params: must be an object")
