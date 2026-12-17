import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "klima_live.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Crée les tables si elles n'existent pas encore."""
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS questions (
                id TEXT PRIMARY KEY,
                text TEXT NOT NULL,
                page INTEGER NOT NULL,
                upvotes INTEGER DEFAULT 1,
                answered INTEGER DEFAULT 0,
                time TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS page_stats (
                page INTEGER PRIMARY KEY,
                ok INTEGER DEFAULT 0,
                flou INTEGER DEFAULT 0,
                bloque INTEGER DEFAULT 0
            )
        """)
        conn.commit()


def load_questions():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM questions").fetchall()
        return [
            {
                "id": r["id"],
                "text": r["text"],
                "page": r["page"],
                "upvotes": r["upvotes"],
                "answered": bool(r["answered"]),
                "time": r["time"],
            }
            for r in rows
        ]


def save_question(q: dict):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO questions (id, text, page, upvotes, answered, time)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (q["id"], q["text"], q["page"], q["upvotes"], int(q["answered"]), q["time"]),
        )
        conn.commit()


def load_page_stats():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM page_stats").fetchall()
        return {
            r["page"]: {"ok": r["ok"], "flou": r["flou"], "bloque": r["bloque"]}
            for r in rows
        }


def save_page_stat(page: int, counts: dict):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO page_stats (page, ok, flou, bloque)
            VALUES (?, ?, ?, ?)
            """,
            (page, counts["ok"], counts["flou"], counts["bloque"]),
        )
        conn.commit()


def clear_all():
    with get_conn() as conn:
        conn.execute("DELETE FROM questions")
        conn.execute("DELETE FROM page_stats")
        conn.commit()