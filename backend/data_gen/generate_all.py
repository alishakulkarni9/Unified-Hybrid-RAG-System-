"""One command to (re)build the whole dataset reproducibly:
    python -m data_gen.generate_all
1) apply db/schema.sql  2) load seeded relational data via COPY  3) render policy/research PDFs."""
from __future__ import annotations

import sys
from collections import Counter

from app.config import BACKEND_DIR, DOCS_DIR, settings
from app.db import admin_connect

from . import documents, structured


def main() -> None:
    data = structured.generate(seed=settings.seed)
    with admin_connect() as conn:
        conn.execute((BACKEND_DIR / "db" / "schema.sql").read_text(encoding="utf-8"))
        with conn.cursor() as cur:
            for table in structured.LOAD_ORDER:
                cols = structured.TABLE_COLUMNS[table]
                with cur.copy(f"COPY uni.{table} ({', '.join(cols)}) FROM STDIN") as cp:
                    for row in data[table]:
                        cp.write_row(row)
            for t in ("enrolments", "fee_ledger", "timetable", "scholarship_awards"):
                pk = structured.TABLE_COLUMNS[t][0]
                cur.execute(f"SELECT setval(pg_get_serial_sequence('uni.{t}', '{pk}'), (SELECT max({pk}) FROM uni.{t}))")
            counts = {t: cur.execute(f"SELECT count(*) FROM uni.{t}").fetchone()[0] for t in structured.LOAD_ORDER}
        conn.execute((BACKEND_DIR / "db" / "views.sql").read_text(encoding="utf-8"))  # governed semantic views
    print("Loaded rows:", counts)
    docs = documents.generate(DOCS_DIR)
    print("Generated PDFs:", Counter(d["doc_type"] for d in docs), "->", DOCS_DIR)


if __name__ == "__main__":
    sys.exit(main())
