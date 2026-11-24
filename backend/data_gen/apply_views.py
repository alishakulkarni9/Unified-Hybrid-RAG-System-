"""Apply db/views.sql to an existing database without regenerating data:
    python -m data_gen.apply_views"""
from __future__ import annotations

from app.config import BACKEND_DIR
from app.db import admin_connect


def apply_views() -> None:
    with admin_connect() as conn:
        conn.execute((BACKEND_DIR / "db" / "views.sql").read_text(encoding="utf-8"))


if __name__ == "__main__":
    apply_views()
    print("Views applied: uni.v_student_fee_status, uni.v_student_current_load")
