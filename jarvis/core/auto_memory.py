"""Encrypted automatic conversation archive and importance-based memory triage.

Raw conversation text is never written unless LEA_MEMORY_ENCRYPTION_KEY is configured.
The archive is a retrieval aid, not model-weight training. Candidate items require review.
"""
from __future__ import annotations
import hashlib
import os
import re
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.getenv("JARVIS_DB_PATH", "jarvis_memory.sqlite3")

def _key():
    value = os.getenv("LEA_MEMORY_ENCRYPTION_KEY", "")
    if not value:
        try:
            import streamlit as st
            value = str(st.secrets.get("LEA_MEMORY_ENCRYPTION_KEY", ""))
        except Exception:
            value = ""
    return value.strip()

def _cipher():
    key = _key()
    if not key:
        return None
    try:
        from cryptography.fernet import Fernet
        return Fernet(key.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("LEA_MEMORY_ENCRYPTION_KEY must be a valid Fernet key.") from exc

def _db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS interaction_archive(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        prompt_cipher BLOB, answer_cipher BLOB,
        prompt_fingerprint TEXT NOT NULL,
        project TEXT NOT NULL DEFAULT 'general',
        importance INTEGER NOT NULL DEFAULT 0,
        frequency INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'archive',
        created_at TEXT NOT NULL)""")
    return db

def _redact(text):
    text = re.sub(r'(?i)(api[_ -]?key|token|password|secret|authorization)\s*[:=]\s*[^\s,;]+', r'\1=[REDACTED]', text)
    text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', '[EMAIL REDACTED]', text)
    text = re.sub(r'(?<!\d)(?:\+?\d[\d .()-]{8,}\d)(?!\d)', '[PHONE REDACTED]', text)
    return text

def _importance(prompt, answer):
    p = (prompt or "").lower()
    score = 0
    if re.search(r'\b(remember|save|keep|always|my preference|from now on)\b', p): score += 5
    if re.search(r'\b(project|design|calculation|experiment|research|internship|exam|goal|requirement|constraint|decision)\b', p): score += 3
    if re.search(r'\b(error|bug|fixed|result|dimension|material|standard|deadline|workflow)\b', p): score += 2
    if len(p.split()) >= 18: score += 1
    if len((answer or "").split()) >= 80: score += 1
    return min(score, 10)

def capture_interaction(prompt, answer, project="general"):
    """Encrypt and archive a turn; frequent/high-value turns become review candidates."""
    cipher = _cipher()
    if cipher is None:
        return {"stored": False, "reason": "Encryption key not configured"}
    clean_prompt, clean_answer = _redact(prompt or ""), _redact(answer or "")
    fingerprint = hashlib.sha256(re.sub(r'\W+', ' ', clean_prompt.lower()).strip().encode()).hexdigest()
    score = _importance(clean_prompt, clean_answer)
    now = datetime.now(timezone.utc).isoformat()
    with _db() as db:
        previous = db.execute("SELECT COUNT(*) FROM interaction_archive WHERE prompt_fingerprint=?", (fingerprint,)).fetchone()[0]
        frequency = previous + 1
        status = "review_candidate" if score >= 5 or frequency >= 3 else "archive"
        db.execute("""INSERT INTO interaction_archive
            (prompt_cipher,answer_cipher,prompt_fingerprint,project,importance,frequency,status,created_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            (cipher.encrypt(clean_prompt.encode()), cipher.encrypt(clean_answer.encode()),
             fingerprint, (project or "general")[:40], score, frequency, status, now))
    return {"stored": True, "importance": score, "frequency": frequency, "status": status}

def archive_stats():
    with _db() as db:
        row = db.execute("""SELECT COUNT(*) AS total,
            SUM(CASE WHEN status='review_candidate' THEN 1 ELSE 0 END) AS candidates,
            SUM(CASE WHEN status='archive' THEN 1 ELSE 0 END) AS archived
            FROM interaction_archive""").fetchone()
    return {"total": row["total"] or 0, "candidates": row["candidates"] or 0,
            "archived": row["archived"] or 0, "encryption_enabled": bool(_key())}
