import sqlite3
from sqlite3 import Connection

def db_connect() -> (Connection, sqlite3.Cursor):
    conn = sqlite3.connect("referrals.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Users jadvali:
    # credited: 0 => referal hali kredit qilinmagan, 1 => kredit qilingan
    cur.execute("""CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY,
        invited_by INTEGER,
        points INTEGER DEFAULT 0,
        bonus INTEGER DEFAULT 0,
        credited INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now'))
    )""")
    conn.commit()

    # Indexlar
    cur.execute("CREATE INDEX IF NOT EXISTS idx_invited_by ON users(invited_by)")
    conn.commit()

    return conn, cur

def safe_decrement(cur, inviter_id, amount=1):
    # points 0 dan pastga tushmasin
    cur.execute("SELECT points FROM users WHERE user_id=?", (inviter_id,))
    row = cur.fetchone()
    if not row:
        return
    pts = row[0] or 0
    new_pts = max(0, pts - amount)
    cur.execute("UPDATE users SET points=? WHERE user_id=?", (new_pts, inviter_id))
