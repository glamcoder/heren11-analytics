# Report kit

`scripts/report_kit/` holds the tracked, generic rendering components for reports. It is a set of composable building blocks, not a template: a report script decides the structure, the analysis and the wording, and uses only the pieces it needs. Decision 3 of [ADR 0001](decisions/0001-analytical-harness.md) applies: reusable primitives, no rigid report templates.

## Primitives

| Group | Names | Notes |
|---|---|---|
| Escaping and text | `esc`, `md_inline`, `md_from_html` | `esc` escapes any value for HTML; `md_inline` converts the small inline subset (`a`, `b`, `i`, `br`) to Markdown. |
| Formatting | `pct`, `frac`, `ratio_txt`, `rate` | Zero attempts give an em dash (`pct`), no percentage (`frac`) or `None` (`rate`). |
| Charts | `flow_chart` | Score-flow SVG with scrubber. Gaps are drawn as hatched bands, never bridged. Team labels are arguments (`home_label`, `away_label`). |
| Rows | `bar_rows`, `stack_row`, `phase_legend` | HTML bars, stacked phase rows and legend. |
| Document | `Doc`, `CSS`, `JS` | `Doc` collects blocks (`hero`, `section`, `p`, `kpis`, `cards`, `callout`, `table`, `figure`, `ol`, `ul`, `details`) and renders both a self-contained HTML page and the equivalent Markdown. |

Output is a single self-contained page: inline CSS, JS and SVG, no external fetches, and the `hs11-layout` responsive marker required by [the style guide](report-style-guide.md). Methods that take HTML strings trust their input; pass untrusted text through `esc()` first.

## Use

```python
import sys
sys.path.insert(0, "scripts")
from report_kit import Doc, flow_chart, bar_rows

doc = Doc("Report title")
doc.hero("Eyebrow", "Heading", "Lede")
doc.section("flow", "1 · Flow", "Score flow")
doc.add(flow_chart("set1", set_obj, "Away", home_label="Home", title="Set 1"))
doc.add(bar_rows([("Home", 0.6, "60%", "")]))
html, md = doc.render(), doc.markdown()
```

## Boundaries

- The kit renders only. It reads no data files and holds no team, opponent, player or match content; all of that is passed in by the calling report script. Keep private material out of anything you commit ([public data policy](public-data-policy.md)).
- It does not write archives, `metadata.json` or hashes. Report archives are finalized by the finalizer from issue #15, which owns hashing and metadata.
- Tests: `python3 -m unittest discover -s scripts -p 'test_report_kit.py'`.
