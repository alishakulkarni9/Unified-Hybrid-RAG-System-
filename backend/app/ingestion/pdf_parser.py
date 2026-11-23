"""PDF -> ordered elements (heading / paragraph / table) using PyMuPDF.
Headings are detected by font size; tables by page.find_tables(); table areas are
excluded from prose so table content is not duplicated."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata
from pathlib import Path

import pymupdf as fitz


@dataclass
class Element:
    kind: str            # heading | paragraph | table
    page: int
    text: str = ""
    rows: list[list[str]] = field(default_factory=list)


def _inside(b: tuple, r: fitz.Rect) -> bool:
    x0, y0, x1, y1 = b
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return r.x0 - 2 <= cx <= r.x1 + 2 and r.y0 - 2 <= cy <= r.y1 + 2


def _clean(text: str) -> str:
    """NFKC folds ligatures (ﬁ -> fi) so keyword search and embeddings see normal words."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


def _cell_text(page, rect) -> str:
    """Rebuild cell text from glyphs ordered by line then x; insert spaces on visual gaps."""
    chars = [ch for b in page.get_text("rawdict", clip=rect)["blocks"] if b.get("type") == 0
             for ln in b["lines"] for sp in ln["spans"] for ch in sp["chars"]
             if rect.contains(fitz.Point((ch["bbox"][0] + ch["bbox"][2]) / 2, (ch["bbox"][1] + ch["bbox"][3]) / 2))]
    chars.sort(key=lambda ch: (round(ch["bbox"][3] / 4), ch["bbox"][0]))
    out, prev = [], None
    for ch in chars:
        if prev is not None:
            new_line = abs(ch["bbox"][3] - prev["bbox"][3]) > 3
            gap = ch["bbox"][0] - prev["bbox"][2]
            if new_line or gap > 1.5:
                out.append(" ")
        out.append(ch["c"])
        prev = ch
    return _clean("".join(out))


def parse_pdf(path: str | Path) -> list[Element]:
    doc = fitz.open(str(path))
    sizes: list[float] = []
    pages = []
    for pno, page in enumerate(doc, start=1):
        try:
            tables = list(page.find_tables().tables)
        except Exception:  # pragma: no cover - table finder is best-effort
            tables = []
        rects = [fitz.Rect(t.bbox) for t in tables]
        blocks = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            # line-level pass: headings are often merged into the same block as body text
            run: list[str] = []
            run_y, run_size = 0.0, 0.0
            for line in b["lines"]:
                if any(_inside(line["bbox"], r) for r in rects):
                    continue
                spans = [s for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                text = _clean(" ".join(s["text"] for s in line["spans"]))
                size = round(max(s["size"] for s in spans), 1)
                sizes.append(size)
                if run and abs(size - run_size) > 0.6:   # font size change => new element
                    blocks.append((run_y, "text", " ".join(run), run_size))
                    run = []
                if not run:
                    run_y, run_size = line["bbox"][1], size
                run.append(text)
            if run:
                blocks.append((run_y, "text", " ".join(run), run_size))
        for t, r in zip(tables, rects):
            # read each cell from its own glyphs: more faithful spacing/decimals than t.extract()
            rows = [[_cell_text(page, fitz.Rect(c)) if c else "" for c in row.cells] for row in t.rows]
            rows = [r_ for r_ in rows if any(r_)]
            if rows:
                blocks.append((r.y0, "table", rows, 0))
        blocks.sort(key=lambda x: x[0])
        pages.append((pno, blocks))

    body = sorted(sizes)[len(sizes) // 2] if sizes else 10.0  # median font size = body text
    out: list[Element] = []
    for pno, blocks in pages:
        for _, kind, content, size in blocks:
            if kind == "table":
                out.append(Element("table", pno, rows=content))
            elif size >= body + 1.5 and len(content) < 120:
                out.append(Element("heading", pno, text=content))
            else:
                out.append(Element("paragraph", pno, text=content))
    return out
