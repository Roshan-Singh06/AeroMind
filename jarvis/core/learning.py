"""Evidence-aware memory, project-scoped retrieval, and feedback loop for JARVIS.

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
    conn.execute("""CREATE TABLE IF NOT EXISTS evidence (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, content TEXT NOT NULL,
        source_urls TEXT NOT NULL DEFAULT '', source_type TEXT NOT NULL DEFAULT 'document',
        status TEXT NOT NULL DEFAULT 'pending', reviewer_note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS memories (
        id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, content TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'candidate', origin TEXT NOT NULL DEFAULT 'conversation_feedback',
        confidence REAL NOT NULL DEFAULT 0.5, created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL, answer TEXT NOT NULL,
        rating TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS retrieval_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type TEXT NOT NULL,
        entity_id INTEGER NOT NULL, query TEXT NOT NULL DEFAULT '',
        project TEXT NOT NULL DEFAULT 'general', created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS feedback_memory (
        feedback_id INTEGER NOT NULL, entity_type TEXT NOT NULL,
        entity_id INTEGER NOT NULL, PRIMARY KEY(feedback_id,entity_type,entity_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS memory_archive_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id INTEGER NOT NULL,
        reason TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS project_assignments (
        entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL, project TEXT NOT NULL,
        PRIMARY KEY(entity_type, entity_id))""")
    conn.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS verified_evidence_fts
        USING fts5(title, content, source_urls, tokenize='porter')""")
    conn.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS approved_memory_fts
        USING fts5(category, content, tokenize='porter')""")
    conn.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS project_evidence_fts
        USING fts5(title, content, source_urls, project, tokenize='porter')""")
    conn.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS project_memory_fts
        USING fts5(category, content, project, tokenize='porter')""")
    # One-time migration/rebuild gives FTS rowids stable links to source records.
    marker = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='jarvis_schema_meta'").fetchone()
    conn.execute("CREATE TABLE IF NOT EXISTS jarvis_schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    done = conn.execute("SELECT value FROM jarvis_schema_meta WHERE key='project_fts_v1'").fetchone()
    if not done:
        conn.execute("DELETE FROM project_evidence_fts")
        conn.execute("DELETE FROM project_memory_fts")
        for row in conn.execute("SELECT id,title,content,source_urls FROM evidence WHERE status='verified'").fetchall():
            project = conn.execute("SELECT project FROM project_assignments WHERE entity_type='evidence' AND entity_id=?", (row['id'],)).fetchone()
            conn.execute("INSERT INTO project_evidence_fts(rowid,title,content,source_urls,project) VALUES(?,?,?,?,?)",
                         (row['id'], row['title'], row['content'], row['source_urls'], project['project'] if project else 'general'))
        for row in conn.execute("SELECT id,category,content FROM memories WHERE status='approved'").fetchall():
            project = conn.execute("SELECT project FROM project_assignments WHERE entity_type='memory' AND entity_id=?", (row['id'],)).fetchone()
            conn.execute("INSERT INTO project_memory_fts(rowid,category,content,project) VALUES(?,?,?,?)",
                         (row['id'], row['category'], row['content'], project['project'] if project else 'general'))
        conn.execute("INSERT OR REPLACE INTO jarvis_schema_meta(key,value) VALUES('project_fts_v1','1')")
    return conn


def _now():
    return datetime.now(timezone.utc).isoformat()


def _terms(query):
    return re.findall(r"[\w-]+", query or "")[:16]


def _project_name(project):
    value = (project or "general").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9 _-]{0,39}", value):
        raise ValueError("Project names may contain letters, numbers, spaces, _ and - (max 40 chars).")
    return value


def assign_project(entity_type, entity_id, project):
    if entity_type not in ("evidence", "memory"):
        raise ValueError("Project assignment supports evidence or memory.")
    project = _project_name(project)
    with _db() as db:
        table = "evidence" if entity_type == "evidence" else "memories"
        if not db.execute(f"SELECT 1 FROM {table} WHERE id=?", (int(entity_id),)).fetchone():
            raise ValueError("Knowledge item not found.")
        db.execute("INSERT OR REPLACE INTO project_assignments(entity_type,entity_id,project) VALUES(?,?,?)",
                   (entity_type, int(entity_id), project))
        if entity_type == "evidence":
            row = db.execute("SELECT title,content,source_urls,status FROM evidence WHERE id=?", (int(entity_id),)).fetchone()
            if row["status"] == "verified":
                db.execute("INSERT OR REPLACE INTO project_evidence_fts(rowid,title,content,source_urls,project) VALUES(?,?,?,?,?)",
                           (int(entity_id), row["title"], row["content"], row["source_urls"], project))
        else:
            row = db.execute("SELECT category,content,status FROM memories WHERE id=?", (int(entity_id),)).fetchone()
            if row["status"] == "approved":
                db.execute("INSERT OR REPLACE INTO project_memory_fts(rowid,category,content,project) VALUES(?,?,?,?)",
                           (int(entity_id), row["category"], row["content"], project))
    return project


def project_names():
    with _db() as db:
        rows = db.execute("SELECT DISTINCT project FROM project_assignments ORDER BY project").fetchall()
    return ["general"] + [r["project"] for r in rows if r["project"] != "general"]


def record_feedback(question, answer, rating, note="", retrieved_items=None):
    with _db() as db:
        cur = db.execute("INSERT INTO feedback(question,answer,rating,note,created_at) VALUES(?,?,?,?,?)",
                         (question[:5000], answer[:12000], rating, note[:2000], _now()))
        for item in (retrieved_items or []):
            if item.get("entity_type") in ("evidence", "memory") and item.get("id") is not None:
                db.execute("INSERT OR IGNORE INTO feedback_memory(feedback_id,entity_type,entity_id) VALUES(?,?,?)",
                           (cur.lastrowid, item["entity_type"], int(item["id"])))
        return cur.lastrowid


def add_candidate_memory(category, content, origin="conversation_feedback", project="general"):
    if not content.strip():
        return None
    project = _project_name(project)
    with _db() as db:
        cur = db.execute("INSERT INTO memories(category,content,status,origin,confidence,created_at) VALUES(?,?,'candidate',?,0.5,?)",
                         (category[:80], content[:8000], origin[:200], _now()))
        if project != "general":
            db.execute("INSERT OR REPLACE INTO project_assignments(entity_type,entity_id,project) VALUES('memory',?,?)",
                       (cur.lastrowid, project))
        return cur.lastrowid


def review_memory(memory_id, approve, reviewer_note=""):
    with _db() as db:
        row = db.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
        if row is None:
            raise ValueError("Memory candidate not found.")
        status = "approved" if approve else "rejected"
        db.execute("UPDATE memories SET status=? WHERE id=?", (status, memory_id))
        if approve:
            project = db.execute("SELECT project FROM project_assignments WHERE entity_type='memory' AND entity_id=?", (memory_id,)).fetchone()
            db.execute("INSERT OR REPLACE INTO project_memory_fts(rowid,category,content,project) VALUES(?,?,?,?)",
                       (memory_id, row["category"], row["content"], project["project"] if project else "general"))
        return status


def approved_memories(limit=100):
    with _db() as db:
        return [dict(r) for r in db.execute(
            "SELECT m.id,m.category,m.content,COALESCE(p.project,'general') AS project "
            "FROM memories m LEFT JOIN project_assignments p ON p.entity_type='memory' AND p.entity_id=m.id "
            "WHERE m.status='approved' ORDER BY m.id DESC LIMIT ?", (limit,)).fetchall()]


def archive_memory(memory_id, reason):
    """Archive (never hard-delete) an approved memory after explicit human review."""
    if not reason.strip():
        raise ValueError("A reason is required to archive a memory.")
    with _db() as db:
        row = db.execute("SELECT status FROM memories WHERE id=?", (int(memory_id),)).fetchone()
        if row is None or row["status"] != "approved":
            raise ValueError("Only an approved memory can be archived.")
        db.execute("UPDATE memories SET status='archived' WHERE id=?", (int(memory_id),))
        db.execute("DELETE FROM project_memory_fts WHERE rowid=?", (int(memory_id),))
        db.execute("INSERT INTO memory_archive_log(memory_id,reason,created_at) VALUES(?,?,?)",
                   (int(memory_id), reason[:1000], _now()))
    return "archived"


def add_evidence(title, content, source_urls, source_type="web", project="general"):
    urls = [u.strip() for u in source_urls if u.strip()]
    if not title.strip() or not content.strip():
        raise ValueError("A title and content are required.")
    if not urls:
        raise ValueError("Add at least one source URL or document reference.")
    project = _project_name(project)
    with _db() as db:
        cur = db.execute("INSERT INTO evidence(title,content,source_urls,source_type,status,created_at) VALUES(?,?,?,?, 'pending', ?)",
                         (title[:300], content[:16000], "\\n".join(urls[:10]), source_type[:40], _now()))
        if project != "general":
            db.execute("INSERT OR REPLACE INTO project_assignments(entity_type,entity_id,project) VALUES('evidence',?,?)",
                       (cur.lastrowid, project))
        return cur.lastrowid


def review_evidence(evidence_id, approve, reviewer_note=""):
    with _db() as db:
        row = db.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
        if row is None:
            raise ValueError("Evidence record not found.")
        status = "verified" if approve else "rejected"
        db.execute("UPDATE evidence SET status=?,reviewer_note=? WHERE id=?", (status, reviewer_note[:2000], evidence_id))
        if approve:
            project = db.execute("SELECT project FROM project_assignments WHERE entity_type='evidence' AND entity_id=?", (evidence_id,)).fetchone()
            db.execute("INSERT OR REPLACE INTO project_evidence_fts(rowid,title,content,source_urls,project) VALUES(?,?,?,?,?)",
                       (evidence_id, row["title"], row["content"], row["source_urls"], project["project"] if project else "general"))
        else:
            db.execute("DELETE FROM project_evidence_fts WHERE rowid=?", (evidence_id,))
        return status


def pending_evidence(limit=30):
    with _db() as db:
        return [dict(r) for r in db.execute("SELECT * FROM evidence WHERE status='pending' ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def pending_memories(limit=30):
    with _db() as db:
        return [dict(r) for r in db.execute("SELECT m.*,COALESCE(p.project,'general') AS project FROM memories m LEFT JOIN project_assignments p ON p.entity_type='memory' AND p.entity_id=m.id WHERE m.status='candidate' ORDER BY m.id DESC LIMIT ?", (limit,)).fetchall()]


def _match(query):
    terms = _terms(query)
    return ' OR '.join('"' + t.replace('"', '""') + '"' for t in terms) if terms else ""


def search_verified(query, limit=5, project="general"):
    match = _match(query)
    if not match:
        return []
    project = _project_name(project)
    with _db() as db:
        rows = db.execute("SELECT rowid AS id,title,content,source_urls,project FROM project_evidence_fts WHERE project_evidence_fts MATCH ? AND (project=? OR project='general') ORDER BY rank LIMIT ?",
                          (match, project, limit)).fetchall()
        result = [dict(r) for r in rows]
        for item in result:
            db.execute("INSERT INTO retrieval_events(entity_type,entity_id,query,project,created_at) VALUES('evidence',?,?,?,?)",
                       (item["id"], query[:1000], project, _now()))
    return result


def search_memories(query, limit=4, project="general"):
    match = _match(query)
    if not match:
        return []
    project = _project_name(project)
    with _db() as db:
        rows = db.execute("SELECT rowid AS id,category,content,project FROM project_memory_fts WHERE project_memory_fts MATCH ? AND (project=? OR project='general') ORDER BY rank LIMIT ?",
                          (match, project, limit)).fetchall()
        result = [dict(r) for r in rows]
        for item in result:
            db.execute("INSERT INTO retrieval_events(entity_type,entity_id,query,project,created_at) VALUES('memory',?,?,?,?)",
                       (item["id"], query[:1000], project, _now()))
    return result


def stats():
    with _db() as db:
        return {
            "verified_sources": db.execute("SELECT count(*) FROM evidence WHERE status='verified'").fetchone()[0],
            "pending_sources": db.execute("SELECT count(*) FROM evidence WHERE status='pending'").fetchone()[0],
            "approved_memories": db.execute("SELECT count(*) FROM memories WHERE status='approved'").fetchone()[0],
            "candidate_memories": db.execute("SELECT count(*) FROM memories WHERE status='candidate'").fetchone()[0],
            "feedback_entries": db.execute("SELECT count(*) FROM feedback").fetchone()[0],
        }
