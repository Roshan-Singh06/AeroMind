# LEA — Learning & Engineering Assistant

LEA is an extensible Streamlit assistant intended to become an engineering-focused personal agent. It is deployed separately from the existing LEA UAV dashboard.

## Current development features

- Streamlit command dashboard with text chat, voice transcription, and optional speech output.
- Multi-provider, OpenAI-compatible model routing with key rotation and provider fallback (OpenAI, Gemini, Groq, OpenRouter).
- Optional Google Programmable Search Engine integration; optional DuckDuckGo search fallback.
- Evidence-aware learning ledger for uploaded TXT, Markdown, PDF, DOCX, CSV and web research sources.
- Human-reviewed verification queue: only explicitly approved evidence enters factual retrieval; pending and rejected claims remain excluded.
- Long-term user-memory candidates generated from feedback, with explicit approval/rejection before future retrieval.
- Critical-thinking behavior: checks assumptions, units, constraints, alternatives, uncertainty and conflicting sources; optional second-pass critique for engineering answers.
- Explicit user corrections and answer feedback are recorded as reviewable memory candidates.
- Reflection Engine: summarizes recurring correction topics, compares positive vs corrective feedback, links answer ratings to the exact retrieved memories, and tracks retrieval/feedback signals for memory usefulness.
- Knowledge audits: surfaces possible duplicate or contradictory memories and ageing evidence for human review; it never assumes similarity proves truth or age proves a source is false.
- Human-controlled memory archiving: approved memories can be archived with a reason and audit record; they are not hard-deleted automatically.
- Project knowledge spaces: separate approved retrieval for LEA, Flow Morph, airfoil research, CAD, and custom project spaces, while retaining general knowledge.
- Engineering calculation workbench: evaluates restricted arithmetic expressions and cross-checks supported calculations using Python floats and Decimal arithmetic. It does not perform dimensional analysis or certify designs.
- Automated unit tests cover safe calculation, rejection of arbitrary code, project-scoped retrieval, and feedback-to-memory utility tracking.
- GitHub repository browser, branch creation, file commits, and draft pull requests through a fine-grained personal access token.
- Modular integration layout for future local CAD and desktop automation.

## Streamlit Cloud deployment

- Repository: `Roshan-Singh06/LEA`
- Branch: `lea-development`
- Main file: `lea/app.py`

Add secrets in **App settings → Secrets**. Configure only providers you actually use:

```toml
OPENAI_API_KEYS = ["key_one", "key_two"]
OPENAI_MODEL = "gpt-4.1-mini"

GEMINI_API_KEYS = ["google_ai_studio_key"]
GEMINI_MODEL = "gemini-2.5-flash"
GROQ_API_KEYS = ["groq_key"]
GROQ_MODEL = "llama-3.3-70b-versatile"
OPENROUTER_API_KEYS = ["openrouter_key"]
OPENROUTER_MODEL = "openai/gpt-4.1-mini"

GOOGLE_CSE_API_KEY = "google_custom_search_key"
GOOGLE_CSE_CX = "programmable_search_engine_id"

GITHUB_TOKEN = "fine_grained_github_token"
GITHUB_REPO = "owner/repository"
GITHUB_BRANCH = "lea-development"

# Optional SolidWorks bridge (local Streamlit or protected HTTPS endpoint)
CAD_AGENT_URL = "http://127.0.0.1:8765"
CAD_AGENT_TOKEN = "same-long-random-token-as-Windows-agent"
```

The router attempts configured keys in order and then moves to the next provider after rate-limit, quota, authentication, or transient server failures. Provider models, quotas, and billing differ. Use keys you own and are authorized to use. Voice transcription and speech output currently use an OpenAI key.

## Web research configuration

LEA's default research path uses the `ddgs` package for free web-result retrieval and the configured AI provider (Gemini, OpenAI, Groq or OpenRouter) to synthesize the returned snippets. It does not automatically treat snippets as verified facts; sources are saved to the pending Learning Vault queue for human review.

To embed the Google Programmable Search Engine you created, add its Search Engine ID to Streamlit Cloud → App settings → Secrets:

