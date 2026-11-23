"""Structure-aware chunking + Table-to-Text serialisation."""
from __future__ import annotations

from dataclasses import dataclass, field

from .pdf_parser import Element

MAX_WORDS = 170


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    page: int
    section: str
    chunk_type: str       # prose | table | entity_card
    content: str
    metadata: dict = field(default_factory=dict)

    def embed_text(self, title: str) -> str:
        """Contextual header: title + section are embedded with the content."""
        return f"{title} — {self.section}\n{self.content}" if self.section else f"{title}\n{self.content}"


def table_to_text(rows: list[list[str]], max_rows: int = 12) -> list[str]:
    """Serialise a table as one sentence per row, header names repeated per row
    ("Programme: MBA; Annual tuition: $21,000.00"). Large tables are windowed."""
    if not rows:
        return []
    header, body = rows[0], rows[1:] or [rows[0]]
    lines = ["; ".join(f"{h}: {v}" for h, v in zip(header, r) if v) + "." for r in body]
    md = "| " + " | ".join(header) + " |"
    return ["\n".join([f"Table columns: {md}", *lines[i:i + max_rows]]) for i in range(0, len(lines), max_rows)]


def chunk_elements(doc_id: str, elements: list[Element]) -> list[Chunk]:
    chunks: list[Chunk] = []
    section, buf, buf_page = "", [], 1

    def flush():
        nonlocal buf
        if buf:
            chunks.append(Chunk(f"{doc_id}#c{len(chunks)}", doc_id, buf_page, section, "prose", " ".join(buf)))
            buf = []

    for el in elements:
        if el.kind == "heading":
            flush()
            section = el.text
        elif el.kind == "table":
            flush()
            for txt in table_to_text(el.rows):
                chunks.append(Chunk(f"{doc_id}#c{len(chunks)}", doc_id, el.page, section, "table", txt,
                                    {"n_rows": len(el.rows) - 1}))
        else:
            words = el.text.split()
            if buf and len(" ".join(buf).split()) + len(words) > MAX_WORDS:
                flush()
            if not buf:
                buf_page = el.page
            buf.append(el.text)
            while len(" ".join(buf).split()) > MAX_WORDS * 1.5:  # very long paragraph: hard split
                w = " ".join(buf).split()
                buf = [" ".join(w[:MAX_WORDS])]
                flush()
                buf = [" ".join(w[MAX_WORDS - 20:])]  # 20-word overlap
    flush()
    return chunks
