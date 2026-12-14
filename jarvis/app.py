import hashlib
import io
import os
from pathlib import Path
import streamlit.components.v1 as components
import re
import requests
import streamlit as st
from core.brain import ask_lea, transcribe_audio, synthesize_speech
from core.knowledge import add_text, count_items, search as search_knowledge
from core.learning import (add_evidence, add_candidate_memory, record_feedback, review_evidence, review_memory, pending_evidence, pending_memories, search_verified, stats as learning_stats, assign_project, project_names, approved_memories, archive_memory)
from core.reflection import run_reflection, list_flags, resolve_flag, save_calculation, project_usage
from core.engineering import calculate
from core.auto_memory import capture_interaction, archive_stats, review_candidates, mark_review_candidate
from integrations.research import research_web, google_search_configured, google_cse_id
from integrations.world_intelligence import render_world_dashboard
from integrations.github_api import configured_repo, list_files, read_file, write_file, create_branch, create_pull_request

voice_wake_component = components.declare_component(
    "lea_voice_wake", path=str(Path(__file__).parent / "components" / "voice_wake")
)

st.set_page_config(page_title="LEA | Engineering AI", page_icon="🤖", layout="wide")
st.markdown("""
<style>
.stApp{background:radial-gradient(ellipse at 50% 0%,#142c49 0%,#081321 50%,#050b13 100%);color:#e8f4ff}
section[data-testid="stSidebar"]{background:#091525;border-right:1px solid #24506b}
h1,h2,h3{color:#7bdcff!important}
div[data-testid="stChatMessage"]{background:rgba(18,43,67,.58);border:1px solid rgba(92,190,255,.14);border-radius:14px}
div.stButton>button{border:1px solid #299fd1;border-radius:10px;background:#102b43;color:#eaf8ff}
.lea-status{color:#5de0ae;letter-spacing:2px;font-size:.78rem;font-weight:600}

.muted{color:#91a9bf}
.block-container{max-width:1500px;padding-top:1.1rem;padding-bottom:3rem}
.pulse-hero{position:relative;overflow:hidden;padding:30px 34px;margin:4px 0 24px;border:1px solid rgba(91,205,255,.25);border-radius:20px;background:radial-gradient(circle at 82% 25%,rgba(20,126,164,.24),transparent 34%),linear-gradient(115deg,rgba(8,25,43,.98),rgba(10,43,62,.78));box-shadow:0 16px 55px rgba(0,0,0,.22)}
.pulse-kicker,.pulse-section-label{font-size:.72rem;letter-spacing:2.6px;color:#63d8e8;font-weight:700}
.pulse-title{font-size:clamp(2.3rem,5vw,4.2rem);line-height:1.05;font-weight:800;letter-spacing:5px;color:#e9f8ff;margin-top:8px}
.pulse-title span{color:#63dfc0}
.pulse-sub{font-size:1rem;color:#9dbbce;margin-top:8px}
.pulse-status{font-size:.68rem;letter-spacing:1.7px;color:#69e3c2;margin-top:18px}
.pulse-status i{display:inline-block;width:7px;height:7px;border-radius:50%;background:#65e5bf;box-shadow:0 0 12px #65e5bf;margin-right:8px}
.pulse-clock{padding:14px 16px;border:1px solid rgba(103,190,224,.18);border-radius:13px;background:rgba(9,30,48,.72);min-height:92px}
.pulse-clock div{font-size:.66rem;letter-spacing:2px;color:#76b9d1;font-weight:700}
.pulse-clock strong{display:block;font-size:1.65rem;letter-spacing:1px;color:#e5f8ff;margin:3px 0}
.pulse-clock small{color:#87a9bd}
.pulse-section-label{margin:30px 0 14px;padding-bottom:9px;border-bottom:1px solid rgba(92,190,255,.18)}
.pulse-info{display:flex;align-items:center;gap:15px;padding:13px 15px;margin:9px 0;border:1px solid rgba(103,190,224,.16);border-radius:12px;background:rgba(10,33,51,.7)}
.pulse-info b{font-size:1.65rem;color:#65dfc2;min-width:40px}
.pulse-info span{font-size:.72rem;letter-spacing:1.5px;color:#a7c5d7}
.pulse-story{padding:13px 16px;margin:8px 0;border-left:2px solid #43cbb8;border-radius:0 10px 10px 0;background:rgba(10,32,49,.74)}
.pulse-story-meta{font-size:.65rem;letter-spacing:1.1px;color:#71b8ce;text-transform:uppercase;margin-bottom:6px}
.pulse-story a{font-size:.96rem;font-weight:600;color:#e1f4ff!important;text-decoration:none!important}
.pulse-story a:hover{color:#66e2c5!important}
.pulse-footnote{margin-top:28px;padding:14px;text-align:center;border-top:1px solid rgba(92,190,255,.15);font-size:.65rem;letter-spacing:1.4px;color:#7394a9}
</style>
""", unsafe_allow_html=True)

