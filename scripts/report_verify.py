"""Validation of published reports: archive identity and editorial contracts. Standard library only."""
import datetime as dt
import json
import re

from report_blocks import _WEEKLY_BLOCK_TYPES, EditorialError, validate_bi_text, validate_blocks

TEAM = "Spaarnestad HS 11"
MATCH_KPI_METRICS = frozenset({
    "table_points",
    "rally_balance",
    "coverage",
    "side_out",
    "break_point",
    "immediate_recovery",
    "longest_conceded_run",
})
RATE_GATED_KPIS = frozenset({"side_out", "break_point", "immediate_recovery"})
KPI_TONES = frozenset({"neutral", "primary", "good", "warn", "accent"})
NOTE_TONES = frozenset({"neutral", "up", "down"})
MATCH_WIDGETS = frozenset({
    "score_flow_overview",
    "set_flow_scrubbers",
    "sideout_duel",
    "score_phase_rates",
    "opponent_serve_turns",
    "rotation_analysis",
    "player_skills_audit",
    "chronology_summary",
})
RATE_GATED_WIDGETS = frozenset({"sideout_duel", "score_phase_rates", "opponent_serve_turns"})
FILTER_ROLES = frozenset({"serve", "receive", "set"})
KPI_METRICS = frozenset({"position", "points", "rally_margin", "ppm", "next_match"})
# The short plan for players: one action and one reason, readable at a glance.
PLAN_ITEMS = 3
PLAN_LENGTH = {"action": 90, "why": 140}
WEEKLY_WIDGETS = frozenset({
    "set_win_curve",
    "team_comparison",
    "set_conversion_table",
    "point_scenarios",
    "rally_diff_chart",
    "pooled_score_phases",
    "scorecard_fallback",
    "opponent_challenge_table",
})


def _iter_widget_blocks(blocks):
    for b in blocks:
        if b.get("type") == "widget":
            yield b
        elif b.get("type") == "drawer":
            yield from _iter_widget_blocks(b.get("blocks") or [])


def _iter_widgets(blocks):
    for b in _iter_widget_blocks(blocks):
        yield b["widget"]


