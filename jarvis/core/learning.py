"""Evidence-aware memory and feedback loop for JARVIS.

Facts are never promoted to verified status by similarity or model confidence alone.
A human reviewer explicitly approves evidence before it enters verified retrieval.
"""
import os
import re
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.getenv("JARVIS_DB_PATH", "jarvis_memory.sqlite3")


def _db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS evidence (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            source_urls TEXT NOT NULL DEFAULT '',
            source_type TEXT NOT NULL DEFAULT 'document',
            status TEXT NOT NULL DEFAULT 'pending',
            reviewer_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'candidate',
            origin TEXT NOT NULL DEFAULT 'conversation_feedback',
            confidence REAL NOT NULL DEFAULT 0.5,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            rating TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS verified_evidence_fts
        USING fts5(title, content, source_urls, tokenize='porter')
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS approved_memory_fts
        USING fts5(category, content, tokenize='porter')
    """)
    return conn


def _now():
    return datetime.now(timezone.utc).isoformat()


def _terms(query):
    return re.findall(r"[\w-]+", query or "")[:16]


def record_feedback(question, answer, rating, note=""):
    with _db() as db:
        cur = db.execute(
            "INSERT INTO feedback(question,answer,rating,note,created_at) VALUES(?,?,?,?,?)",
            (question[:5000], answer[:12000], rating, note[:2000], _now()),
        )
        return cur.lastrowid


def add_candidate_memory(category, content, origin="conversation_feedback"):
    if not content.strip():
        return None
    with _db() as db:
        cur = db.execute(
            "INSERT INTO memories(category,content,status,origin,confidence,created_at) "
            "VALUES(?,?,'candidate',?,0.5,?)",
            (category[:80], content[:8000], origin[:200], _now()),
        )
        return cur.lastrowid


def review_memory(memory_id, approve, reviewer_note=""):
    with _db() as db:
        row = db.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
        if row is None:
            raise ValueError("Memory candidate not found.")
        status = "approved" if approve else "rejected"
        db.execute("UPDATE memories SET status=? WHERE id=?", (status, memory_id))
        if approve:
            db.execute(
                "INSERT INTO approved_memory_fts(category,content) VALUES(?,?)",
                (row["category"], row["content"]),
            )
        return status


def add_evidence(title, content, source_urls, source_type="web"):
    urls = [u.strip() for u in source_urls if u.strip()]
    if not title.strip() or not content.strip():
        raise ValueError("A title and content are required.")
    if not urls:
        raise ValueError("Add at least one source URL or document reference.")
    with _db() as db:
        cur = db.execute(
            "INSERT INTO evidence(title,content,source_urls,source_type,status,created_at) "
            "VALUES(?,?,?,?, 'pending', ?)",
            (title[:300], content[:16000], "\n".join(urls[:10]), source_type[:40], _now()),
        )
        return cur.lastrowid


def review_evidence(evidence_id, approve, reviewer_note=""):
    with _db() as db:
        row = db.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
        if row is None:
            raise ValueError("Evidence record not found.")
        status = "verified" if approve else "rejected"
        db.execute(
            "UPDATE evidence SET status=?,reviewer_note=? WHERE id=?",
            (status, reviewer_note[:2000], evidence_id),
        )
        if approve:
            db.execute(
                "INSERT INTO verified_evidence_fts(title,content,source_urls) VALUES(?,?,?)",
                (row["title"], row["content"], row["source_urls"]),
            )
        return status


def pending_evidence(limit=30):
    with _db() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM evidence WHERE status='pending' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()]


def pending_memories(limit=30):
    with _db() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM memories WHERE status='candidate' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()]


def search_verified(query, limit=5):
    terms = _terms(query)
    if not terms:
        return []
    match = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
    with _db() as db:
        rows = db.execute(
            "SELECT title,content,source_urls FROM verified_evidence_fts "
            "WHERE verified_evidence_fts MATCH ? ORDER BY rank LIMIT ?",
            (match, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def search_memories(query, limit=4):
    terms = _terms(query)
    if not terms:
        return []
    match = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
    with _db() as db:
        rows = db.execute(
            "SELECT category,content FROM approved_memory_fts "
            "WHERE approved_memory_fts MATCH ? ORDER BY rank LIMIT ?",
            (match, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def stats():
    with _db() as db:
        return {
            "verified_sources": db.execute("SELECT count(*) FROM evidence WHERE status='verified'").fetchone()[0],
            "pending_sources": db.execute("SELECT count(*) FROM evidence WHERE status='pending'").fetchone()[0],
            "approved_memories": db.execute("SELECT count(*) FROM memories WHERE status='approved'").fetchone()[0],
            "candidate_memories": db.execute("SELECT count(*) FROM memories WHERE status='candidate'").fetchone()[0],
            "feedback_entries": db.execute("SELECT count(*) FROM feedback").fetchone()[0],
        }
