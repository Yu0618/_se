from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"
DEFAULT_PRESETS = [
    ("手搖飲", "50嵐", "飲料", 65, 0),
    ("麥當勞套餐", "麥當勞", "外食", 169, 0),
    ("炸雞外送", "大仔炸雞", "外送", 180, 1),
    ("超商咖啡", "統一超商", "超商", 55, 0),
]
VALID_CATEGORIES = {"外送", "外食", "飲料", "超商"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")

app = Flask(__name__, static_folder="static")


def get_db_path() -> str:
    return os.environ.get("BITEBUDGET_DB", str(BASE_DIR / "bitebudget.db"))


def get_conn() -> sqlite3.Connection:
    db_path = get_db_path()
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(seed_presets: bool = True) -> None:
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_conn() as conn:
        conn.executescript(schema_sql)
        if seed_presets:
            count = conn.execute("SELECT COUNT(*) AS cnt FROM presets").fetchone()["cnt"]
            if count == 0:
                conn.executemany(
                    """
                    INSERT INTO presets (name, vendor, category, default_price, is_delivery)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    DEFAULT_PRESETS,
                )
        conn.commit()


def _parse_bool_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return 1 if value != 0 else 0
    if isinstance(value, str):
        return 1 if value.strip().lower() in {"1", "true", "yes", "y"} else 0
    return default


def _parse_non_negative_int(value: Any, field_name: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} 必須為整數") from exc
    if parsed < 0:
        raise ValueError(f"{field_name} 不可小於 0")
    return parsed


@app.before_request
def ensure_db() -> None:
    if not getattr(app, "_db_initialized_for_current_path", None) or (
        app._db_initialized_for_current_path != get_db_path()
    ):
        init_db(seed_presets=True)
        app._db_initialized_for_current_path = get_db_path()


@app.get("/")
def index():
    index_file = BASE_DIR / "static" / "index.html"
    if index_file.exists():
        return send_from_directory(app.static_folder, "index.html")
    return jsonify({"service": "BiteBudget API", "status": "ok"})


@app.get("/api/day")
def get_day():
    day = request.args.get("date", "").strip()
    if not DATE_RE.match(day):
        return jsonify({"error": "date 格式必須為 YYYY-MM-DD"}), 400

    month = day[:7]
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, date, item_name, vendor, category, amount,
                   is_delivery, delivery_fee, created_at
            FROM expenses
            WHERE date = ?
            ORDER BY id DESC
            """,
            (day,),
        ).fetchall()

        month_row = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS spent,
                   COALESCE(SUM(delivery_fee), 0) AS delivery_fees
            FROM expenses
            WHERE substr(date, 1, 7) = ?
            """,
            (month,),
        ).fetchone()

        budget_row = conn.execute(
            "SELECT month, monthly_limit, daily_target FROM budgets WHERE month = ?",
            (month,),
        ).fetchone()

    items = [dict(r) for r in rows]
    day_total = sum(x["amount"] for x in items)
    day_delivery_fees = sum(x["delivery_fee"] for x in items)
    delivery_amount = sum(x["amount"] for x in items if x["is_delivery"])
    delivery_ratio = round(delivery_amount / day_total, 4) if day_total > 0 else 0.0

    monthly_limit = budget_row["monthly_limit"] if budget_row else None
    monthly_spent = month_row["spent"]
    remaining_budget = (
        monthly_limit - monthly_spent if monthly_limit is not None else None
    )

    return jsonify(
        {
            "date": day,
            "total": day_total,
            "delivery_fees": day_delivery_fees,
            "delivery_ratio": delivery_ratio,
            "items": items,
            "budget": dict(budget_row) if budget_row else None,
            "month_summary": {
                "month": month,
                "spent": monthly_spent,
                "delivery_fees": month_row["delivery_fees"],
                "remaining": remaining_budget,
            },
        }
    )


@app.get("/api/presets")
def list_presets():
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, name, vendor, category, default_price, is_delivery
            FROM presets
            ORDER BY id ASC
            """
        ).fetchall()
    return jsonify({"presets": [dict(r) for r in rows]})


@app.post("/api/presets")
def create_preset():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()
    vendor = str(payload.get("vendor", "")).strip() or None
    category = str(payload.get("category", "")).strip()
    is_delivery = _parse_bool_int(payload.get("is_delivery"), default=0)

    if not name:
        return jsonify({"error": "name 為必填"}), 400
    if category not in VALID_CATEGORIES:
        return jsonify({"error": f"category 必須為 {sorted(VALID_CATEGORIES)} 之一"}), 400

    try:
        default_price = _parse_non_negative_int(
            payload.get("default_price"), "default_price"
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO presets (name, vendor, category, default_price, is_delivery)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, vendor, category, default_price, is_delivery),
        )
        conn.commit()
        preset_id = cur.lastrowid
        row = conn.execute(
            """
            SELECT id, name, vendor, category, default_price, is_delivery
            FROM presets WHERE id = ?
            """,
            (preset_id,),
        ).fetchone()

    return jsonify(dict(row)), 201


