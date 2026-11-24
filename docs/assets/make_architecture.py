"""Generates docs/assets/architecture.svg + .png (slide-ready system architecture)."""
import pymupdf as fitz
from pathlib import Path

W, H = 1600, 960
INK, MUTED, LINE = "#1f2937", "#5b6472", "#6b7280"
C = {  # fill, stroke
    "green": ("#e9f7ef", "#7cc99a"), "navy": ("#34527d", "#34527d"), "lav": ("#f3ecfc", "#c4a6ec"),
    "pink": ("#fdeeee", "#ec9e9e"), "yellow": ("#fff8dc", "#e9cc55"), "blue": ("#e6f0fc", "#86b3e6"), "grey": ("#f3f4f6", "#c7ccd4"),
}
out = []

def box(cx, y, w, h, title, sub=None, col="grey", fs=22, sfs=16, bold=True):
    fill, stroke = C[col]
    x = cx - w / 2
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    tc = "#ffffff" if col == "navy" else INK
    sc = "#dbe4f2" if col == "navy" else MUTED
    lines = title.split("\n")
    total = len(lines) * fs * 1.2 + (sfs * 1.35 if sub else 0)
    ty = y + (h - total) / 2 + fs * 0.95
    for ln in lines:
        out.append(f'<text x="{cx}" y="{ty:.1f}" text-anchor="middle" font-family="Helvetica" font-size="{fs}" '
                   f'font-weight="{"bold" if bold else "normal"}" fill="{tc}">{ln}</text>')
        ty += fs * 1.2
    if sub:
        out.append(f'<text x="{cx}" y="{ty + sfs * 0.15:.1f}" text-anchor="middle" font-family="Helvetica" '
                   f'font-size="{sfs}" fill="{sc}">{sub}</text>')
    return (cx, y, w, h)

def arrow(x1, y1, x2, y2, dashed=False, head=True):
    d = ' stroke-dasharray="7 6"' if dashed else ""
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="2.2"{d}/>')
    if head:
        import math
        a = math.atan2(y2 - y1, x2 - x1); L, Wd = 13, 6.5
        p1 = (x2 - L * math.cos(a) + Wd * math.sin(a), y2 - L * math.sin(a) - Wd * math.cos(a))
        p2 = (x2 - L * math.cos(a) - Wd * math.sin(a), y2 - L * math.sin(a) + Wd * math.cos(a))
        out.append(f'<polygon points="{x2},{y2} {p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}" fill="{LINE}"/>')

def label(x, y, t, fs=15, anchor="middle"):
    out.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="Helvetica" font-size="{fs}" fill="{MUTED}">{t}</text>')

def cylinder(cx, cy, w, h, l1, l2):
    rx, ry = w / 2, 14
    fill, stroke = C["blue"]
    out.append(f'<path d="M{cx-rx},{cy-h/2} L{cx-rx},{cy+h/2} A{rx},{ry} 0 0 0 {cx+rx},{cy+h/2} L{cx+rx},{cy-h/2}" '
               f'fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    out.append(f'<ellipse cx="{cx}" cy="{cy-h/2}" rx="{rx}" ry="{ry}" fill="#f3f8fe" stroke="{stroke}" stroke-width="2"/>')
    out.append(f'<text x="{cx}" y="{cy+6}" text-anchor="middle" font-family="Helvetica" font-size="19" font-weight="bold" fill="{INK}">{l1}</text>')
    out.append(f'<text x="{cx}" y="{cy+30}" text-anchor="middle" font-family="Helvetica" font-size="15" fill="{MUTED}">{l2}</text>')

LX, RX, MX = 330, 1270, 800
# 1. input
box(MX, 28, 420, 58, "Student question in plain English", col="green", fs=22)
arrow(MX, 86, MX, 124)
# 2. intake
box(MX, 124, 600, 84, "Question Intake &amp; Routing", "embedding similarity · intent signals · names → student records", col="navy", fs=24)
# 3. branches
arrow(MX - 220, 208, LX, 268); arrow(MX + 220, 208, RX, 268); arrow(MX, 208, MX, 262)
label(405, 232, "records &amp; numbers", anchor="end"); label(1195, 232, "policies &amp; documents", anchor="start")
box(LX, 268, 440, 70, "Structured: Text-to-SQL", col="navy", fs=23)
box(RX, 268, 440, 70, "Unstructured: Document RAG", col="navy", fs=23)
box(MX, 262, 230, 82, "Hybrid", "uses both paths", col="yellow", fs=22)
arrow(MX - 115, 303, LX + 220, 303, dashed=True); arrow(MX + 115, 303, RX - 220, 303, dashed=True)
# 4. structured chain
ys = [384, 478, 572]
box(LX, ys[0], 440, 66, "Schema context + value linking", "tables, joins, real values · names → keys", col="lav", fs=20, sfs=15)
box(LX, ys[1], 440, 66, "LLM writes SQL", "JSON plan with stated assumptions", col="lav", fs=20, sfs=15)
box(LX, ys[2], 440, 66, "Validate · cost check · run read-only", "self-corrects up to 2 times", col="lav", fs=20, sfs=15)
arrow(LX, 338, LX, ys[0]); arrow(LX, ys[0] + 66, LX, ys[1]); arrow(LX, ys[1] + 66, LX, ys[2])
# 5. unstructured chain
box(RX, ys[0], 440, 66, "Hybrid search", "meaning (pgvector) + keywords → RRF", col="pink", fs=20, sfs=15)
box(RX, ys[1], 440, 66, "Evidence grading (Self-RAG)", "weak evidence → HyDE retry", col="pink", fs=20, sfs=15)
box(RX, ys[2], 440, 66, "Relationship graph", "papers · authors · courses · departments", col="pink", fs=20, sfs=15)
arrow(RX, 338, RX, ys[0]); arrow(RX, ys[0] + 66, RX, ys[1]); arrow(RX, ys[1] + 66, RX, ys[2])
# 6. database in the middle
cylinder(MX, 500, 250, 92, "Neon PostgreSQL", "records · documents · vectors")
arrow(LX + 220, ys[2] + 33, MX - 125, 540, dashed=True, head=False)
arrow(RX - 220, ys[0] + 33, MX + 125, 470, dashed=True, head=False)
label(MX, 590, "single database: SQL + pgvector")
# 7. converge
bus = 690
out.append(f'<polyline points="{LX},{ys[2]+66} {LX},{bus} {RX},{bus} {RX},{ys[2]+66}" fill="none" stroke="{LINE}" stroke-width="2.2"/>')
arrow(MX, bus, MX, 722)
box(MX, 722, 640, 88, "Grounded Answer Generation (LLM)", "merges records + policy · cites every source · verifies every number", col="blue", fs=24)
arrow(MX, 810, MX, 846)
box(MX, 846, 500, 62, "Answer with citations  or  a safe refusal", col="green", fs=21)
# side note
label(1560, 940, "Groq gpt-oss → Gemini fallback · LangGraph orchestration · MCP connector", fs=14, anchor="end")

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       f'<rect width="{W}" height="{H}" fill="#ffffff"/>' + "".join(out) + "</svg>")
dst = Path(r"e:/dell_project/docs/assets"); (dst / "architecture.svg").write_text(svg, encoding="utf-8")
doc = fitz.open("svg", svg.encode("utf-8"))
doc[0].get_pixmap(matrix=fitz.Matrix(2, 2)).save(str(dst / "architecture.png"))
print("ok")