for key, default in {
    "messages": [], "last_audio_hash": None, "last_voice_event_id": None, "loaded_github_file": "",
    "github_editor": "", "speak_replies": False, "github_branch_override": "", "lea_project": "general",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

with st.sidebar:
    st.markdown("# 🤖 L.E.A.")
    st.markdown('<div class="lea-status">● ENGINEERING SYSTEM</div>', unsafe_allow_html=True)
    st.caption("LEA · LEA development branch")
    project_options = list(dict.fromkeys(["general", "lea", "flow morph", "airfoil research", "cad", "solidworks", "other"] + project_names()))
    selected_project = st.selectbox("Active project space", project_options, index=project_options.index(st.session_state.lea_project) if st.session_state.lea_project in project_options else 0, key="project_select", help="Project-specific approved knowledge is retrieved alongside general knowledge.")
    custom_project = st.text_input("Or create/use a project space", placeholder="e.g. hydraulic press")
    if custom_project.strip():
        candidate_project = custom_project.strip().lower()
        if re.fullmatch(r"[a-z0-9][a-z0-9 _-]{0,39}", candidate_project):
            st.session_state.lea_project = candidate_project
        else:
            st.warning("Project names must start with a letter or number and use only letters, numbers, spaces, _ or - (max 40 characters).")
            st.session_state.lea_project = selected_project
    else:
        st.session_state.lea_project = selected_project
    st.divider()
    st.metric("Knowledge chunks", count_items())
    learning_status = learning_stats()
    st.metric("Verified sources", learning_status["verified_sources"])
    st.metric("Approved memories", learning_status["approved_memories"])
    st.metric("Conversation messages", len(st.session_state.messages))
    memory_status = archive_stats()
    st.metric("Encrypted archived turns", memory_status["total"])
    st.metric("Memory review candidates", memory_status["candidates"])
    if not memory_status["encryption_enabled"]:
        st.warning("Private memory is paused: add LEA_MEMORY_ENCRYPTION_KEY in Streamlit Secrets to enable encrypted conversation storage.")
    st.session_state.speak_replies = st.toggle("Voice response (OpenAI)", value=st.session_state.speak_replies)
    st.session_state.deep_critique = st.toggle("Deep critique (slower, two AI passes)", value=st.session_state.get("deep_critique", False))
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
    st.caption("Cloud app · Local CAD control requires a separately installed Windows agent.")

st.markdown("<div style='display:flex;align-items:center;justify-content:space-between;padding:5px 2px 14px'><div><span style='font-size:1.15rem;font-weight:800;letter-spacing:4px;color:#e4f7ff'>L.E.A.</span><span style='font-size:.7rem;letter-spacing:2px;color:#70b9d0;margin-left:14px'>LEARNING · ENGINEERING · AWARENESS</span></div><div style='font-size:.68rem;letter-spacing:2px;color:#5de0ae'>● SYSTEM ONLINE</div></div>", unsafe_allow_html=True)

world_tab, chat_tab, knowledge_tab, research_tab, github_tab, cad_tab, reflection_tab, system_tab = st.tabs(
    ["◎ World Pulse", "◉ Command", "▤ Learning Vault", "⌕ Web Research", "⌘ GitHub", "▧ SolidWorks", "✧ Reflection", "⚙ System"]
)

def respond(prompt):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.spinner("LEA is thinking and checking relevant knowledge..."):
        try:
            answer = ask_lea(st.session_state.messages)
            st.session_state.messages.append({"role": "assistant", "content": answer, "retrieved_items": st.session_state.get("last_retrieved_knowledge", [])})
            try:
                st.session_state["last_archive_status"] = capture_interaction(
                    prompt, answer, project=st.session_state.lea_project
                )
            except Exception as memory_error:
                st.session_state["last_archive_status"] = {"stored": False, "reason": str(memory_error)}
            return answer
        except Exception as exc:
            st.session_state.messages.pop()
            st.error(f"Request failed: {exc}")
            return None

with world_tab:
    render_world_dashboard()

with chat_tab:
    left, right = st.columns([3, 1])
    with left:
        st.subheader("Command interface")
        st.caption("Ask questions, plan engineering work, or issue a tool-assisted request.")
    with right:
        st.metric("Turns", len(st.session_state.messages) // 2)
        st.caption(st.session_state.get("last_provider", "Provider not selected yet"))
    for message_index, message in enumerate(st.session_state.messages):
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant" and message_index > 0:
                question = st.session_state.messages[message_index - 1].get("content", "")
                c1, c2 = st.columns(2)
                if c1.button("Useful — learn candidate", key=f"feedback_good_{message_index}"):
                    record_feedback(question, message["content"], "positive", retrieved_items=message.get("retrieved_items", []))
                    add_candidate_memory("interaction", "Question: " + question + "\nHelpful response: " + message["content"], project=st.session_state.lea_project)
                    st.success("Saved as a candidate. Approve it in the Learning Vault before LEA uses it.")
                if c2.button("Needs correction", key=f"feedback_bad_{message_index}"):
                    record_feedback(question, message["content"], "negative", retrieved_items=message.get("retrieved_items", []))
                    st.info("Feedback recorded. Add the correction below.")
                correction = st.text_input("What should LEA correct or remember?", key=f"correction_{message_index}")
                if st.button("Submit correction for review", key=f"submit_correction_{message_index}", disabled=not correction.strip()):
                    record_feedback(question, message["content"], "correction", correction, message.get("retrieved_items", []))
                    add_candidate_memory("correction", "Question: " + question + "\nCorrection from user: " + correction, project=st.session_state.lea_project)
                    st.success("Correction saved as a candidate. Approve it in the Learning Vault to use it in future answers.")
    prompt = st.chat_input("How may I assist you?")
    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)
        answer = respond(prompt)
        if answer:
            with st.chat_message("assistant"):
                st.markdown(answer)
            if st.session_state.speak_replies:
                try:
                    st.audio(synthesize_speech(answer), format="audio/mp3")
                except Exception as exc:
                    st.warning(f"Voice output unavailable: {exc}")
    st.divider()
    st.subheader("Hands-free voice activation")
    st.caption("Enable the microphone, then say “Hey LEA” followed by your command. Keep this browser tab open in the foreground.")
    voice_event = voice_wake_component(key="lea_voice_wake")
    if isinstance(voice_event, dict) and voice_event.get("event_id") != st.session_state.last_voice_event_id:
        st.session_state.last_voice_event_id = voice_event.get("event_id")
        if voice_event.get("type") == "wake":
            st.info("LEA is awake. I'm listening for your command.")
        elif voice_event.get("type") == "command" and voice_event.get("command", "").strip():
            spoken_command = voice_event["command"].strip()
            st.success("Recognized: " + spoken_command)
            answer = respond(spoken_command)
            if answer:
                with st.chat_message("assistant"):
                    st.markdown(answer)
                if st.session_state.speak_replies:
                    try:
                        st.audio(synthesize_speech(answer), format="audio/mp3")
                    except Exception as exc:
                        st.warning(f"Voice output unavailable: {exc}")

    st.divider()
    st.subheader("Manual voice recording")
    audio = st.audio_input("Record a command")
    if audio is not None:
        raw = audio.getvalue()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != st.session_state.last_audio_hash:
            st.session_state.last_audio_hash = digest
            try:
                spoken = transcribe_audio(raw)
                st.success(f"Recognized: {spoken}")
                if spoken.strip():
                    answer = respond(spoken.strip())
                    if answer:
                        with st.chat_message("assistant"):
                            st.markdown(answer)
                        if st.session_state.speak_replies:
                            st.audio(synthesize_speech(answer), format="audio/mp3")
            except Exception as exc:
                st.error(f"Voice processing failed: {exc}")

with knowledge_tab:
    st.subheader("Learning vault")
    st.write("Evidence is stored as pending until you review it. Only approved evidence and approved memories are supplied to LEA as trusted context.")
    uploads = st.file_uploader("Add knowledge files", type=["txt","md","pdf","docx","csv"], accept_multiple_files=True)
    if st.button("Add files to verification queue", disabled=not uploads):
        total = 0
        for file in uploads:
            data = file.getvalue()
            text = ""
            try:
                if file.name.lower().endswith(".pdf"):
                    from pypdf import PdfReader
                    reader = PdfReader(io.BytesIO(data))
                    text = "\n".join(page.extract_text() or "" for page in reader.pages)
                elif file.name.lower().endswith(".docx"):
                    from docx import Document
                    doc = Document(io.BytesIO(data))
                    text = "\n".join(p.text for p in doc.paragraphs)
                else:
                    text = data.decode("utf-8", errors="replace")
                add_evidence(file.name, text, ["uploaded:" + file.name], "user_upload", project=st.session_state.lea_project)
                total += 1
            except Exception as exc:
                st.error(f"{file.name}: {exc}")
        st.success(f"Added {total} documents to the pending evidence queue. Approve each item below before LEA can retrieve it.")
    st.divider()
    st.subheader("Evidence review queue")
    st.caption("Check the source itself, its date and publisher, and whether it supports the claim. Corroborate important engineering claims with an independent source or primary standard.")
    for item in pending_evidence():
        with st.expander("Pending: " + item["title"] + " · " + item["source_type"]):
            st.write(item["content"][:3500])
            st.caption("Source reference(s): " + item["source_urls"])
            if st.button("Assign to active project: " + st.session_state.lea_project, key="assign_evidence_" + str(item["id"])):
                assign_project("evidence", item["id"], st.session_state.lea_project)
                st.success("Project assignment saved.")
                st.rerun()
            note = st.text_input("Verification note", key="evidence_note_" + str(item["id"]))
            c1, c2 = st.columns(2)
            if c1.button("Approve as verified", key="approve_evidence_" + str(item["id"])):
                review_evidence(item["id"], True, note)
                st.success("Approved. This evidence can now be retrieved.")
                st.rerun()
            if c2.button("Reject", key="reject_evidence_" + str(item["id"])):
                review_evidence(item["id"], False, note)
                st.warning("Rejected.")
                st.rerun()

    st.divider()
    st.subheader("Memory candidates")
    st.caption("Feedback does not automatically become a fact. Review and approve personal preferences, project context, and corrections deliberately.")
    st.markdown("#### Automatically detected conversation memories")
    st.caption("LEA ranks encrypted conversations by importance and repetition. These are historical candidates, not verified facts. Promote only durable preferences, decisions or project context.")
    for turn in review_candidates():
        with st.expander(f"Importance {turn['importance']}/10 · repeated {turn['frequency']}× · {turn['project']} · {turn['created_at'][:10]}"):
            st.markdown("**Earlier request**")
            st.write(turn["prompt"])
            st.markdown("**Earlier response**")
            st.write(turn["answer"][:2500])
            promote_col, dismiss_col = st.columns(2)
            if promote_col.button("Send to memory review queue", key=f"promote_interaction_{turn['id']}"):
                memory_id = add_candidate_memory(
                    "historical_conversation",
                    "Earlier user request: " + turn["prompt"] + "\nRelevant historical response: " + turn["answer"],
                    origin="automatic_importance_triage",
                    project=turn["project"],
                )
                mark_review_candidate(turn["id"], True)
                st.success(f"Added as candidate memory #{memory_id}. Approve it below before LEA treats it as trusted user context.")
                st.rerun()
            if dismiss_col.button("Dismiss candidate", key=f"dismiss_interaction_{turn['id']}"):
                mark_review_candidate(turn["id"], False)
                st.rerun()
    for item in pending_memories():
        with st.expander("Candidate: " + item["category"] + " · #" + str(item["id"])):
            st.write(item["content"][:2500])
            if st.button("Assign to active project: " + st.session_state.lea_project, key="assign_memory_" + str(item["id"])):
                assign_project("memory", item["id"], st.session_state.lea_project)
                st.success("Project assignment saved.")
                st.rerun()
            c1, c2 = st.columns(2)
            if c1.button("Approve memory", key="approve_memory_" + str(item["id"])):
                review_memory(item["id"], True)
                st.success("Memory approved.")
                st.rerun()
            if c2.button("Reject memory", key="reject_memory_" + str(item["id"])):
                review_memory(item["id"], False)
                st.warning("Memory rejected.")
                st.rerun()

    query = st.text_input("Search verified references")
    if query:
        for item in search_verified(query, limit=8, project=st.session_state.lea_project):
            with st.expander(item["title"]):
                st.write(item["content"])
                st.caption("Sources: " + item["source_urls"])
    st.caption("This is evidence-grounded retrieval and curated memory, not automatic model-weight training. Streamlit Cloud disk may be ephemeral; configure persistent storage before depending on long-term retention.")

with research_tab:
    st.subheader("L.E.A. Web Research")
    st.write("Search the web, synthesize available evidence, inspect original sources, and send useful material to the Learning Vault for review.")
    q = st.text_area("Research question", placeholder="e.g. Compare NACA 0012 and NACA 2412 using peer-reviewed aerodynamic studies.", height=90)
    if st.button("Research the web", type="primary", disabled=not q.strip()):
        try:
            with st.spinner("Searching the web and preparing the research synthesis..."):
                st.session_state["grounded_research_result"] = research_web(q.strip(), limit=10)
            st.session_state["grounded_research_query"] = q.strip()
        except Exception as exc:
            st.error(str(exc))
    result = st.session_state.get("grounded_research_result")
    if result:
        st.caption(result.get("provider", "Web research"))
        if result.get("grounded"):
            st.success("Gemini returned Google Search grounding metadata and source links.")
        else:
            st.info("Free web retrieval mode: the synthesis is based on search-result snippets, not full-text verification.")
        st.markdown("### Research synthesis")
        st.markdown(result["answer"])
        st.markdown("### Sources")
        for index, source in enumerate(result.get("sources", []), start=1):
            st.markdown(f"{index}. [{source['title']}]({source['url']})")
        if result.get("search_suggestions_html"):
            st.caption("Google Search suggestions")
            st.components.v1.html(result["search_suggestions_html"], height=72, scrolling=False)
        if st.button("Save synthesis and source links to Learning Vault"):
            urls = [source["url"] for source in result.get("sources", [])]
            add_evidence(
                "Web research: " + st.session_state.get("grounded_research_query", "Research"),
                result["answer"] + "\\n\\nSource links:\\n" + "\\n".join(urls),
                urls,
                result.get("mode", "web_research"),
                project=st.session_state.lea_project,
            )
            st.success("Saved as pending evidence. Inspect the original sources before approving.")

    cse_id = google_cse_id()
    if cse_id:
        st.divider()
        st.markdown("### Your Google Programmable Search Engine")
        st.caption("This is your configured Google search engine. It searches the sites and web scope you selected in its control panel.")
        st.components.v1.html(
            f'<script async src="https://cse.google.com/cse.js?cx={cse_id}"></script><div class="gcse-search"></div>',
            height=650,
            scrolling=True,
        )
    else:
        st.caption("To embed your Google search engine here, add GOOGLE_CSE_CX to Streamlit Secrets. No Custom Search JSON API key is needed for the embedded search box.")
    st.caption("Free mode is the default. Paid Gemini Google Search grounding is disabled unless ENABLE_GEMINI_SEARCH_GROUNDING is explicitly set to true.")
    
with github_tab:
    st.subheader("GitHub workspace")
    repo = configured_repo()
    branch = ""
    try:
        branch = st.session_state.github_branch_override or st.secrets.get("GITHUB_BRANCH", "lea-development")
    except Exception:
        branch = "lea-development"
    if not repo:
        st.info("Configure GITHUB_TOKEN and GITHUB_REPO in Streamlit Secrets to connect a repository.")
    else:
        st.caption(f"Connected target: {repo} · branch: {branch}")
        with st.expander("Branch and pull request controls"):
            base_branch = st.text_input("Create branch from", "main")
            new_branch = st.text_input("New development branch", "lea-task")
            branch_approved = st.checkbox("I approve creating this branch.", key="approve_new_branch")
            if st.button("Create branch", disabled=not branch_approved):
                try:
                    create_branch(repo, new_branch, base_branch)
                    st.session_state.github_branch_override = new_branch
                    st.success(f"Created branch {new_branch}. Reload the file tree to work on it.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Branch creation failed: {exc}")
            st.divider()
            pr_title = st.text_input("Draft pull request title", "LEA development changes")
            pr_body = st.text_area("Pull request summary", "Review the changes before merging.")
            pr_approved = st.checkbox("I approve opening a draft pull request.", key="approve_draft_pr")
            if st.button("Open draft pull request", disabled=not pr_approved):
                try:
                    result = create_pull_request(repo, branch, base_branch, pr_title, pr_body)
                    st.success(f"Draft pull request created: {result.get('html_url', 'Pull request opened')}")
                except Exception as exc:
                    st.error(f"Pull request creation failed: {exc}")
        if st.button("Load repository file tree"):
            try:
                st.session_state["github_files"] = list_files(repo, branch)
            except Exception as exc:
                st.error(f"GitHub error: {exc}")
        files = st.session_state.get("github_files", [])
        if files:
            paths = [f["path"] for f in files]
            selected = st.selectbox("Repository file", paths)
            if st.button("Read selected file"):
                try:
                    st.session_state.github_editor = read_file(repo, selected, branch)
                    st.session_state["github_edit_area"] = st.session_state.github_editor
                    st.session_state.loaded_github_file = selected
                except Exception as exc:
                    st.error(str(exc))
            if st.session_state.loaded_github_file:
                st.caption(f"Editing: {st.session_state.loaded_github_file}")
                edited = st.text_area("File content", height=360, key="github_edit_area")
                confirm = st.checkbox(f"I approve committing this edit to {branch}.")
                if st.button("Commit file update", disabled=not confirm):
                    try:
                        result = write_file(repo, st.session_state.loaded_github_file, edited, branch, "LEA: update repository file")
                        st.success(f"Committed successfully: {result.get('commit',{}).get('html_url','GitHub commit created')}")
                        st.session_state.github_editor = edited
                    except Exception as exc:
                        st.error(f"Commit failed: {exc}")
        st.warning("Use a fine-grained GitHub token restricted to this repository. This panel commits only to the configured development branch; never point it at main for experiments.")

with cad_tab:
    st.subheader("SolidWorks automation bridge")
    st.write("Create a basic parametric part in the SolidWorks session running on your Windows PC.")
    st.warning("The local agent is a first working prototype for rectangular sketch + extrusion only. It is not yet a full CAD copilot for arbitrary parts, assemblies, drawings, or simulations.")
    st.markdown("**Connection rule:** Direct SolidWorks control requires the LEA local agent and this Streamlit app to run on the same Windows PC as SolidWorks. Streamlit Cloud cannot access your PC's localhost.")
    cad_url = str(st.secrets.get("CAD_AGENT_URL", "http://127.0.0.1:8765")).rstrip("/")
    local_host = str(st.context.headers.get("host", "")).lower()
    if "streamlit.app" in local_host:
        st.error("You are viewing LEA in Streamlit Cloud. It cannot reach the SolidWorks agent on your PC. Start LEA locally using the Windows instructions below.")
    health_col, health_text_col = st.columns([1, 3])
    if health_col.button("Test local SolidWorks connection"):
        try:
            health = requests.get(cad_url + "/health", timeout=4)
            health.raise_for_status()
            st.session_state["cad_agent_health"] = health.json()
            st.success("Local agent is reachable.")
        except Exception as exc:
            st.session_state["cad_agent_health"] = None
            st.error(f"Local agent not reachable: {exc}")
    if st.session_state.get("cad_agent_health"):
        health_text_col.success("LEA CAD agent: online")
    else:
        health_text_col.caption("Agent status: not yet checked")
    with st.form("solidworks_block_form"):
        part_name = st.text_input("Part name", "LEA_Block")
        c1, c2, c3 = st.columns(3)
        length = c1.number_input("Length (mm)", min_value=1.0, max_value=2000.0, value=80.0)
        width = c2.number_input("Width (mm)", min_value=1.0, max_value=2000.0, value=50.0)
        height = c3.number_input("Extrusion (mm)", min_value=1.0, max_value=2000.0, value=12.0)
        approved = st.checkbox("I approve creating and saving this new part on my PC.")
        create_part = st.form_submit_button("Create part in SolidWorks", disabled=not approved)
    if create_part:
        try:
            cad_url = st.secrets.get("CAD_AGENT_URL", "http://127.0.0.1:8765").rstrip("/")
            token = st.secrets.get("CAD_AGENT_TOKEN", "")
            if not token:
                st.error("Set CAD_AGENT_TOKEN in Streamlit Secrets (and LEA_CAD_TOKEN in the Windows agent).")
            elif not cad_url.startswith("https://") and "127.0.0.1" not in cad_url and "localhost" not in cad_url:
                st.error("Remote CAD agents must use HTTPS. Do not expose the local agent directly to the public internet.")
            else:
                result = requests.post(
                    cad_url + "/create-block",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"name": part_name, "length_mm": length, "width_mm": width,
                          "height_mm": height, "confirm": True},
                    timeout=90,
                )
                result.raise_for_status()
                data = result.json()
                st.success(f"SolidWorks part created: {data.get('file', 'Saved')}")
                st.json(data)
        except Exception as exc:
            st.error(f"CAD agent request failed: {exc}")
    st.markdown("**Windows setup:**")
    st.code("py -m pip install -r requirements.txt\npy -m pip install -r jarvis/cad_agent/requirements-windows.txt\n$env:LEA_CAD_TOKEN = \"your-long-random-token-at-least-24-characters\"\npy jarvis/cad_agent/solidworks_agent.py", language="powershell")
    st.caption("Run these commands from the cloned AeroMind repository folder. The agent listens only on 127.0.0.1:8765 and saves parts under Documents/LEA_CAD_OUTPUT. Keep the agent window open. In a second PowerShell window, run: streamlit run jarvis/app.py.")