@app.post("/api/expenses")
def create_expense():
    payload = request.get_json(silent=True) or {}
    day = str(payload.get("date", "")).strip()
    item_name = str(payload.get("item_name", "")).strip()
    vendor = str(payload.get("vendor", "")).strip() or None
    category = str(payload.get("category", "")).strip()
    is_delivery = _parse_bool_int(payload.get("is_delivery"), default=0)

    if not DATE_RE.match(day):
        return jsonify({"error": "date 格式必須為 YYYY-MM-DD"}), 400
    if not item_name:
        return jsonify({"error": "item_name 為必填"}), 400
    if category not in VALID_CATEGORIES:
        return jsonify({"error": f"category 必須為 {sorted(VALID_CATEGORIES)} 之一"}), 400

    try:
        amount = _parse_non_negative_int(payload.get("amount"), "amount")
        delivery_fee = _parse_non_negative_int(
            payload.get("delivery_fee", 0), "delivery_fee"
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not is_delivery:
        delivery_fee = 0

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO expenses (
                date, item_name, vendor, category, amount, is_delivery, delivery_fee
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (day, item_name, vendor, category, amount, is_delivery, delivery_fee),
        )
        conn.commit()
        expense_id = cur.lastrowid
        row = conn.execute(
            """
            SELECT id, date, item_name, vendor, category, amount,
                   is_delivery, delivery_fee, created_at
            FROM expenses WHERE id = ?
            """,
            (expense_id,),
        ).fetchone()

    return jsonify(dict(row)), 201


@app.delete("/api/expenses/<int:expense_id>")
def delete_expense(expense_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "找不到該筆消費紀錄"}), 404
    return jsonify({"deleted_id": expense_id})


@app.post("/api/budgets")
def upsert_budget():
    payload = request.get_json(silent=True) or {}
    month = str(payload.get("month", "")).strip()
    if not MONTH_RE.match(month):
        return jsonify({"error": "month 格式必須為 YYYY-MM"}), 400

    try:
        monthly_limit = _parse_non_negative_int(
            payload.get("monthly_limit"), "monthly_limit"
        )
        daily_target = _parse_non_negative_int(
            payload.get("daily_target"), "daily_target"
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO budgets (month, monthly_limit, daily_target)
            VALUES (?, ?, ?)
            ON CONFLICT(month) DO UPDATE SET
                monthly_limit = excluded.monthly_limit,
                daily_target = excluded.daily_target
            """,
            (month, monthly_limit, daily_target),
        )
        conn.commit()
        row = conn.execute(
            "SELECT month, monthly_limit, daily_target FROM budgets WHERE month = ?",
            (month,),
        ).fetchone()

    return jsonify(dict(row))


@app.get("/api/stats")
def get_stats():
    month = request.args.get("month", "").strip()
    if not MONTH_RE.match(month):
        return jsonify({"error": "month 格式必須為 YYYY-MM"}), 400

    with get_conn() as conn:
        top_vendors = conn.execute(
            """
            SELECT COALESCE(vendor, item_name) AS label,
                   SUM(amount) AS total_amount,
                   COUNT(*) AS order_count
            FROM expenses
            WHERE substr(date, 1, 7) = ?
            GROUP BY label
            ORDER BY total_amount DESC
            LIMIT 5
            """,
            (month,),
        ).fetchall()

        totals = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total_spent,
                   COALESCE(SUM(delivery_fee), 0) AS total_delivery_fees,
                   COALESCE(SUM(CASE WHEN is_delivery = 1 THEN amount ELSE 0 END), 0) AS delivery_spent
            FROM expenses
            WHERE substr(date, 1, 7) = ?
            """,
            (month,),
        ).fetchone()

    total_spent = totals["total_spent"]
    delivery_spent = totals["delivery_spent"]
    return jsonify(
        {
            "month": month,
            "total_spent": total_spent,
            "delivery_spent": delivery_spent,
            "total_delivery_fees": totals["total_delivery_fees"],
            "delivery_ratio": (
                round(delivery_spent / total_spent, 4) if total_spent > 0 else 0.0
            ),
            "top_vendors": [dict(r) for r in top_vendors],
        }
    )


if __name__ == "__main__":
    init_db(seed_presets=True)
    app.run(host="127.0.0.1", port=5000, debug=True)
