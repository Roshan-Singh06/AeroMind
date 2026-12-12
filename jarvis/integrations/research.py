"""Gemini Google Search-grounded research adapter for LEA."""
from __future__ import annotations
import streamlit as st

def _secret(name: str, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default

def _keys(value):
    if not value:
        return []
    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()]
    if isinstance(value, (list, tuple)):
        return [str(x).strip() for x in value if str(x).strip()]
    return []

def google_search_configured() -> bool:
    return bool(_keys(_secret("GEMINI_API_KEYS")) or _keys(_secret("GEMINI_API_KEY")))

def grounded_search(query: str, limit: int = 8) -> dict:
    """Search the public web with Gemini and return its answer and grounding URLs."""
    query = (query or "").strip()
    if not query:
        raise ValueError("Enter a research question first.")
    keys = _keys(_secret("GEMINI_API_KEYS")) or _keys(_secret("GEMINI_API_KEY"))
    if not keys:
        raise RuntimeError("Add GEMINI_API_KEYS (or GEMINI_API_KEY) in Streamlit App settings → Secrets.")
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("google-genai is not installed yet. Wait for Streamlit Cloud to install requirements.txt.") from exc

    model = str(_secret("GEMINI_GROUNDING_MODEL", _secret("GEMINI_MODEL", "gemini-2.5-flash")))
    prompt = (
        "You are LEA, a rigorous engineering research assistant. Search the public web. "
        "Prioritize primary sources, official documentation, standards bodies, peer-reviewed papers, "
        "universities, government labs and manufacturer documentation. Distinguish measured results "
        "from theory and marketing claims. State publication dates and uncertainty. Never invent titles, "
        "authors, standards, measurements or URLs. Identify conflicts and evidence gaps. "
        "Give a structured synthesis with source references. User question: " + query
    )
    failures = []
    for slot, key in enumerate(keys, start=1):
        client = None
        try:
            client = genai.Client(api_key=key)
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.2,
                ),
            )
            answer = (getattr(response, "text", None) or "").strip()
            if not answer:
                raise RuntimeError("Gemini returned an empty grounded response.")
            candidates = getattr(response, "candidates", None) or []
            metadata = getattr(candidates[0], "grounding_metadata", None) if candidates else None
            chunks = getattr(metadata, "grounding_chunks", None) or []
            sources, seen = [], set()
            for chunk in chunks:
                web = getattr(chunk, "web", None)
                uri = getattr(web, "uri", None) if web else None
                title = getattr(web, "title", None) if web else None
                if uri and uri.startswith("https://") and uri not in seen:
                    seen.add(uri)
                    sources.append({"title": title or uri, "url": uri})
                if len(sources) >= max(1, min(int(limit), 20)):
                    break
            entry = getattr(metadata, "search_entry_point", None) if metadata else None
            suggestions = getattr(entry, "rendered_content", "") if entry else ""
            return {
                "answer": answer,
                "sources": sources,
                "search_suggestions_html": suggestions or "",
                "provider": f"Google Search grounding · {model} · key slot {slot}",
                "grounded": bool(sources),
            }
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            msg = str(exc).lower()
            retryable = status in (401, 403, 408, 429, 500, 502, 503, 504) or any(
                x in msg for x in ("quota", "rate limit", "resource_exhausted", "unauthenticated",
                                   "permission_denied", "temporarily unavailable", "deadline")
            )
            failures.append(f"key slot {slot}: {type(exc).__name__}: {str(exc)[:160]}")
            if not retryable:
                break
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
    raise RuntimeError("Google Search grounding failed. Check Gemini API access, model, quota and billing. " + " | ".join(failures))

def search_web(query: str, limit: int = 5) -> list[dict]:
    """Compatibility adapter for older callers expecting a list of results."""
    result = grounded_search(query, limit=limit)
    rows = [{"title": "LEA research synthesis", "url": "", "snippet": result["answer"], "kind": "summary"}]
    rows.extend([{"title": x["title"], "url": x["url"], "snippet": "Source returned by Gemini grounding."} for x in result["sources"]])
    return rows
