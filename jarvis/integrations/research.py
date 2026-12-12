"""Web research adapters. Google Programmable Search is used when configured."""
import requests
import streamlit as st


def _secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


def search_web(query: str, limit: int = 5) -> list[dict]:
    api_key = _secret("GOOGLE_CSE_API_KEY")
    cx = _secret("GOOGLE_CSE_CX")
    if api_key and cx:
        response = requests.get(
            "https://www.googleapis.com/customsearch/v1",
            params={"key": api_key, "cx": cx, "q": query, "num": min(limit, 10)},
            timeout=20,
        )
        response.raise_for_status()
        return [
            {"title": item.get("title", ""), "url": item.get("link", ""),
             "snippet": item.get("snippet", "")}
            for item in response.json().get("items", [])
        ]

    # Optional no-key fallback. Install ddgs to enable it.
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            return [
                {"title": item.get("title", ""), "url": item.get("href", ""),
                 "snippet": item.get("body", "")}
                for item in ddgs.text(query, max_results=limit)
            ]
    except ImportError:
        raise RuntimeError(
            "Configure GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX, or install the optional ddgs package."
        )
