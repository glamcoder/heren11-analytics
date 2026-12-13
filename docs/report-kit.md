# Report kit

`scripts/report_kit/` holds the tracked, generic rendering components for reports. It is a set of composable building blocks, not a template: a report script decides the structure, the analysis and the wording, and uses only the pieces it needs. Decision 3 of [ADR 0001](decisions/0001-analytical-harness.md) applies: reusable primitives, no rigid report templates.

## Primitives

| Group | Names | Notes |
|---|---|---|
| Escaping and text | `esc`, `md_inline`, `md_from_html` | `esc` escapes any value for HTML; `md_inline` converts the small inline subset (`a`, `b`, `i`, `br`) to Markdown. |
| Formatting | `pct`, `frac`, `ratio_txt`, `rate` | Zero attempts give an em dash (`pct`), no percentage (`frac`) or `None` (`rate`). |
| Charts | `add_flow_overview`, `flow_chart`, `flow_chart_md`, `add_flow_chart`, `phase_tag` | The all-set overview fits phones and links to detailed set SVGs with scrubbers and static rally tables. Lines are drawn only inside contiguous observed segments; leading, middle and trailing gaps (declared or derived from missing rallies) are hatched and never bridged. Axes cover every plotted point (rallies, highlights, checkpoints, official end). Reviewed rallies show phase confidence ("low confidence"), and unknown phases stay unknown. All text (title, sub, caption, labels) is escaped inside the chart. Text is at least 12 px and the SVG keeps a 680 px minimum width so it scrolls instead of shrinking. The renderer uses `observed_score` for reviewed chronology when present, then falls back to `official_score`. Keep the official result strip separate when chronology differs. Iterable inputs (rows, items, highlights, checkpoints) are materialized once, so generators are safe. `flow_chart_md` gives the Markdown equivalent (rally table with the server and its observed/inferred source, gaps, checkpoints, official end). |
| Rows | `bar_rows`, `stack_row`, `phase_legend`, `bar_rows_md`, `stack_row_md` | HTML bars, stacked phase rows and legend, with Markdown equivalents. |
| Document | `Doc`, `CSS`, `JS` | `Doc` collects blocks (`hero`, `section`, `p`, `kpis`, `cards`, `callout`, `table`, `figure`, `bars`, `stack`, `ol`, `ul`, `details`, `players`, `signed_bars`) and renders both a self-contained HTML page and the equivalent Markdown. |

Output is a single self-contained page: inline CSS, JS and SVG, no external fetches, and the `hs11-layout` responsive marker required by [the style guide](report-style-guide.md). `Doc` methods that take HTML strings trust their input; pass untrusted text through `esc()` first. `flow_chart` takes plain text and escapes it itself, so do not pre-escape. `Doc.add(html, md)` requires a Markdown part (`""` only for decorative markup), so HTML and Markdown keep analytical parity. Section ids must be HTML-id-safe and unique, and generated heading ids (`<sid>-h`) are allocated so they never collide with them; the nav is placed before the first `Doc.section`, regardless of any custom markup.

## Use

```python
import sys
sys.path.insert(0, "scripts")
from report_kit import Doc, add_flow_chart

doc = Doc("Report title")
doc.hero("Eyebrow", "Heading", "Lede")
doc.section("flow", "1 · Flow", "Score flow")
add_flow_chart(doc, "set1", set_obj, "Away", home_label="Home", title="Set 1")  # HTML and Markdown together
doc.bars([("Home", 0.6, "60%", "")])
html, md = doc.render(), doc.markdown()
```

`add_flow_overview(doc, "score-overview", sets, ["set1", "set2", ...], home_label="HS11")` plots the validated timeline in chronological order with shared scales. Add one matching detailed chart via `add_flow_chart` for each ID. Pass the original set objects to both functions. Detailed chart scroll containers and scrubber controls support keyboard access. The static rally table remains usable without scripts.

