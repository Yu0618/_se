import os
import sqlite3
from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__, static_folder="static")
DB_PATH = os.environ.get("BITEBUDGET_DB", "bitebudget.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.get("/")
def index():
    return send_from_directory("static", "index.html")

@app.get("/api/day")
def get_day():
    day = request.args.get("date", "")
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM expenses WHERE date = ? ORDER BY id DESC", (day,)
        ).fetchall()
    items = [dict(r) for r in rows]
    total = sum(x["amount"] for x in items)
    delivery_fees = sum(x["delivery_fee"] for x in items)
    return jsonify({"date": day, "total": total, "delivery_fees": delivery_fees, "items": items})
