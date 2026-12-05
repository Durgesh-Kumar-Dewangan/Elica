import csv, io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from .engine import SECURITY
FC = ["id", "component", "env", "key", "expected", "actual", "severity", "rule", "impact_score"]
KINDS = ["drift", "environment", "dependency", "critical", "impact", "security", "executive"]
def _f(fs): return [[f["id"], f["component"], f["env"], f["key"], f["expected"], f["actual"], f["severity"], f["rule"], f["impact"]["score"]] for f in fs]
def build(kind, fs, g):
    if kind == "drift": t, cols, rows = "Configuration drift report", FC, _f(fs)
    elif kind == "security": t, cols, rows = "Security configuration report", FC, _f([f for f in fs if f["key"] in SECURITY])
    elif kind == "impact":
        t, cols = "Impact analysis report (potential impact, no runtime evidence)", ["finding", "component", "score", "direct", "downstream", "processes"]
        rows = [[f["id"], f["component"], f["impact"]["score"], ",".join(f["impact"]["direct"]), ",".join(f["impact"]["downstream"]), ",".join(f["impact"]["processes"])] for f in fs]
    elif kind == "environment":
        t, cols, agg = "Environment comparison report", ["base", "target", "component", "findings"], {}
        for f in fs: agg[(f["base_env"], f["env"], f["component"])] = agg.get((f["base_env"], f["env"], f["component"]), 0) + 1
        rows = [[*k, v] for k, v in sorted(agg.items())]
    elif kind == "dependency": t, cols, rows = "Dependency report", ["dependent", "relation", "dependency"], [[e["src"], e["rel"], e["dst"]] for e in g["edges"]]
    elif kind == "critical":
        n = {x["id"]: x for x in g["nodes"]}; open_ = {}
        for f in fs: open_[f["component"]] = open_.get(f["component"], 0) + 1
        t, cols = "Critical component report", ["id", "name", "kind", "criticality", "open_findings"]
        rows = [[i, x["name"], x["kind"], x["crit"], open_.get(i, 0)] for i, x in n.items() if x["crit"] >= 4]
    elif kind == "executive":
        t, cols = "Executive summary", ["metric", "value"]
        rows = [["Open findings", len(fs)]] + [[f"{s} findings", sum(f["severity"] == s for f in fs)] for s in ("critical", "high", "medium", "low")]
        rows += [["Circular dependencies", len(g["cycles"])], ["Highest-priority finding", fs[0]["id"] if fs else "none"]]
    else: raise KeyError(kind)
    return {"title": t, "kind": kind, "columns": cols, "rows": rows}
def render(rep, fmt):
    if fmt == "csv":
        o = io.StringIO(); w = csv.writer(o); w.writerow(rep["columns"]); w.writerows(rep["rows"]); return o.getvalue()
    buf = io.BytesIO(); st = getSampleStyleSheet(); doc = SimpleDocTemplate(buf, pagesize=landscape(A4))
    tb = Table([rep["columns"]] + [[str(c)[:38] for c in r] for r in rep["rows"]] or [rep["columns"]], repeatRows=1)
    tb.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111111")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), .25, colors.grey)]))
    doc.build([Paragraph(rep["title"], st["Title"]), Paragraph("Synthetic data. Impact is potential, not observed.", st["Normal"]), Spacer(1, 10), tb])
    return buf.getvalue()
