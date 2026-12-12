"""Gemini-powered web research using Google Search grounding.

Requires GEMINI_API_KEYS (or GEMINI_API_KEY) in Streamlit Secrets.
The legacy Custom Search JSON API is intentionally not used: new access is
not generally available to newly created projects.
"""
from google import genai
from google.genai import types
import streamlit as st


def _secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


def _keys(value):
    if not value:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(part).strip() for part in value if str(part).strip()]
    return []


def grounded_research(query: str) -> dict:
    """Return Gemini's Google-Search-grounded answer, source URLs and suggestions."""
    keys = _keys(_secret("GEMINI_API_KEYS")) or _keys(_secret("GEMINI_API_KEY"))
    if not keys:
        raise RuntimeError(
            "Add GEMINI_API_KEYS = [\"your-key\"] to Streamlit Secrets before using web research."
        )

    model = str(_secret("GEMINI_SEARCH_MODEL", "gemini-2.5-flash"))
    failures = []
    for slot, key in enumerate(keys, start=1):
        try:
            client = genai.Client(api_key=key)
            response = client.models.generate_content(
                model=model,
                contents=(
                    "You are L.E.A., an evidence-conscious engineering research assistant. "
                    "Research the user's request using Google Search. Prefer primary sources, "
                    "official documentation, standards bodies, and peer-reviewed research. "
                    "Distinguish verified findings from interpretation, include dates where "
                    "relevant, identify uncertainty or conflicting evidence, and do not invent "
                    "citations.\n\nResearch request: " + query
                ),
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.2,
                ),
            )
            candidate = response.candidates[0] if response.candidates else None
            metadata = getattr(candidate, "grounding_metadata", None) if candidate else None
            chunks = getattr(metadata, "grounding_chunks", None) or []
            sources = []
            seen = set()
            for chunk in chunks:
                web = getattr(chunk, "web", None)
                uri = getattr(web, "uri", "") if web else ""
                title = getattr(web, "title", "") if web else ""
                if uri.startswith("http") and uri not in seen:
                    seen.add(uri)
                    sources.append({"title": title or uri, "url": uri})
            suggestions = list(getattr(metadata, "web_search_queries", None) or []) if metadata else []
            answer = (getattr(response, "text", None) or "").strip()
            if not answer:
                raise RuntimeError("Gemini returned an empty research response.")
            return {
                "answer": answer,
                "sources": sources,
                "suggestions": suggestions,
                "model": model,
                "key_slot": slot,
            }
        except Exception as exc:
            status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            failures.append(f"key slot {slot}: {type(exc).__name__} ({status or 'request failed'})")
            # Try the next configured key for quota, authentication and transient errors.
            continue

    raise RuntimeError("All Gemini research keys failed. Check key validity, API access, quota and billing. " + "; ".join(failures))
