import streamlit as st
from core.brain import ask_jarvis, transcribe_audio

st.set_page_config(
    page_title="JARVIS | Personal AI",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_audio_hash" not in st.session_state:
    st.session_state.last_audio_hash = None

st.markdown("""
<style>
.stApp {
    background: radial-gradient(ellipse at 50% 0%, #142c49 0%, #081321 48%, #050b13 100%);
    color: #e8f4ff;
}
section[data-testid="stSidebar"] {
    background: #091525;
    border-right: 1px solid rgba(83,190,255,.16);
}
h1, h2, h3 { color: #7bdcff !important; }
div[data-testid="stChatMessage"] {
    background: rgba(18, 43, 67, .58);
    border: 1px solid rgba(92, 190, 255, .14);
    border-radius: 14px;
}
div.stButton > button {
    border: 1px solid #299fd1;
    border-radius: 10px;
    background: #102b43;
    color: #eaf8ff;
}
div.stButton > button:hover {
    border-color: #7bdcff;
    background: #174365;
}
.jarvis-status {
    color: #5de0ae;
    letter-spacing: 2px;
    font-size: .78rem;
    font-weight: 600;
}
.small-muted { color: #91a9bf; font-size: .88rem; }
</style>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("# 🤖 J.A.R.V.I.S.")
    st.markdown('<div class="jarvis-status">● SYSTEM INTERFACE READY</div>',
                unsafe_allow_html=True)
    st.divider()
    st.markdown("### SYSTEM MODULES")
    st.markdown("🟢 Text intelligence")
    st.markdown("🟢 Cloud API connector")
    st.markdown("🟡 Voice input")
    st.markdown("⚪ Persistent memory — planned")
    st.markdown("⚪ External actions — planned")
    st.divider()
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.session_state.last_audio_hash = None
        st.rerun()
    st.caption("JARVIS development build · v0.1")

st.markdown(
    "<h1 style='text-align:center; letter-spacing:8px;'>J.A.R.V.I.S.</h1>",
    unsafe_allow_html=True,
)
st.markdown(
    "<p style='text-align:center;color:#91b9d6;'>"
    "JUST A RATHER VERY INTELLIGENT SYSTEM</p>",
    unsafe_allow_html=True,
)
st.markdown(
    '<p class="jarvis-status" style="text-align:center;">'
    "● ONLINE INTERFACE · AWAITING INPUT</p>",
    unsafe_allow_html=True,
)
st.divider()

overview, status = st.columns([2, 1])
with overview:
    st.subheader("Command interface")
    st.caption("Type a message or record a voice command.")
with status:
    st.metric("Conversation turns", len(st.session_state.messages) // 2)
    st.caption("Session history only — persistent memory is not enabled yet.")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

def submit_message(prompt):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("JARVIS is processing your request..."):
            try:
                answer = ask_jarvis(st.session_state.messages)
                st.markdown(answer)
                st.session_state.messages.append(
                    {"role": "assistant", "content": answer}
                )
            except Exception as exc:
                st.error(f"JARVIS could not complete the request: {exc}")
                st.session_state.messages.pop()

prompt = st.chat_input("How may I assist you, Sir?")
if prompt:
    submit_message(prompt)

st.divider()
st.subheader("🎙️ Voice command")
st.caption("Record a short command. Your audio is sent to the configured transcription API.")
audio = st.audio_input("Record your voice")

if audio is not None:
    import hashlib
    audio_bytes = audio.getvalue()
    audio_hash = hashlib.sha256(audio_bytes).hexdigest()
    if audio_hash != st.session_state.last_audio_hash:
        st.session_state.last_audio_hash = audio_hash
        with st.spinner("Transcribing your command..."):
            try:
                spoken_text = transcribe_audio(audio_bytes, "voice_command.wav")
                st.success(f"Recognized: {spoken_text}")
                if spoken_text.strip():
                    submit_message(spoken_text.strip())
            except Exception as exc:
                st.error(f"Voice input failed: {exc}")

st.divider()
st.markdown(
    '<p class="small-muted" style="text-align:center;">'
    "JARVIS v0.1 · Cloud-hosted assistant · Built with Python and Streamlit"
    "</p>",
    unsafe_allow_html=True,
)
