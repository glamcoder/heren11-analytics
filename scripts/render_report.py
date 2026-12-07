"""Render an archived metrics + editorial pair. No network calls."""
import argparse
import hashlib
import json
from pathlib import Path
from html import escape
from jsonschema import validate
from weasyprint import HTML, CSS
from sync import write_json

TEAM="Spaarnestad HS 11"
def render(folder):
    folder=Path(folder)
    metrics=json.loads((folder/"metrics.json").read_text())
    analysis=json.loads((folder/"analysis.json").read_text())
    validate(analysis,json.loads(Path("schemas/analysis.schema.json").read_text()))
    if metrics.get("source_revision") != analysis["source_revision"]: raise ValueError("Source revision mismatch")
    if folder.name!=analysis["week"] or metrics.get("cutoff_exclusive") is None:
        raise ValueError("Report week or snapshot missing")
    import datetime as dt
    y,w,_=dt.date.fromisoformat(metrics["cutoff_exclusive"]).isocalendar()
    if analysis["week"]!=f"{y}-W{w:02}": raise ValueError("Snapshot week mismatch")
    fingerprint=hashlib.sha256(b"".join(Path(p).read_bytes() for p in [folder/"metrics.json",folder/"analysis.json","templates/report.css","scripts/render_report.py","schemas/analysis.schema.json"])).hexdigest()
    marker=folder/"render.json"
    if marker.exists() and json.loads(marker.read_text()).get("sha256")==fingerprint and all((folder/n).exists() for n in ("report.pdf","report.md")): return
    e=lambda x:escape(str(x))
    teams=metrics["teams"]; s=teams[TEAM]["season"]
    changes=metrics.get("weekly_changes",{})
    title="HS11 Weekly Championship Intelligence"
    html=[f'<div class="kicker">CHAMPIONSHIP INTELLIGENCE / {e(analysis["week"])}</div><h1>{title}</h1><p>Heren 2e Klasse C · 2026/27</p><div class="tiles">']
    md=[f"# {title} — {analysis['week']}","",f"Source revision: {analysis['source_revision']}","", "## Executive metrics",""]
    for label,value in [("Position",teams[TEAM]["reconstructed_position"]),("Points",s["points"]),("Points per match",s["points_per_match"]),("Rally differential",s["rally_diff"]),("Match record",f"{s['wins']}–{s['losses']}"),("Set record",f"{s['sets_won']}–{s['sets_lost']}")]:
        html.append(f'<div class="tile">{e(label)}<div class="value">{e(value)}</div></div>')
        md.append(f"- {label}: {value}")
    html.append('</div><p class="muted">Reconstructed standings; historical tie order provisional.</p><section class="page"><h2>Championship standings</h2><table>')
    headers=["#","Team","MP","Pts","W–L","Sets","Rally Δ","PPM","Move","Form"]
    html.append("<tr>"+"".join(f"<th>{e(x)}</th>" for x in headers)+"</tr>")
    md+=["","## Championship standings","","| "+" | ".join(headers)+" |","|"+"---|"*len(headers)]
    for t in metrics["reconstructed_ranking"]:
        a=teams[t]["season"]; row=[teams[t]["reconstructed_position"],t,a["played"],a["points"],f"{a['wins']}–{a['losses']}",f"{a['sets_won']}–{a['sets_lost']}",a["rally_diff"],a["points_per_match"],changes.get(t,{}).get("position_delta","—")," ".join(a["recent_form"][::-1])]
        html.append(('<tr class="ours">' if t==TEAM else "<tr>")+"".join(f"<td>{e(x)}</td>" for x in row)+"</tr>")
        md.append("| "+" | ".join(map(str,row))+" |")
    html.append('</table></section><section class="page"><h2>Opponent challenge index</h2><p class="muted">Heuristic-v1 · not a calibrated probability</p>')
    md+=["","## Opponent challenge index","","| Opponent | Score | Weekly delta |","|---|---:|---:|"]
    for t,v in sorted(metrics["difficulty"].items(),key=lambda x:(-x[1]["score"],x[0])):
        html.append(f'<strong>{e(t)} · {v["score"]:.2f}/10</strong> <span class="muted">Δ {e(v.get("delta","—"))}</span><div class="bar"><div class="fill" style="width:{v["score"]*10}%"></div></div>')
        md.append(f"| {t} | {v['score']:.2f} | {v.get('delta','—')} |")
    html.append("</section>")
    html.append('<section class="page"><h2>Competitive landscape</h2><p class="muted">Championship points per match · maximum 5</p>')
    md+=["","## Competitive landscape","","| Team | PPM | Rally differential |","|---|---:|---:|"]
    for t in sorted(teams,key=lambda t:-(teams[t]["season"]["points_per_match"] or 0)):
        a=teams[t]["season"]; ppm=a["points_per_match"] or 0
        html.append(f'<strong>{e(t)} · {ppm:.2f}</strong> <span class="muted">Rally Δ {a["rally_diff"]:+d}</span><div class="bar"><div class="fill" style="width:{ppm*20}%"></div></div>')
        md.append(f"| {t} | {ppm:.2f} | {a['rally_diff']:+d} |")
    html.append('</section><section class="page"><h2>HS11 match performance</h2>')
    md+=["","## HS11 match performance","","| Date | Opponent | Sets | Rally points |","|---|---|---|---|"]
    for m in teams[TEAM]["matches"]:
        score=f"{m['won']}–{m['lost']}"; rally=f"{m['rally_for']}–{m['rally_against']}"
        html.append(f'<div class="card"><span class="muted">{e(m["date"][:10])}</span> <strong>{e(m["opponent"])}</strong> · <strong class="{ "win" if m["result"]=="W" else "loss"}">{score}</strong> · {rally}<div class="muted">{e(" · ".join(f"{a}–{b}" for a,b in (m["scores"] or [])))}</div></div>')
        md.append(f"| {m['date'][:10]} | {m['opponent']} | {score} | {rally} |")
    html.append('</section><section class="page"><h2>Upcoming fixtures</h2>')
    md+=["","## Upcoming fixtures",""]
    for m in metrics.get("fixtures",[]):
        label=f"{m['date'][:10]} {m['date'][11:16]} · {m.get('home','?')} – {m.get('away','?')}"
        html.append(f'<div class="card"><strong>{e(label)}</strong><div class="muted">{e(m.get("venue","Venue unavailable"))}</div></div>')
        md.append(f"- {label} — {m.get('venue','Venue unavailable')}")
    if not metrics.get("fixtures"): html.append("<p>No fixtures supplied for this report week.</p>")
    html.append("</section>")
    if analysis.get("editorial_version")==2:
        if set(analysis["opponents"])!=set(metrics["difficulty"]):
            raise ValueError("Opponent assessments must cover every opponent")
        expected={m["url"] for m in metrics.get("fixtures",[]) if TEAM in (m.get("home"),m.get("away"))}
        actual=[b["fixture_url"] for b in analysis["briefings"]]
        if set(actual)!=expected or len(actual)!=len(expected):
            raise ValueError("Briefings must cover each HS11 fixture exactly once")
        editorial=[{"title":"Executive conclusions","paragraphs":analysis["executive_conclusions"]}]
        editorial+= [{"title":"Opponent assessments","paragraphs":[f"{t} · confidence {v['confidence']}: {v['assessment']} Evidence: {'; '.join(v['evidence'])}" for t,v in sorted(analysis["opponents"].items())]}]
        editorial+= [{"title":"Match briefing: "+b["opponent"],"paragraphs":[b["assessment"]]+b["priorities"]} for b in analysis["briefings"]]
        editorial+= [{"title":"Evidence limitations","paragraphs":analysis["limitations"]}]
    else:
        editorial=[]
    for section in analysis["sections"]+editorial:
        html.append(f'<section class="page"><div class="kicker">ANALYST INTELLIGENCE</div><h2>{e(section["title"])}</h2>')
        md+=["",f"## {section['title']}",""]
        for p in section["paragraphs"]:
            html.append(f'<div class="card"><p>{e(p)}</p></div>')
            md.extend([p,""])
        html.append("</section>")
    html.append(f'<p class="muted">Source revision: {e(analysis["source_revision"])} · cutoff {e(metrics["cutoff_exclusive"])}</p>')
    (folder/"report.md").write_text("\n".join(md)+"\n",encoding="utf-8")
    HTML(string="<!doctype html><html lang='en'><meta charset='utf-8'><body>"+"".join(html)+"</body></html>").write_pdf(folder/"report.pdf",stylesheets=[CSS(filename="templates/report.css")])
    write_json(marker,{"sha256":fingerprint})

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("folder"); render(p.parse_args().folder)
