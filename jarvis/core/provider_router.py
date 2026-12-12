"""Multi-provider AI routing with key rotation and failure-aware fallback.

Configure secrets in Streamlit Cloud. Never store API keys in source control.
Supported OpenAI-compatible endpoints: OpenAI, Gemini, Groq and OpenRouter.
"""
from dataclasses import dataclass
from typing import Any
import streamlit as st
from openai import OpenAI, APIConnectionError, APITimeoutError


@dataclass
class Provider:
    name: str
    base_url: str | None
    keys: list[str]
    model: str


def _secret(name: str, default: Any = None) -> Any:
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


def _as_keys(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(part).strip() for part in value if str(part).strip()]
    return []


def configured_providers() -> list[Provider]:
    configs = [
        ("OpenAI", None, "OPENAI_API_KEYS", "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-4.1-mini"),
        ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEYS", "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-2.5-flash"),
        ("Groq", "https://api.groq.com/openai/v1", "GROQ_API_KEYS", "GROQ_API_KEY", "GROQ_MODEL", "llama-3.3-70b-versatile"),
        ("OpenRouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEYS", "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "openai/gpt-4.1-mini"),
    ]
    providers = []
    for name, base_url, list_key, single_key, model_key, default_model in configs:
        keys = _as_keys(_secret(list_key)) or _as_keys(_secret(single_key))
        if keys:
            providers.append(Provider(name, base_url, keys, str(_secret(model_key, default_model))))
    return providers


def _is_retriable(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    code = getattr(getattr(exc, "body", None), "code", None)
    # Rotate on exhausted/rate-limited keys and transient provider failures.
    return status in (401, 402, 403, 408, 429, 500, 502, 503, 504) or isinstance(
        exc, (TimeoutError, ConnectionError, APIConnectionError, APITimeoutError)
    ) or code in ("insufficient_quota", "rate_limit_exceeded")


def generate_reply(messages: list[dict], system_prompt: str) -> tuple[str, str]:
    providers = configured_providers()
    if not providers:
        raise RuntimeError(
            "No AI provider is configured. Add OPENAI_API_KEY or one of "
            "GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY to Streamlit Secrets."
        )

    failures = []
    for provider in providers:
        for index, key in enumerate(provider.keys):
            try:
                client = OpenAI(
                    api_key=key,
                    base_url=provider.base_url,
                    timeout=18.0,
                    max_retries=0,
                )
                response = client.chat.completions.create(
                    model=provider.model,
                    messages=[{"role": "system", "content": system_prompt}, *messages],
                    temperature=0.35,
                )
                content = response.choices[0].message.content or ""
                if not content.strip():
                    raise RuntimeError("Provider returned an empty response.")
                return content.strip(), f"{provider.name} · key slot {index + 1}"
            except Exception as exc:
                if not _is_retriable(exc):
                    raise RuntimeError(f"{provider.name} rejected the request: {exc}") from exc
                failures.append(f"{provider.name} key {index + 1}: {type(exc).__name__}")
                continue

    raise RuntimeError(
        "All configured AI keys/providers failed. Check quotas, billing, model access "
        "and provider status. Attempts: " + "; ".join(failures)
    )