with reflection_tab:
    st.subheader("Reflection Engine")
    st.write("LEA reviews feedback, memory retrieval activity, possible duplicates, possible contradictions, and ageing evidence. Findings are review candidates—not automatic truth or automatic deletion.")
    st.caption("Active project space: " + st.session_state.lea_project)
    if st.button("Run reflection audit", type="primary"):
        try:
            st.session_state["reflection_report"] = run_reflection()
            st.success("Reflection audit completed.")
        except Exception as exc:
            st.error("Reflection audit failed: " + str(exc))
    report = st.session_state.get("reflection_report")
    if report:
        a, b, d = st.columns(3)
        a.metric("Open review flags", report["open_flags"])
        b.metric("Possible duplicates", len(report["duplicate_candidates"]))
        d.metric("Possible contradictions", len(report["contradiction_candidates"]))
        st.markdown("#### Feedback patterns")
        for item in report["feedback_patterns"]:
            st.json(item)
        st.markdown("#### Memory usefulness")
        st.caption("Retrieval count measures how often a memory was returned, not whether it improved answer quality. Feedback must be interpreted alongside this signal.")
        if report["memory_usage"]:
            st.dataframe(report["memory_usage"], use_container_width=True, hide_index=True)
        else:
            st.info("No approved memories have been retrieved yet.")
        st.markdown("#### Possible duplicates")
        for item in report["duplicate_candidates"]:
            st.warning(str(item))
        st.markdown("#### Manually archive redundant memories")
        st.caption("Archiving is reversible only through a deliberate future restore workflow; the record is retained in SQLite and never hard-deleted. Check duplicate/contradiction flags before acting.")
        memory_options = approved_memories()
        if memory_options:
            labels = {f"#{m['id']} · {m['category']} · {m['project']} · {m['content'][:90]}": m["id"] for m in memory_options}
            selected_memory_label = st.selectbox("Approved memory to archive", list(labels))
            archive_reason = st.text_input("Reason for archiving", placeholder="Duplicate of memory #...")
            archive_confirm = st.checkbox("I confirm this memory should no longer be used in retrieval.")
            if st.button("Archive selected memory", disabled=not (archive_reason.strip() and archive_confirm)):
                try:
                    archive_memory(labels[selected_memory_label], archive_reason)
                    st.success("Memory archived. The audit record is retained.")
                    st.rerun()
                except Exception as exc:
                    st.error("Archive failed: " + str(exc))
        else:
            st.info("No approved memories are available to archive.")
        st.markdown("#### Possible contradictions")
        for item in report["contradiction_candidates"]:
            st.warning(str(item))
        st.markdown("#### Evidence needing freshness review")
        for item in report["stale_evidence"]:
            st.info(str(item))
    st.divider()
    st.markdown("#### Review flags")
    for flag in list_flags():
        with st.expander(f"{flag['flag_type']} · {flag['entity_type']} #{flag['entity_id']}"):
            st.write(flag["detail"])
            f1, f2, f3 = st.columns(3)
            if f1.button("Mark reviewed", key=f"flag_review_{flag['id']}"):
                resolve_flag(flag["id"], "reviewed")
                st.rerun()
            if f2.button("Dismiss", key=f"flag_dismiss_{flag['id']}"):
                resolve_flag(flag["id"], "dismissed")
                st.rerun()
            if f3.button("Mark actioned", key=f"flag_action_{flag['id']}"):
                resolve_flag(flag["id"], "actioned")
                st.rerun()
    st.divider()
    st.markdown("#### Engineering calculation workbench")
    st.write("Runs restricted arithmetic expressions in Python and compares supported arithmetic with Python's Decimal implementation.")
    expression = st.text_input("Expression", placeholder="(100000 / 17) * 1.5")
    unit_note = st.text_input("Units and assumptions (write these explicitly)", placeholder="N, MPa; assumes uniform pressure")
    if st.button("Calculate and cross-check", disabled=not expression.strip()):
        try:
            result = calculate(expression)
            st.session_state["last_calculation"] = result
            save_calculation(result, st.session_state.lea_project)
        except Exception as exc:
            st.error("Calculation error: " + str(exc))
    calc = st.session_state.get("last_calculation")
    if calc:
        st.metric("Calculated numeric result", f"{calc['result']:.12g}")
        st.write("**Expression:**", calc["expression"])
        st.write("**Independent check:**", calc["cross_check"])
        st.write("**Units / assumptions supplied:**", unit_note or "Not supplied")
        st.warning(calc["warning"] + " The tool does not infer dimensions or certify an engineering design.")
    st.divider()
    st.markdown("#### Project spaces")
    st.write("Project-specific evidence and memories are tagged when added; LEA retrieves matching project material plus general knowledge. Existing untagged records remain in general.")
    st.write("Known project spaces: " + ", ".join(project_names()))
    usage = project_usage()
    if usage:
        st.dataframe(usage, use_container_width=True, hide_index=True)

