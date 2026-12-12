"""Deterministic reflection and audit tools for JARVIS.

The engine surfaces patterns and review candidates. It never silently deletes memories,
changes evidence status, or treats heuristic similarity as proof of contradiction.
"""
import os
import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone, timedelta

DB_PATH = os.getenv("JARVIS_DB_PATH", "jarvis_memory.sqlite3")


def _connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def _ensure():
    with _connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS retrieval_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type TEXT NOT NULL,
            entity_id INTEGER NOT NULL, query TEXT NOT NULL DEFAULT '',
            project TEXT NOT NULL DEFAULT 'general', created_at TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS feedback_memory (
            feedback_id INTEGER NOT NULL, entity_type TEXT NOT NULL,
            entity_id INTEGER NOT NULL, PRIMARY KEY(feedback_id,entity_type,entity_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS reflection_flags (
            id INTEGER PRIMARY KEY AUTOINCREMENT, flag_type TEXT NOT NULL,
            entity_type TEXT NOT NULL, entity_id INTEGER NOT NULL,
            detail TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
            created_at TEXT NOT NULL, UNIQUE(flag_type,entity_type,entity_id,detail))""")
        db.execute("""CREATE TABLE IF NOT EXISTS calculation_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, expression TEXT NOT NULL,
            result TEXT NOT NULL, cross_check TEXT NOT NULL, project TEXT NOT NULL DEFAULT 'general',
            created_at TEXT NOT NULL)""")


def log_retrieval(entity_type, entity_id, query, project="general"):
    _ensure()
    with _connect() as db:
        db.execute("INSERT INTO retrieval_events(entity_type,entity_id,query,project,created_at) VALUES(?,?,?,?,?)",
                   (entity_type, int(entity_id), (query or "")[:1000], project or "general", datetime.now(timezone.utc).isoformat()))


def save_calculation(result, project="general"):
    _ensure()
    import json
    with _connect() as db:
        cur = db.execute("INSERT INTO calculation_log(expression,result,cross_check,project,created_at) VALUES(?,?,?,?,?)",
                         (result["expression"], str(result["result"]), json.dumps(result["cross_check"]),
                          project or "general", datetime.now(timezone.utc).isoformat()))
        return cur.lastrowid


def _tokens(value):
    return set(re.findall(r"[a-z0-9]{3,}", (value or "").lower()))


def _similarity(a, b):
    aa, bb = _tokens(a), _tokens(b)
    return len(aa & bb) / max(1, len(aa | bb))


def run_reflection(stale_days=365, duplicate_threshold=0.82):
    """Generate idempotent audit flags and return a compact reflection report."""
    _ensure()
    now = datetime.now(timezone.utc)
    report = {"feedback_patterns": [], "memory_usage": [], "duplicate_candidates": [],
              "contradiction_candidates": [], "stale_evidence": [], "open_flags": 0}
    with _connect() as db:
        feedback = [dict(r) for r in db.execute("SELECT * FROM feedback ORDER BY id DESC LIMIT 500")]
        ratings = Counter(r["rating"] for r in feedback)
        corrections = [r for r in feedback if r["rating"] in ("negative", "correction") or r.get("note")]
        if feedback:
            report["feedback_patterns"].append({"type": "feedback_summary", "total": len(feedback),
                                                "ratings": dict(ratings), "correction_examples": [
                                                    {"question": x["question"][:180], "note": x["note"][:300]}
                                                    for x in corrections[:8]]})
            stop = {"the","and","for","with","that","this","from","have","has","was","were","are","you","your","not","but","what","when","where","how","should","could","would","please","jarvis","answer","response"}
            correction_terms = Counter(token for row in corrections for token in _tokens((row.get("note","") + " " + row.get("question",""))) if token not in stop)
            if correction_terms:
                report["feedback_patterns"].append({"type":"recurring_correction_topics",
                                                    "top_terms":[{"term":t,"mentions":n} for t,n in correction_terms.most_common(12)]})
            report["feedback_patterns"].append({"type":"success_failure_comparison",
                                                "positive_feedback": ratings.get("positive",0),
                                                "negative_or_correction_feedback": ratings.get("negative",0)+ratings.get("correction",0),
                                                "positive_examples":[r["question"][:180] for r in feedback if r["rating"]=="positive"][:5],
                                                "correction_examples":[r["question"][:180] for r in corrections[:5]],
                                                "interpretation":"Descriptive comparison only; feedback volume and wording do not establish causation."})
        memories = [dict(r) for r in db.execute("SELECT * FROM memories WHERE status='approved' ORDER BY id")]
        usage = {r["entity_id"]: r["hits"] for r in db.execute(
            "SELECT entity_id,COUNT(*) AS hits FROM retrieval_events WHERE entity_type='memory' GROUP BY entity_id")}
        utility = {r["entity_id"]: dict(r) for r in db.execute(
            "SELECT fm.entity_id,COUNT(*) AS linked_feedback,"
            "SUM(CASE WHEN f.rating='positive' THEN 1 ELSE 0 END) AS positive,"
            "SUM(CASE WHEN f.rating IN ('negative','correction') THEN 1 ELSE 0 END) AS corrective "
            "FROM feedback_memory fm JOIN feedback f ON f.id=fm.feedback_id "
            "WHERE fm.entity_type='memory' GROUP BY fm.entity_id")}
        for m in memories:
            signal = utility.get(m["id"], {})
            report["memory_usage"].append({"id": m["id"], "category": m["category"],
                                           "retrievals": usage.get(m["id"], 0),
                                           "linked_feedback": signal.get("linked_feedback", 0),
                                           "positive_feedback": signal.get("positive", 0),
                                           "negative_or_correction": signal.get("corrective", 0),
                                           "content": m["content"][:240]})
        for i, a in enumerate(memories):
            for b in memories[i+1:]:
                score = _similarity(a["content"], b["content"])
                if score >= duplicate_threshold:
                    item = {"memory_ids": [a["id"], b["id"]], "similarity": round(score, 3),
                            "note": "Possible duplicate; compare scope before merging."}
                    report["duplicate_candidates"].append(item)
                    db.execute("INSERT OR IGNORE INTO reflection_flags(flag_type,entity_type,entity_id,detail,created_at) VALUES(?,?,?,?,?)",
                               ("possible_duplicate", "memory", a["id"], str(item), now.isoformat()))
                negations = ("not ", "never ", "no ", "cannot ", "can't ", "doesn't ", "isn't ")
                opposite = any(x in a["content"].lower() for x in negations) != any(x in b["content"].lower() for x in negations)
                if score >= 0.55 and opposite:
                    item = {"memory_ids": [a["id"], b["id"]], "similarity": round(score, 3),
                            "note": "Possible contradiction; human review required."}
                    report["contradiction_candidates"].append(item)
                    db.execute("INSERT OR IGNORE INTO reflection_flags(flag_type,entity_type,entity_id,detail,created_at) VALUES(?,?,?,?,?)",
                               ("possible_contradiction", "memory", a["id"], str(item), now.isoformat()))
        cutoff = now - timedelta(days=stale_days)
        evidence = [dict(r) for r in db.execute("SELECT id,title,created_at,source_urls FROM evidence WHERE status='verified'")]
        for e in evidence:
            try:
                created = datetime.fromisoformat(e["created_at"].replace("Z", "+00:00"))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                if created < cutoff:
                    report["stale_evidence"].append({"id": e["id"], "title": e["title"],
                                                     "created_at": e["created_at"], "source_urls": e["source_urls"],
                                                     "note": "Old record: re-check source publication/update date; age alone does not mean false."})
                    db.execute("INSERT OR IGNORE INTO reflection_flags(flag_type,entity_type,entity_id,detail,created_at) VALUES(?,?,?,?,?)",
                               ("review_age", "evidence", e["id"], "Older than configured review window; verify source freshness.", now.isoformat()))
            except (ValueError, TypeError):
                continue
        report["open_flags"] = db.execute("SELECT COUNT(*) FROM reflection_flags WHERE status='open'").fetchone()[0]
    return report


def list_flags(limit=100):
    _ensure()
    with _connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM reflection_flags WHERE status='open' ORDER BY id DESC LIMIT ?", (limit,))]


def resolve_flag(flag_id, status="reviewed"):
    if status not in ("reviewed", "dismissed", "actioned"):
        raise ValueError("Invalid flag status.")
    _ensure()
    with _connect() as db:
        db.execute("UPDATE reflection_flags SET status=? WHERE id=?", (status, int(flag_id)))


def project_usage():
    _ensure()
    with _connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT project,COUNT(*) AS retrievals FROM retrieval_events GROUP BY project ORDER BY retrievals DESC")]
