"""Small local knowledge vault using SQLite FTS5.

For durable cloud memory, point JARVIS_DB_PATH at a persistent volume or external DB.
"""
import os
import re
import sqlite3
from pathlib import Path
from typing import Iterable

DB_PATH = os.getenv("JARVIS_DB_PATH", "jarvis_memory.sqlite3")


def _connect():
    db = sqlite3.connect(DB_PATH)
    db.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge
        USING fts5(title, source, content, tokenize='porter')
    """)
    return db


def _chunks(text: str, size: int = 1100, overlap: int = 140) -> Iterable[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return
    start = 0
    while start < len(clean):
        end = min(len(clean), start + size)
        yield clean[start:end]
        if end == len(clean):
            break
        start = max(start + 1, end - overlap)


def add_text(title: str, source: str, text: str) -> int:
    chunks = list(_chunks(text))
    if not chunks:
        return 0
    with _connect() as db:
        db.executemany(
            "INSERT INTO knowledge(title, source, content) VALUES (?, ?, ?)",
            [(title, source, chunk) for chunk in chunks],
        )
    return len(chunks)


def search(query: str, limit: int = 5) -> list[dict]:
    terms = re.findall(r"[\w-]+", query)
    if not terms:
        return []
    # FTS query is constructed only from escaped word tokens, not raw user syntax.
    match = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms[:12])
    try:
        with _connect() as db:
            rows = db.execute(
                "SELECT title, source, content, rank FROM knowledge "
                "WHERE knowledge MATCH ? ORDER BY rank LIMIT ?",
                (match, limit),
            ).fetchall()
        return [{"title": r[0], "source": r[1], "content": r[2]} for r in rows]
    except sqlite3.OperationalError:
        return []


def count_items() -> int:
    with _connect() as db:
        return db.execute("SELECT count(*) FROM knowledge").fetchone()[0]
