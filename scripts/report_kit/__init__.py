"""Tracked, generic report rendering components. See docs/report-kit.md."""
from .charts import add_flow_chart, add_flow_overview, flow_chart, flow_chart_md, phase_tag
from .i18n import I18N_CSS, I18N_JS, bi, block, i18n_attrs, i18n_text
from .render import (AWAY_COLOR, CSS, HOME_COLOR, JS, PHASE_COLORS, PHASE_LABEL, Doc, bar_rows, bar_rows_md, esc, frac,
                     md_from_html, md_inline, pct, phase_legend, rate, ratio_txt, stack_row, stack_row_md)

__all__ = ["I18N_CSS", "I18N_JS", "bi", "block", "i18n_attrs", "i18n_text", "AWAY_COLOR", "CSS", "HOME_COLOR", "JS", "PHASE_COLORS", "PHASE_LABEL", "Doc", "bar_rows", "esc",
           "flow_chart", "flow_chart_md", "add_flow_chart", "add_flow_overview", "phase_tag", "bar_rows_md", "stack_row_md", "frac", "md_from_html", "md_inline", "pct", "phase_legend", "rate", "ratio_txt", "stack_row"]
