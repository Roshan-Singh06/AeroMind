"""LEA web research: free web retrieval by default, optional Gemini Search grounding."""
from __future__ import annotations
import re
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

def google_cse_id() -> str:
    value = str(_secret("GOOGLE_CSE_CX", "")).strip()
    return value if re.fullmatch(r"[A-Za-z0-9_-]{8,80}", value) else ""

def _free_web_results(query: str, limit: int) -> list[dict]:
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            raw = list(ddgs.text(query, max_results=max(1, min(limit, 10))))
    except ImportError as exc:
        raise RuntimeError("Free web search dependency is missing. Check that ddgs is in requirements.txt.") from exc
    except Exception as exc:
        raise RuntimeError(f"Free web search failed: {type(exc).__name__}: {exc}") from exc

    results, seen = [], set()
    for item in raw:
        url = item.get("href") or item.get("url") or ""
        if not url.startswith("http") or url in seen:
            continue
        seen.add(url)
        results.append({
            "title": item.get("title") or url,
            "url": url,
            "snippet": item.get("body") or item.get("snippet") or "",
        })
    return results

def _gemini_search_grounding(query: str, limit: int) -> dict:
    """Optional API grounding. Requires a billing-enabled project for supported models."""
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("Install google-genai from requirements.txt before enabling API Search grounding.") from exc
    keys = _keys(_secret("GEMINI_API_KEYS")) or _keys(_secret("GEMINI_API_KEY"))
    if not keys:
        raise RuntimeError("Add GEMINI_API_KEYS to Streamlit Secrets.")
    model = str(_secret("GEMINI_GROUNDING_MODEL", _secret("GEMINI_MODEL", "gemini-2.5-flash")))
    prompt = (
        "You are LEA, a careful engineering research assistant. Search the public web. "
        "Prioritize primary sources, official documentation, standards bodies, peer-reviewed papers, "
        "universities, government labs and manufacturer documentation. Distinguish measured results "
        "from theory and marketing claims. State dates and uncertainty. Never invent sources or data. "
        "Identify conflicts and evidence gaps. Give a structured synthesis. Question: " + query
    )
    failures = []
    for slot, key in enumerate(keys, start=1):
        client = None
        try:
            client = genai.Client(api_key=key)
            response = client.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())], temperature=0.2
                ),
            )
            answer = (getattr(response, "text", None) or "").strip()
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
                    sources.append({"title": title or uri, "url": uri, "snippet": ""})
                if len(sources) >= max(1, min(int(limit), 20)):
                    break
            entry = getattr(metadata, "search_entry_point", None) if metadata else None
            suggestions = getattr(entry, "rendered_content", "") if entry else ""
            if not answer:
                raise RuntimeError("Gemini returned an empty answer.")
            return {"answer": answer, "sources": sources, "search_suggestions_html": suggestions or "",
                    "provider": f"Gemini Google Search grounding · {model} · key slot {slot}",
                    "grounded": bool(sources), "mode": "google_search_grounding"}
        except Exception as exc:
            failures.append(f"key slot {slot}: {type(exc).__name__}: {str(exc)[:160]}")
            status = getattr(exc, "status_code", None)
            msg = str(exc).lower()
            retryable = status in (401, 403, 408, 429, 500, 502, 503, 504) or any(
                marker in msg for marker in ("quota", "rate limit", "resource_exhausted", "temporarily unavailable")
            )
            if not retryable:
                break
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
    raise RuntimeError("Google Search grounding failed. Check billing, API access, model and quota. " + " | ".join(failures))

def research_web(query: str, limit: int = 8) -> dict:
    """Search and synthesize. Paid Google grounding is strictly opt-in."""
    query = (query or "").strip()
    if not query:
        raise ValueError("Enter a research question first.")
    enabled = str(_secret("ENABLE_GEMINI_SEARCH_GROUNDING", "false")).strip().lower() in ("1", "true", "yes", "on")
    if enabled:
        return _gemini_search_grounding(query, limit)

    sources = _free_web_results(query, limit)
    if not sources:
        raise RuntimeError("The web search provider returned no usable results. Try a more specific query.")
    source_context = "\n\n".join(
        f"TITLE: {item['title']}\nURL: {item['url']}\nSNIPPET: {item['snippet']}"
        for item in sources
    )
    prompt = (
        "Research question: " + query + "\n\n"
        "Use only the search-result information below as retrieved evidence. Synthesize carefully. "
        "Do not pretend snippets are full papers, do not invent details missing from them, and identify "
        "what must be checked in the original sources. Distinguish source-supported statements from "
        "inference. Cite sources by their exact URLs.\n\n" + source_context
    )
    from core.provider_router import generate_reply
    answer, provider = generate_reply(
        [{"role": "user", "content": prompt}],
        "You are LEA, a rigorous engineering research analyst. Be candid about evidence limits, "
        "prefer primary technical sources, and never fabricate facts or citations."
    )
    return {
        "answer": answer,
        "sources": sources,
        "search_suggestions_html": "",
        "provider": f"Free web retrieval + {provider}",
        "grounded": False,
        "mode": "free_web_retrieval",
    }

def search_web(query: str, limit: int = 5) -> list[dict]:
    result = research_web(query, limit)
    rows = [{"title": "LEA research synthesis", "url": "", "snippet": result["answer"], "kind": "summary"}]
    rows.extend(result["sources"])
    return rows