with system_tab:
    st.subheader("System status and setup")
    st.write("**Configured AI providers**")
    st.write("**Gemini API key for AI synthesis:** " + ("Configured" if google_search_configured() else "Missing"))
    st.write("**Google Search Engine ID:** " + ("Configured" if google_cse_id() else "Missing GOOGLE_CSE_CX"))
    st.write("**Google Search grounding:** " + ("Configured" if google_search_configured() else "Missing Gemini API key"))
    try:
        from core.provider_router import configured_providers
        providers = configured_providers()
        for p in providers:
            st.write(f"🟢 {p.name} · {p.model} · {len(p.keys)} key(s)")
        if not providers:
            st.warning("No AI provider keys detected.")
    except Exception as exc:
        st.error(str(exc))
    st.write("**Optional integrations**")
    st.write("• Grounded web research: GEMINI_API_KEYS (or GEMINI_API_KEY) + optional GEMINI_SEARCH_MODEL")
    st.write("• GitHub: GITHUB_TOKEN + GITHUB_REPO + GITHUB_BRANCH")
    st.write("• SolidWorks: Windows local agent prototype is in lea/cad_agent; rectangular extrusion only.")
    st.write("**Learning policy:** LEA retrieves only human-approved evidence and approved personal memories. Feedback becomes a candidate, not an automatic truth.")
    st.write("**Critical-thinking mode:** checks assumptions, units, constraints, counterexamples, uncertainty, and alternatives.")
    st.write("**Security:** keys belong in Streamlit Secrets, never in Git commits or chat messages.")
