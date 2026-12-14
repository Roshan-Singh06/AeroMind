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

def retrieve_interactions(query, project="general", limit=3, scan_limit=500):
    """Retrieve encrypted historical turns by relevance without treating them as verified facts."""
    cipher = _cipher()
    if cipher is None or not (query or "").strip():
        return []
    query_terms = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
    if not query_terms:
        return []
    project = (project or "general")[:40]
    with _db() as db:
        rows = db.execute(
            "SELECT id,prompt_cipher,answer_cipher,project,importance,frequency,status,created_at "
            "FROM interaction_archive WHERE project IN (?, 'general') "
            "ORDER BY created_at DESC LIMIT ?",
            (project, scan_limit),
        ).fetchall()
    ranked = []
    for row in rows:
        try:
            prompt = cipher.decrypt(row["prompt_cipher"]).decode("utf-8")
            answer = cipher.decrypt(row["answer_cipher"]).decode("utf-8")
        except Exception:
            continue
        terms = set(re.findall(r"[a-z0-9]{3,}", (prompt + " " + answer[:1800]).lower()))
        if not terms:
            continue
        overlap = len(query_terms & terms) / len(query_terms)
        density = len(query_terms & terms) / max(1, len(query_terms | terms))
        score = 0.75 * overlap + 0.25 * density + min(row["importance"], 10) * 0.003
        if score >= 0.10:
            ranked.append({
                "id": row["id"], "prompt": prompt, "answer": answer,
                "project": row["project"], "importance": row["importance"],
                "frequency": row["frequency"], "status": row["status"],
                "created_at": row["created_at"], "relevance": round(score, 3),
            })
    ranked.sort(key=lambda item: (item["relevance"], item["importance"], item["created_at"]), reverse=True)
    return ranked[:max(1, min(int(limit), 5))]

def review_candidates(limit=20):
    """Return decrypted high-value/repeated turns for human approval in the Learning Vault."""
    cipher = _cipher()
    if cipher is None:
        return []
    with _db() as db:
        rows = db.execute(
            "SELECT id,prompt_cipher,answer_cipher,project,importance,frequency,created_at "
            "FROM interaction_archive WHERE status='review_candidate' ORDER BY importance DESC,frequency DESC,created_at DESC LIMIT ?",
            (max(1, min(int(limit), 50)),),
        ).fetchall()
    items = []
    for row in rows:
        try:
            items.append({
                "id": row["id"],
                "prompt": cipher.decrypt(row["prompt_cipher"]).decode("utf-8"),
                "answer": cipher.decrypt(row["answer_cipher"]).decode("utf-8"),
                "project": row["project"], "importance": row["importance"],
                "frequency": row["frequency"], "created_at": row["created_at"],
            })
        except Exception:
            continue
    return items

def mark_review_candidate(interaction_id, approved):
    """Mark a conversation candidate after it has been copied into the curated memory queue."""
    status = "promoted_to_memory_queue" if approved else "dismissed"
    with _db() as db:
        cur = db.execute(
            "UPDATE interaction_archive SET status=? WHERE id=? AND status='review_candidate'",
            (status, int(interaction_id)),
        )
        return cur.rowcount == 1

