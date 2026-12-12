import streamlit as st
from openai import OpenAI

SYSTEM_PROMPT = """
You are JARVIS, a capable personal AI assistant.
Be clear, calm, precise, and practical.
Help with everyday tasks, programming, mechanical engineering,
aerospace, research, planning, and learning.
Never claim you performed an action unless a connected tool
actually performed it. Ask for confirmation before consequential
actions. Be transparent about uncertainty and limitations.
"""

def get_secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default

def get_client():
    api_key = get_secret("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Add it under Streamlit "
            "Cloud → App settings → Secrets."
        )
    return OpenAI(api_key=api_key)

def ask_jarvis(messages):
    model = get_secret("OPENAI_MODEL", "gpt-4.1-mini")
    client = get_client()
    response = client.responses.create(
        model=model,
        instructions=SYSTEM_PROMPT,
        input=messages,
    )
    return response.output_text

def transcribe_audio(audio_bytes, filename="command.wav"):
    client = get_client()
    import io
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename
    result = client.audio.transcriptions.create(
        model="gpt-4o-mini-transcribe",
        file=audio_file,
    )
    return result.text
