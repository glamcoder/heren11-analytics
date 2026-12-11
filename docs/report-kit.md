# Report kit

`scripts/report_kit/` holds the tracked, generic rendering components for reports. It is a set of composable building blocks, not a template: a report script decides the structure, the analysis and the wording, and uses only the pieces it needs. Decision 3 of [ADR 0001](decisions/0001-analytical-harness.md) applies: reusable primitives, no rigid report templates.

## Primitives

| Group | Names | Notes |
|---|---|---|
| Escaping and text | `esc`, `md_inline`, `md_from_html` | `esc` escapes any value for HTML; `md_inline` converts the small inline subset (`a`, `b`, `i`, `br`) to Markdown. |
| Formatting | `pct`, `frac`, `ratio_txt`, `rate` | Zero attempts give an em dash (`pct`), no percentage (`frac`) or `None` (`rate`). |
| Charts | `flow_chart`, `flow_chart_md`, `add_flow_chart`, `phase_tag` | Score-flow SVG with scrubber. Lines are drawn only inside contiguous observed segments; leading, middle and trailing gaps (declared or derived from missing rallies) are hatched and never bridged. Axes cover every plotted point (rallies, highlights, checkpoints, official end). Reviewed rallies show phase confidence ("low confidence"), and unknown phases stay unknown. All text (title, sub, caption, labels) is escaped inside the chart. Text is at least 12 px and the SVG keeps a 680 px minimum width so it scrolls instead of shrinking. The set's own `official_score` is used as the hollow official end marker unless `official_end` is passed. Iterable inputs (rows, items, highlights, checkpoints) are materialized once, so generators are safe. `flow_chart_md` gives the Markdown equivalent (rally table with the server and its observed/inferred source, gaps, checkpoints, official end). |
| Rows | `bar_rows`, `stack_row`, `phase_legend`, `bar_rows_md`, `stack_row_md` | HTML bars, stacked phase rows and legend, with Markdown equivalents. |
| Document | `Doc`, `CSS`, `JS` | `Doc` collects blocks (`hero`, `section`, `p`, `kpis`, `cards`, `callout`, `table`, `figure`, `bars`, `stack`, `ol`, `ul`, `details`) and renders both a self-contained HTML page and the equivalent Markdown. |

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

## Boundaries

- The kit renders only. It reads no data files and holds no team, opponent, player or match content; all of that is passed in by the calling report script. Keep private material out of anything you commit ([public data policy](public-data-policy.md)).
- It does not write archives, `metadata.json` or hashes. Report archives are finalized by the finalizer from issue #15, which owns hashing and metadata.
- Tests: `python3 -m unittest discover -s scripts -p 'test_report_kit.py'`.
