# JARVIS

A cloud-hosted personal AI assistant built with Python, Streamlit, and the OpenAI API.

## Current v0.1 features

- Streamlit dashboard with JARVIS-inspired styling
- Text chat using the OpenAI Responses API
- Voice recording through Streamlit
- Speech transcription using the OpenAI audio transcription API
- Conversation history during the current browser session

## Deploy on Streamlit Community Cloud

1. Open https://share.streamlit.io/
2. Select this repository: `Roshan-Singh06/AeroMind`
3. Select branch: `jarvis-development`
4. Set the app's main file path to: `jarvis/app.py`
5. Add the following under App settings → Secrets:

```toml
OPENAI_API_KEY = "your-api-key"
OPENAI_MODEL = "gpt-4.1-mini"
```

6. Save and deploy.

The API key must be stored in Streamlit Secrets, never committed to GitHub.

## Run locally

From the repository root:

```bash
pip install -r requirements.txt
streamlit run jarvis/app.py
```

## Current limitations

- Conversation history is session-only and resets when the session is cleared or expires.
- Voice input requires microphone permission and a supported browser.
- Voice output, persistent memory, web search, reminders, document Q&A, and integrations are planned for later milestones.
- This cloud app cannot directly control the user's personal computer. That requires a separately installed local agent.

## Roadmap

1. Foundation: chat, voice transcription, cloud deployment
2. Voice output and improved audio interaction
3. Persistent memory and personal profile
4. Web search, reminders, notes, and document tools
5. Optional local computer agent with explicit action approval
6. Vision and engineering assistant capabilities