def validate_match_editorial(editorial, metrics=None):
    """Validate match editorial.json payload and enforce eligibility gating."""
    if not isinstance(editorial, dict):
        raise EditorialError("editorial.json must contain a JSON object")
    allowed_top = {"schema_version", "kind", "hero", "overview_blocks", "coaching", "players", "analysis", "edition_notes"}
    required_top = {"schema_version", "kind", "hero", "overview_blocks", "coaching", "analysis"}
    missing = [k for k in sorted(required_top) if k not in editorial]
    if missing:
        raise EditorialError(f"editorial.json missing required field(s): {', '.join(missing)}")
    unknown = set(editorial.keys()) - allowed_top
    if unknown:
        raise EditorialError(f"editorial.json has unsupported field(s): {', '.join(sorted(unknown))}")
    if editorial["schema_version"] != 1:
        raise EditorialError(f"Unsupported schema_version: {editorial['schema_version']!r}")
    if editorial["kind"] != "match":
        raise EditorialError(f"Expected kind='match', got {editorial['kind']!r}")

    hero = editorial["hero"]
    if not isinstance(hero, dict) or set(hero.keys()) - {"headline", "lede", "kpis"} or "lede" not in hero or "kpis" not in hero:
        raise EditorialError("hero must contain 'lede' and 'kpis' (and optional 'headline')")
    if "headline" in hero:
        validate_bi_text(hero["headline"], "hero.headline", require_bilingual=True)
    validate_bi_text(hero["lede"], "hero.lede", require_bilingual=True)
    kpis = hero["kpis"]
    if not isinstance(kpis, list) or not (2 <= len(kpis) <= 4):
        raise EditorialError("hero.kpis must contain 2 to 4 items")
    used_kpi_metrics = []
    for idx, item in enumerate(kpis):
        kpath = f"hero.kpis[{idx}]"
        if not isinstance(item, dict):
            raise EditorialError(f"{kpath}: expected object")
        if "metric" in item:
            if set(item.keys()) - {"metric", "tone"}:
                raise EditorialError(f"{kpath}: metric KPI allows only 'metric' and 'tone'")
            if item["metric"] not in MATCH_KPI_METRICS:
                raise EditorialError(f"{kpath}.metric: unknown metric {item['metric']!r}")
            if item.get("tone", "neutral") not in KPI_TONES:
                raise EditorialError(f"{kpath}.tone: invalid value {item['tone']!r}")
            used_kpi_metrics.append(item["metric"])
        else:
            if "label" not in item or "value" not in item:
                raise EditorialError(f"{kpath}: custom KPI requires 'label' and 'value'")
            if set(item.keys()) - {"label", "value", "note", "tone", "note_tone"}:
                raise EditorialError(f"{kpath}: unsupported KPI fields")
            validate_bi_text(item["label"], f"{kpath}.label", require_bilingual=True)
            validate_bi_text(item["value"], f"{kpath}.value", require_bilingual=False)
            if "note" in item:
                validate_bi_text(item["note"], f"{kpath}.note", require_bilingual=False)
            if item.get("tone", "neutral") not in KPI_TONES:
                raise EditorialError(f"{kpath}.tone: invalid value {item['tone']!r}")
            if item.get("note_tone", "neutral") not in NOTE_TONES:
                raise EditorialError(f"{kpath}.note_tone: invalid value {item['note_tone']!r}")

    validate_blocks(editorial["overview_blocks"], allowed_widgets=MATCH_WIDGETS, path="overview_blocks")

    coaching = editorial["coaching"]
    if not isinstance(coaching, dict) or set(coaching.keys()) - {"subtitle", "blocks"} or "blocks" not in coaching:
        raise EditorialError("coaching must contain 'blocks' (and optional 'subtitle')")
    if "subtitle" in coaching:
        validate_bi_text(coaching["subtitle"], "coaching.subtitle", require_bilingual=True)
    validate_blocks(coaching["blocks"], allowed_widgets=MATCH_WIDGETS, path="coaching.blocks")

    if "players" in editorial:
        pl = editorial["players"]
        if not isinstance(pl, dict) or set(pl.keys()) - {"subtitle", "caveat", "notes", "extra_blocks"} or "notes" not in pl:
            raise EditorialError("players must contain 'notes' (and optional 'subtitle', 'caveat', 'extra_blocks')")
        if "subtitle" in pl:
            validate_bi_text(pl["subtitle"], "players.subtitle", require_bilingual=True)
        if "caveat" in pl:
            validate_bi_text(pl["caveat"], "players.caveat", require_bilingual=True)
        notes = pl["notes"]
        if not isinstance(notes, dict):
            raise EditorialError("players.notes must be an object keyed by shirt number")
        for num_key, nobj in notes.items():
            npath = f"players.notes[{num_key!r}]"
            if not re.fullmatch(r"\d+", str(num_key)):
                raise EditorialError(f"{npath}: key must be a numeric shirt number")
            if not isinstance(nobj, dict) or set(nobj.keys()) - {"focus", "takeaway", "detail", "filter_roles"}:
                raise EditorialError(f"{npath}: unsupported fields")
            for req in ("focus", "takeaway", "detail"):
                if req not in nobj:
                    raise EditorialError(f"{npath}: missing {req!r}")
                validate_bi_text(nobj[req], f"{npath}.{req}", require_bilingual=True)
            if "filter_roles" in nobj:
                fr = nobj["filter_roles"]
                if not isinstance(fr, list) or any(r not in FILTER_ROLES for r in fr):
                    raise EditorialError(f"{npath}.filter_roles: invalid role filter")
        if "extra_blocks" in pl:
            validate_blocks(pl["extra_blocks"], allowed_widgets=MATCH_WIDGETS, path="players.extra_blocks")

    an = editorial["analysis"]
    if not isinstance(an, dict) or set(an.keys()) - {"subtitle", "blocks"} or "blocks" not in an:
        raise EditorialError("analysis must contain 'blocks' (and optional 'subtitle')")
    if "subtitle" in an:
        validate_bi_text(an["subtitle"], "analysis.subtitle", require_bilingual=True)
    validate_blocks(an["blocks"], allowed_widgets=MATCH_WIDGETS, path="analysis.blocks")

    if "edition_notes" in editorial:
        enotes = editorial["edition_notes"]
        if not isinstance(enotes, list):
            raise EditorialError("edition_notes must be a list")
        for i, note in enumerate(enotes):
            validate_bi_text(note, f"edition_notes[{i}]", require_bilingual=True)

    all_widget_blocks = (
        list(_iter_widget_blocks(editorial["overview_blocks"]))
        + list(_iter_widget_blocks(coaching["blocks"]))
        + (list(_iter_widget_blocks(editorial["players"]["extra_blocks"])) if "players" in editorial and "extra_blocks" in editorial["players"] else [])
        + list(_iter_widget_blocks(an["blocks"]))
    )
    for wb in all_widget_blocks:
        if wb["widget"] == "set_flow_scrubbers":
            snotes = (wb.get("params") or {}).get("set_notes")
            if snotes is not None:
                if not isinstance(snotes, dict):
                    raise EditorialError("set_flow_scrubbers.params.set_notes must be an object keyed by set number")
                for skey, sval in snotes.items():
                    if not re.fullmatch(r"\d+", str(skey)):
                        raise EditorialError(f"set_notes key {skey!r} must be a numeric set number")
                    validate_bi_text(sval, f"set_flow_scrubbers.params.set_notes[{skey!r}]", require_bilingual=True)

    # Enforce hard eligibility gating against metrics.json when provided
    if isinstance(metrics, dict):
        elig = metrics.get("analytical_eligibility") or {}
        eligible = bool(elig.get("season_rate_aggregation"))
        all_widgets = [wb["widget"] for wb in all_widget_blocks]

        if not eligible:
            bad_kpis = [k for k in used_kpi_metrics if k in RATE_GATED_KPIS]
            if bad_kpis:
                raise EditorialError(f"Rate-gated KPI(s) {bad_kpis} forbidden for restricted match")
            bad_widgets = [w for w in all_widgets if w in RATE_GATED_WIDGETS]
            if bad_widgets:
                raise EditorialError(f"Rate-gated widget(s) {bad_widgets} forbidden for restricted match")

        if "player_analysis" not in metrics:
            for w in all_widgets:
                if w in ("player_skills_audit", "rotation_analysis"):
                    raise EditorialError(f"Widget {w!r} requires player_analysis in metrics.json")

    return editorial