Use `doc.table(..., compact=True, row_header=True)` for short primary columns and `compact=False` for full-width data that can scroll. The first header cell of each body row stays visible in wide tables when `row_header=True`. The table name and visible caption remain available while scrolling. Put secondary tables under a labelled details block where appropriate.

Use `doc.players([(number, heading, body_html), ...])` with verified participants in shirt-number order. Provide paired `bi(...)` text in headings and body HTML, keeping evidence and feedback specific to the player. The native number links target `#player-<number>` and work with scripts disabled. Keep underlying comparison tables separately available. Use `doc.signed_bars([(label, difference), ...])` for signed integers on a common zero-centred scale with visible values.

## Bilingual (EN/RU) pages

`Doc("Title", bilingual=True)` renders the single-page EN/RU toggle required by the [report language policy](report-language-policy.md). Without `bilingual` nothing changes. Helpers live in `scripts/report_kit/i18n.py` and are exported from `report_kit`.

| API | Use |
|---|---|
| `Doc.add_bilingual(en_html, ru_html, en_md, ru_md)` | Paired block-level content; each language has `lang` and `data-lang`. Markdown goes to its own language version. |
| `Doc.bi_section(sid, (en, ru) eyebrow, (en, ru) title, (en, ru) kicker)` | Section with paired heading and paired navigation label. Section ids are shared by both languages, so reading position is kept. |
| `bi(en, ru)` | Inline `<span lang data-lang>` pair for trusted HTML (table cells, captions, headings). |
| `i18n_text(en, ru, tag="span")` | Shared element with `data-i18n-en`/`data-i18n-ru`; the script swaps its text (also works for SVG `<text>`). Escapes its input. |
| `i18n_attrs(en, ru)` | Attributes giving a shared element a translated `aria-label` (`data-i18n-label-en`/`-ru`). |

Behaviour:

- Page `lang` is `ru` by default and the page carries `<meta name="hs11-i18n" content="en ru">`, which `build_site.py` reads to localize the injected navigation.
- Order of precedence: `?lang=en|ru` in the URL (a `#lang=en|ru` hash is the fallback), then the saved preference (`localStorage` key `hs11-lang`, set when a reader clicks EN/RU; storage errors are ignored), then Russian. An invalid value is ignored. Clicking a button also updates the `?lang=` parameter with `history.replaceState`.
- The EN/RU buttons sit at the top of the page (`aria-pressed` shows the selected one), update `document.documentElement.lang` and hide the inactive language (`hidden` and `aria-hidden`).
- Reading position: the sticky header control stays reachable while reading. Before switching below the top, the script records the last visible heading, card, chart or section at/above the reading line (key: `data-pair`, else `id`) and its offset; it never chooses a future off-screen section. It restores that offset immediately, not by smooth scrolling. Headings inside paired blocks need a shared `data-pair` value (ids must differ); `Doc.bi_section` avoids this by using one shared section id.
- No JavaScript: the toggle is hidden, both languages are shown one after the other (block pairs get "English" / "Русский" headings, inline pairs read "EN / RU"). CSS hides the inactive language only under `html.i18n-js`, which the inline script adds.
- Markdown is two complete versions, English then Russian, separated by `---`. Inline `bi` and `i18n_text` are projected into the correct Markdown language for paragraphs, table headers/cells/captions and other inline primitives. For raw Markdown body parts provide explicit language versions via `Doc.add(html, en_md, ru_md)` or `add_bilingual`. Shared values can use one Markdown argument.
- Everything is inline; there are no external fetches. `add_flow_chart` shares one SVG, one numerical series and one scrubber selection. Pass `ru={"title": "...", "sub": "...", "caption": "...", "home_label": "...", "away_label": "...", "highlight_labels": [...]}` when supplying translated text; title/sub/caption and highlight labels are required when corresponding English strings are supplied. Official names may remain unchanged. Built-in labels, accessible control names, phase/confidence and live readout are localized; the selected rally is preserved on switch. Markdown chart data and labels are generated separately from the same values.

Minimal example:

