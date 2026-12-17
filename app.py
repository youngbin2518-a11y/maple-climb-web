import os
import sqlite3
from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__, static_folder=".", static_url_path="")
DATA_DIR = os.environ.get("DATA_DIR", ".")
DB_PATH = os.path.join(DATA_DIR, "leaderboard.db")

def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS scores (
            user_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            best_m INTEGER NOT NULL DEFAULT 0,
            cur_m INTEGER NOT NULL DEFAULT 0,
            updated_at INTEGER NOT NULL DEFAULT 0
        )
    """)
    return conn

def top30(conn):
    rows = conn.execute(
        "SELECT user_id, name, best_m, cur_m FROM scores ORDER BY best_m DESC, updated_at ASC, user_id ASC LIMIT 30"
    ).fetchall()
    return [dict(r) for r in rows]

@app.get("/")
def index():
    return send_from_directory(".", "index.html")

@app.get("/api/me")
def me():
    uid = request.headers.get("X-Player-Id", "anon")
    conn = get_db()
    try:
        row = conn.execute("SELECT user_id, name, best_m, cur_m FROM scores WHERE user_id = ?", (uid,)).fetchone()
        if row and row["name"]:
            return jsonify(registered=True, user_id=uid, name=row["name"], best_m=row["best_m"], cur_m=row["cur_m"], leaderboard=top30(conn))
        return jsonify(registered=False, user_id=uid, leaderboard=top30(conn))
    finally:
        conn.close()

@app.get("/api/rank")
def rank():
    uid = request.headers.get("X-Player-Id", "anon")
    conn = get_db()
    try:
        return jsonify(leaderboard=top30(conn), me=uid)
    finally:
        conn.close()

@app.post("/api/score")
def post_score():
    data = request.get_json(silent=True) or {}
    uid = request.headers.get("X-Player-Id", "anon")
    name = str(data.get("name", "")).strip()[:12]
    if not name:
        return jsonify(error="nickname_required"), 400
    best_m = max(0, int(data.get("best_m", 0)))
    cur_m = max(0, int(data.get("cur_m", 0)))

    conn = get_db()
    try:
        existing = conn.execute("SELECT best_m FROM scores WHERE user_id = ?", (uid,)).fetchone()
        final_best = max(best_m, existing["best_m"]) if existing else best_m
        conn.execute(
            """
            INSERT INTO scores (user_id, name, best_m, cur_m, updated_at)
            VALUES (?, ?, ?, ?, strftime('%s','now'))
            ON CONFLICT(user_id) DO UPDATE SET
              name = excluded.name,
              best_m = MAX(scores.best_m, excluded.best_m),
              cur_m = excluded.cur_m,
              updated_at = strftime('%s','now')
            """,
            (uid, name, final_best, cur_m),
        )
        conn.commit()
        return jsonify(leaderboard=top30(conn), me=uid)
    finally:
        conn.close()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