def validate_plan(plan):
    """One to three items, each a short action and a short reason in both languages."""
    if not isinstance(plan, list) or not 1 <= len(plan) <= PLAN_ITEMS:
        raise EditorialError(f"plan must contain 1 to {PLAN_ITEMS} items")
    for i, item in enumerate(plan):
        if not isinstance(item, dict) or set(item) != set(PLAN_LENGTH):
            raise EditorialError(f"plan[{i}] needs exactly the fields 'action' and 'why'")
        for name, limit in PLAN_LENGTH.items():
            text = validate_bi_text(item[name], f"plan[{i}].{name}", require_bilingual=True)
            for lang in ("en", "ru"):
                if len(text[lang]) > limit:
                    raise EditorialError(f"plan[{i}].{name}.{lang}: {len(text[lang])} characters, at most {limit}")


def validate_weekly_editorial(editorial, metrics=None):
    """Validate weekly editorial.json payload strictly against block contract."""
    if not isinstance(editorial, dict):
        raise EditorialError("editorial.json must contain a JSON object")
    allowed_top = {
        "schema_version", "kind", "hero", "overview_blocks", "league",
        "next_match", "team_performance_blocks", "opponents_blocks", "edition_notes", "plan",
    }
    required_top = {
        "schema_version", "kind", "hero", "overview_blocks", "league",
        "next_match", "team_performance_blocks", "opponents_blocks",
    }
    missing = [k for k in sorted(required_top) if k not in editorial]
    if missing:
        raise EditorialError(f"editorial.json missing required field(s): {', '.join(missing)}")
    unknown = set(editorial.keys()) - allowed_top
    if unknown:
        raise EditorialError(f"editorial.json has unsupported field(s): {', '.join(sorted(unknown))}")
    if editorial["schema_version"] != 1:
        raise EditorialError(f"Unsupported schema_version: {editorial['schema_version']!r}")
    if editorial["kind"] != "weekly":
        raise EditorialError(f"Expected kind='weekly', got {editorial['kind']!r}")

    hero = editorial["hero"]
    if not isinstance(hero, dict):
        raise EditorialError("hero must be an object")
    unknown_hero = set(hero.keys()) - {"title", "lede", "kpis"}
    if unknown_hero:
        raise EditorialError(f"hero has unsupported field(s): {', '.join(sorted(unknown_hero))}")
    for req in ("title", "lede", "kpis"):
        if req not in hero:
            raise EditorialError(f"hero missing required field {req!r}")
    validate_bi_text(hero["title"], "hero.title", require_bilingual=True)
    validate_bi_text(hero["lede"], "hero.lede", require_bilingual=True)
    kpis = hero["kpis"]
    if not isinstance(kpis, list) or not (2 <= len(kpis) <= 4):
        raise EditorialError("hero.kpis must contain 2 to 4 items")
    for idx, item in enumerate(kpis):
        kpath = f"hero.kpis[{idx}]"
        if not isinstance(item, dict):
            raise EditorialError(f"{kpath}: expected object")
        if "metric" in item:
            if set(item.keys()) - {"metric", "tone"}:
                raise EditorialError(f"{kpath}: metric KPI allows only 'metric' and 'tone'")
            if item["metric"] not in KPI_METRICS:
                raise EditorialError(f"{kpath}.metric: unknown metric {item['metric']!r}")
            if item.get("tone", "neutral") not in KPI_TONES:
                raise EditorialError(f"{kpath}.tone: invalid value {item['tone']!r}")
        else:
            if "label" not in item or "value" not in item:
                raise EditorialError(f"{kpath}: custom KPI requires 'label' and 'value'")
            if set(item.keys()) - {"label", "value", "note", "tone", "note_tone"}:
                raise EditorialError(f"{kpath}: unsupported KPI fields")
            validate_bi_text(item["label"], f"{kpath}.label", require_bilingual=True)
            validate_bi_text(item["value"], f"{kpath}.value", require_bilingual=False)
            if "note" in item:
                validate_bi_text(item["note"], f"{kpath}.note", require_bilingual=False)
            if item.get("tone", "neutral") not in KPI_TONES:
                raise EditorialError(f"{kpath}.tone: invalid value {item['tone']!r}")
            if item.get("note_tone", "neutral") not in NOTE_TONES:
                raise EditorialError(f"{kpath}.note_tone: invalid value {item['note_tone']!r}")

    validate_blocks(editorial["overview_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="overview_blocks")

    league = editorial["league"]
    if not isinstance(league, dict):
        raise EditorialError("league must be an object")
    if "commentary" not in league:
        raise EditorialError("league missing required field 'commentary'")
    if set(league.keys()) - {"commentary", "fixture_notes", "schedule_note", "extra_blocks"}:
        raise EditorialError("league has unsupported field(s)")
    validate_bi_text(league["commentary"], "league.commentary", require_bilingual=True)
    if "fixture_notes" in league:
        notes = league["fixture_notes"]
        if not isinstance(notes, dict):
            raise EditorialError("league.fixture_notes must be an object")
        for key, val in notes.items():
            validate_bi_text(val, f"league.fixture_notes[{key!r}]", require_bilingual=True)
    if "schedule_note" in league:
        validate_bi_text(league["schedule_note"], "league.schedule_note", require_bilingual=True)
    if "extra_blocks" in league:
        validate_blocks(league["extra_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="league.extra_blocks")

    nm = editorial["next_match"]
    if not isinstance(nm, dict):
        raise EditorialError("next_match must be an object")
    if "blocks" not in nm:
        raise EditorialError("next_match missing required field 'blocks'")
    if set(nm.keys()) - {"title", "subtitle", "blocks"}:
        raise EditorialError("next_match has unsupported field(s)")
    if "title" in nm:
        validate_bi_text(nm["title"], "next_match.title", require_bilingual=True)
    if "subtitle" in nm:
        validate_bi_text(nm["subtitle"], "next_match.subtitle", require_bilingual=True)
    validate_blocks(nm["blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="next_match.blocks")

    validate_blocks(editorial["team_performance_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="team_performance_blocks")
    validate_blocks(editorial["opponents_blocks"], allowed_widgets=WEEKLY_WIDGETS, allowed_types=_WEEKLY_BLOCK_TYPES, path="opponents_blocks")
    if "plan" in editorial:
        validate_plan(editorial["plan"])

    if "edition_notes" in editorial:
        notes = editorial["edition_notes"]
        if not isinstance(notes, list):
            raise EditorialError("edition_notes must be a list")
        for i, note in enumerate(notes):
            validate_bi_text(note, f"edition_notes[{i}]", require_bilingual=True)

    return editorial


def verify_files(folder, label="", allow_editorial=False):
    m = folder / "metrics.json"
    if m.is_symlink() or not m.is_file():
        raise ValueError(f"Missing archived {label}source: {m}")
    html_p = folder / "report.html"
    ed_p = folder / "editorial.json"
    if allow_editorial:
        has_html = html_p.is_file() and not html_p.is_symlink()
        has_ed = ed_p.is_file() and not ed_p.is_symlink()
        if html_p.is_symlink():
            raise ValueError(f"Missing archived {label}source: {html_p}")
        if ed_p.is_symlink():
            raise ValueError(f"Missing archived {label}source: {ed_p}")
        if not has_html and not has_ed:
            raise ValueError(f"Missing archived {label}source: {html_p}")
    else:
        if html_p.is_symlink() or not html_p.is_file():
            raise ValueError(f"Missing archived {label}source: {html_p}")


def verify_week(folder, meta):
    """Enforce the weekly archive invariants; return the parsed metrics.json."""
    if meta["week"] != folder.name:
        raise ValueError(f"Week mismatch: {folder}")
    verify_files(folder, allow_editorial=True)
    metrics = json.loads((folder / "metrics.json").read_text())
    if metrics["source_revision"] != meta["source_revision"]:
        raise ValueError(f"Source mismatch: {folder}")
    y, w = map(int, folder.name.split("-W"))
    if metrics["cutoff_exclusive"] != dt.date.fromisocalendar(y, w, 1).isoformat():
        raise ValueError(f"Cutoff mismatch: {folder}")
    ed_path = folder / "editorial.json"
    if ed_path.is_file():
        editorial = json.loads(ed_path.read_text(encoding="utf-8"))
        validate_weekly_editorial(editorial, metrics)
    return metrics


def verify_match(folder, meta):
    """Enforce the match-review archive invariants; return the parsed metrics.json."""
    metrics = json.loads((folder / "metrics.json").read_text())
    if meta["match_id"] != folder.name or metrics["match_id"] != folder.name or metrics["season"] != folder.parent.name:
        raise ValueError(f"Match identity mismatch: {folder}")
    if metrics["source_revision"] != meta["source_revision"] or metrics["recording_sha256"] != meta["recording_sha256"]:
        raise ValueError(f"Match source mismatch: {folder}")
    scope = "team_only"
    if "player_analysis" in metrics:
        scope = "team_and_hs11_players"
        analysis = metrics["player_analysis"]
        players, rotations = analysis["players"], analysis["rotations"]
        flags = metrics["analytical_eligibility"]
        if (set(analysis) != {"players", "rotations", "calculator_sha256", "evidence_directory", "evidence_revision"}
                or players["match_id"] != folder.name or rotations["match_id"] != folder.name
                or players["season"] != folder.parent.name or players["team"] != TEAM
                or players.get("scope") != "private_scored_rally_observed_sample"
                or flags.get("score_flow") is not True
                or any(type(flags.get(k)) is not bool for k in ("technical_observations", "season_rate_aggregation"))
                or type(players["performance_allowed"]) is not bool
                or (players["performance_allowed"] and not flags["technical_observations"])
                or rotations["eligibility"]["rates_allowed"] is not flags["season_rate_aggregation"]
                or any(metrics["recording_sha256"].get(k) != players["source_sha256"][k]
                       for k in ("manifest.json", "rallies.csv"))
                or rotations["inputs"]["rallies_sha256"] != players["source_sha256"]["rallies.csv"]
                or rotations["inputs"]["match_json_sha256"] != players["source_sha256"]["match.json"]):
            raise ValueError(f"Mismatch in player evidence identity or eligibility: {folder}")
    if meta.get("publication_scope") != scope:
        raise ValueError(f"Unsupported publication scope: {folder}")
    verify_files(folder, "match ", allow_editorial=True)
    dt.date.fromisoformat(metrics["match_date"])
    score = metrics["official_result"]
    if not isinstance(score, list) or len(score) != 2 or any(type(x) is not int or x < 0 for x in score):
        raise ValueError(f"Invalid match score: {folder}")
    ed_path = folder / "editorial.json"
    if ed_path.is_file():
        editorial = json.loads(ed_path.read_text(encoding="utf-8"))
        validate_match_editorial(editorial, metrics)
    return metrics