```toml
GOOGLE_CSE_CX = "your_search_engine_id"
```

The embedded Google search box uses the Search Engine ID only; it does not require the discontinued/new-customer-restricted Custom Search JSON API. It uses the site patterns and web-search scope configured in the Programmable Search Engine control panel.

Optional Gemini API Google Search grounding is disabled by default because API grounding is not generally available on the no-billing free tier for newer models and may incur charges on eligible paid projects. Only enable it deliberately after checking Google's current pricing and billing settings:

```toml
ENABLE_GEMINI_SEARCH_GROUNDING = true
GEMINI_GROUNDING_MODEL = "your-enabled-grounding-model"
```

Do not enable that flag if you want to remain on the no-billing free API tier. Google AI Studio's interactive grounding preview and API grounding access are not identical entitlements.

## Local development

```bash
pip install -r requirements.txt
streamlit run lea/app.py
```

## SolidWorks automation

A Windows-side SolidWorks COM/API agent now exists under `lea/cad_agent`. The first prototype creates a confirmed rectangular sketch-and-extrude part and saves it to `Documents/LEA_CAD_OUTPUT`. Install its Windows-only dependency and run it as described in `lea/cad_agent/README.md`. The agent binds to loopback, uses a bearer token, validates dimensions and filenames, and requires explicit confirmation. The Streamlit CAD panel can reach it directly only when Streamlit runs on the same PC; Streamlit Cloud cannot reach a user's localhost. Remote use requires a separately secured HTTPS tunnel or outbound agent. This is not yet a full arbitrary-part/assembly/drawing automation system.

## Learning and memory

LEA uses an evidence-aware learning ledger. Uploaded files and web snippets enter a pending queue; a human must inspect the underlying source and explicitly approve them before they become retrievable evidence. Feedback and corrections create memory candidates, not facts; personal context is used only after explicit approval. Engineering questions can run a second model review pass to critique the first draft for mistakes, missing assumptions, and unsupported claims. This improves context over time without changing the underlying model weights. It is continual memory refinement, not autonomous model retraining. Streamlit Cloud local storage may be ephemeral; configure a persistent database or object store before relying on long-term memory. For important technical claims, verify primary documentation or standards and corroborate independently. The UI review is a human trust decision, not mathematical proof that a source is true.

## Reflection Engine and engineering workbench

Open the **Reflection** tab and run an audit to review feedback patterns, memory retrieval counts, linked positive/corrective ratings, possible duplicate/contradictory memories, and old evidence records. The similarity and contradiction checks are heuristic candidate generators—not semantic proof. An old evidence record is flagged for source-date review; it is not automatically invalidated. Archiving requires selecting an approved memory, entering a reason, and confirming the action. The SQLite record and archive audit remain stored.

Select an active project in the sidebar or enter a custom project name. New uploads, research snippets, and feedback-derived memory candidates are tagged to that project. Retrieval combines the selected project with general knowledge; it does not mix unrelated project spaces. Existing records without a project assignment remain in general until manually assigned.

The calculation workbench accepts arithmetic expressions and selected math functions only; it does not execute arbitrary Python. Decimal cross-checks are available for supported arithmetic. Trigonometric and other transcendental functions do not receive an independent Decimal check. Users must still validate units, dimensions, equations, assumptions, boundary conditions, and safety factors.

GitHub Actions compiles the LEA modules and runs the unit tests on pushes to the development branch. A successful CI run is not equivalent to a Streamlit Cloud deployment or SolidWorks integration test.

## Safety and limitations

- Never commit API keys or personal access tokens to Git.
- Use least-privilege GitHub tokens (Contents read/write and Pull requests read/write only if needed) and a dedicated development branch.
- GitHub edits and branch/PR creation require explicit confirmation; merging and destructive operations are not automated.
- Require human approval for pushes, merges, destructive actions, CAD overwrites, and external transactions.
- Web search returns source snippets and links, not a guaranteed complete or authoritative "Google database".
- This branch has not yet been deployed or end-to-end tested on Streamlit Cloud or a Windows SolidWorks machine.