```python
from report_kit import Doc, bi, i18n_text

doc = Doc("HS11", bilingual=True)
doc.hero("HS11", bi("Report", "Отчёт"), bi("Lede", "Введение"))
doc.bi_section("flow", ("1 · Flow", "1 · Ход"), ("Score flow", "Ход счёта"))
doc.add_bilingual("<p>We won 12 of 20.</p>", "<p>Выиграли 12 из 20.</p>", "We won 12 of 20.", "Выиграли 12 из 20.")
doc.table([bi("Rotation", "Расстановка")], [[i18n_text("Won", "Выиграно")]], caption="")
html, md = doc.render(), doc.markdown()
```

Pages navigation (`scripts/build_site.py`, deployed copy only; archived bytes are untouched): pages with the `hs11-i18n` marker get paired `lang`/`data-lang` labels and translated `aria-label`s that follow the page toggle; all other pages, including `<html lang="ru">` pages with a hand-authored toggle, keep the English navigation, always marked `lang="en"` (and so are its accessible names) so it never inherits `ru`. The index page stays English (`<html lang="en">`).

Browser QA (no Playwright dependency is in the repo; run by hand on a generated page and on the Pages-built copy): first visit shows Russian; `?lang=en` and `?lang=ru` override a saved opposite preference; `?lang=xx` falls back to saved or Russian; with storage blocked switching still works; scroll to a middle section, switch, and the same section stays in view; Tab reaches EN/RU and `aria-pressed` follows; `document.documentElement.lang` and the `hidden` content match the selection; the injected navigation follows the language; with JavaScript disabled both languages appear in order with language headings; check the desktop and 360, 390/402 and 430 CSS px matrix in the style guide for clipping with longer Russian text.

## Boundaries

- The kit renders only. It reads no data files and holds no team, opponent, player or match content; all of that is passed in by the calling report script. Keep private material out of anything you commit ([public data policy](public-data-policy.md)).
- It does not write archives, `metadata.json` or hashes. Report archives are finalized by the finalizer from issue #15, which owns hashing and metadata.
- Tests: `python3 -m unittest discover -s scripts -p 'test_report_kit.py'`.

Synthetic fixture: `python3 scripts/fixtures/bilingual/generate.py` writes the QA report and Markdown outside archives; `node scripts/fixtures/bilingual/qa.js scripts/fixtures/bilingual/report.html` exercises the actual embedded scripts with a simulated DOM (not browser layout/accessibility-tree QA).

## Scorecard fallback for incomplete video sets (#78)
Use the existing score_flow_insights output (authoring bundle match_insights.<id>.insights.sets[].scorecard) whenever a set has incomplete verified video score coverage and a full linked, hash-verified scorecard event history. This is a separate observational display timeline, not a reconstruction of actual rallies. Prefer complete verified video; otherwise show the whole scorecard event trace as the primary scoring-movement view, retaining the video chart and its gaps separately. Include scorecard endpoint, accepted chronological reference and official Nevobo result separately; disclose mismatches and corrections in both languages. Never discard a usable board history merely because its endpoint differs from Nevobo. Label event indices as events, not rallies, and scorecard timestamps as board-relative, not clip times. Use displayed leads/deficits and correction-resolved recorded scoring runs only as scorecard observations, not verified rally counts or technical causes; unresolved corrections suppress run claims. Never splice a scorecard trace into the video ledger, infer servers/rotations or individual actions from it, or change team/season-rate eligibility. If unavailable, retain the partial video view and official reference. In the shared report kit attach the exact derived `scorecard` object to a copy of the corresponding set object before calling `add_flow_overview` and `add_flow_chart`: the overview uses the full event trace with a distinct source label and the detailed chart includes the event table and original video gaps. Connector-only authors render equivalent source-labelled charts and bilingual tables from the precomputed bundle, including corrections and exact denominators; do not hand-reconstruct points. Weekly/pre-game analysis must use these observations where relevant, including the won sets, not just incomplete video samples. Raw scorecard input hashes are bound into bundle inputs; verify the bundle at pinned main and respect cutoffs. No historical archive is silently rewritten.
