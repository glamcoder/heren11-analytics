"""Render authored reports without network access or changing their content."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from weasyprint import HTML
from sync import write_json

def digest(data):
    return hashlib.sha256(data).hexdigest()

def deny_fetch(url, *args, **kwargs):
    raise ValueError("External resources prohibited in authored reports: "+url)

def render(folder):
    folder=Path(folder)
    source=folder/"report.html"
    narrative=folder/"narrative.md"
    metrics=folder/"metrics.json"
    manifest=folder/"authoring.json"
    inputs=[source,narrative,metrics,manifest]
    for p in inputs:
        if not p.is_file() or not p.stat().st_size:
            raise ValueError(f"Missing authored report input: {p}")
    meta=json.loads(manifest.read_text())
    m=json.loads(metrics.read_text())
    if meta["source_revision"]!=m["source_revision"]:
        raise ValueError("Source revision mismatch")
    y,w,_=dt.date.fromisoformat(m["cutoff_exclusive"]).isocalendar()
    if meta["week"]!=folder.name or folder.name!=f"{y}-W{w:02}":
        raise ValueError("Week mismatch")
    for p in inputs[:3]:
        if meta["sha256"][p.name]!=digest(p.read_bytes()):
            raise ValueError(f"Input digest mismatch: {p}")
    from weasyprint import __version__
    fingerprint=digest(json.dumps({"inputs":{p.name:digest(p.read_bytes()) for p in inputs},"renderer":digest(Path(__file__).read_bytes()),"weasyprint":__version__},sort_keys=True).encode())
    marker=folder/"authored-render.json"
    pdf=folder/"report.pdf"
    md=folder/"report.md"
    if marker.exists():
        previous=json.loads(marker.read_text())
        if previous.get("fingerprint")==fingerprint and pdf.exists() and md.exists() and previous.get("pdf_sha256")==digest(pdf.read_bytes()) and md.read_bytes()==narrative.read_bytes():
            print("Unchanged:",folder)
            return
    document=HTML(string=source.read_text(encoding="utf-8"),url_fetcher=deny_fetch).render()
    if not document.pages:
        raise ValueError("Empty PDF")
    data=document.write_pdf()
    pdf.write_bytes(data)
    md.write_bytes(narrative.read_bytes())
    write_json(marker,{"fingerprint":fingerprint,"pdf_sha256":digest(data),"pages":len(document.pages),"source_revision":meta["source_revision"],"renderer":"authored-html"})
    print("AUTHORED_REPORT",folder,len(document.pages),"pages")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder")
    render(p.parse_args().folder)
