"""
streamlit_app.py — ABC Hospital Voice + Chat Receptionist
Run:  streamlit run streamlit_app.py
"""

from __future__ import annotations

import io
import os
import sys
import hashlib
from pathlib import Path
from datetime import date, timedelta

import streamlit as st
from gtts import gTTS
from groq import Groq
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent))
from database import initialize_database, list_doctors, find_available_slots
from agent import chat_turn

load_dotenv()

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="ABC Hospital — Receptionist",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ══════════════════════════════════════════════════════════════════════════════
#  THEME  (Deep teal + mint + warm white)
# ══════════════════════════════════════════════════════════════════════════════
THEME = dict(
    # ── brand ──
    primary     = "#14b8a6",   # teal-500  (bright on dark)
    primary_dk  = "#0f766e",   # teal-700
    primary_lt  = "#134e4a",   # teal-900  (dark-mode "light" tint)
    accent      = "#2dd4bf",   # teal-400
    accent2     = "#22d3ee",   # cyan-400
    # ── surfaces (dark) ──
    surface     = "#111827",   # gray-900
    surface2    = "#1f2937",   # gray-800
    surface3    = "#0f172a",   # slate-900
    sidebar_bg  = "#0d1b2a",   # darkest navy
    # ── borders ──
    border      = "#1e293b",   # slate-800
    border2     = "#164e63",   # cyan-900
    # ── text ──
    text        = "#f1f5f9",   # slate-100
    text2       = "#94a3b8",   # slate-400
    text3       = "#64748b",   # slate-500
    # ── status ──
    success     = "#34d399",   # emerald-400
    success_lt  = "#064e3b",   # emerald-900
    warning     = "#fbbf24",   # amber-400
    warning_lt  = "#451a03",   # amber-950
    # ── bubble gradients ──
    user_bg     = "linear-gradient(135deg,#0f766e,#0891b2)",
    bot_bubble  = "#1e293b",   # slate-800
)

st.markdown(f"""
<style>
/* ── Google Font ── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] {{
    font-family: 'Inter', system-ui, sans-serif;
}}

/* ══ DARK APP BACKGROUND ══ */
[data-testid="stAppViewContainer"] {{
    background: {THEME['surface3']} !important;
}}
[data-testid="stAppViewContainer"] > .main {{
    background: {THEME['surface3']} !important;
}}
/* Override Streamlit's own white main block */
.stMainBlockContainer, .block-container {{
    background: transparent !important;
}}

/* ══ DARK SIDEBAR ══ */
[data-testid="stSidebar"] {{
    background: {THEME['sidebar_bg']} !important;
    border-right: 1px solid {THEME['border']} !important;
}}
[data-testid="stSidebar"] * {{
    color: {THEME['text']} !important;
}}
[data-testid="stSidebar"] .stCaption {{
    color: {THEME['text3']} !important;
}}

/* ══ HEADER BANNER ══ */
.hosp-header {{
    background: linear-gradient(135deg, {THEME['primary_dk']} 0%, #0891b2 100%);
    border-radius: 20px;
    padding: 28px 32px;
    margin-bottom: 24px;
    display: flex;
    align-items: center;
    gap: 20px;
    color: white;
    box-shadow: 0 8px 40px rgba(20,184,166,0.25);
    position: relative;
    overflow: hidden;
}}
.hosp-header::before {{
    content:""; position:absolute; top:-40px; right:-40px;
    width:180px; height:180px;
    background:rgba(255,255,255,0.06); border-radius:50%;
}}
.hosp-header::after {{
    content:""; position:absolute; bottom:-60px; right:80px;
    width:220px; height:220px;
    background:rgba(255,255,255,0.04); border-radius:50%;
}}
.hosp-header-icon {{
    font-size:3.2rem; line-height:1; z-index:1;
    filter:drop-shadow(0 4px 10px rgba(0,0,0,0.35));
}}
.hosp-header-text {{ z-index:1; }}
.hosp-header-text h1 {{ margin:0; font-size:1.65rem; font-weight:700; letter-spacing:-0.3px; }}
.hosp-header-text p  {{ margin:6px 0 0; opacity:0.88; font-size:0.93rem; }}
.hosp-header-badge {{
    margin-left:auto; z-index:1;
    background:rgba(255,255,255,0.15);
    backdrop-filter:blur(8px);
    border:1px solid rgba(255,255,255,0.28);
    border-radius:30px; padding:6px 16px;
    font-size:0.82rem; font-weight:600; white-space:nowrap; color:white;
}}

/* ══ DARK CHAT WINDOW ══ */
.chat-area {{
    background: {THEME['surface2']};
    border: 1px solid {THEME['border']};
    border-radius: 20px;
    padding: 24px 20px;
    min-height: 360px;
    max-height: 520px;
    overflow-y: auto;
    box-shadow: 0 4px 24px rgba(0,0,0,0.4);
    margin-bottom: 20px;
    scroll-behavior: smooth;
}}
/* Custom dark scrollbar */
.chat-area::-webkit-scrollbar {{ width:6px; }}
.chat-area::-webkit-scrollbar-track {{ background:{THEME['surface3']}; border-radius:4px; }}
.chat-area::-webkit-scrollbar-thumb {{ background:{THEME['border2']}; border-radius:4px; }}

/* ══ MESSAGE BUBBLES ══ */
.msg-wrap {{
    display:flex; align-items:flex-end; gap:10px; margin-bottom:18px;
}}
.msg-wrap.user {{ flex-direction:row-reverse; }}

.msg-avatar {{
    width:36px; height:36px; border-radius:50%;
    display:flex; align-items:center; justify-content:center;
    font-size:1rem; flex-shrink:0;
    box-shadow:0 2px 10px rgba(0,0,0,0.4);
}}
.avatar-bot  {{ background:linear-gradient(135deg,{THEME['primary_dk']},{THEME['accent']}); }}
.avatar-user {{ background:linear-gradient(135deg,#1e3a5f,#0891b2); }}

.msg-bubble-wrap {{ max-width:75%; display:flex; flex-direction:column; }}
.msg-wrap.user .msg-bubble-wrap {{ align-items:flex-end; }}

.msg-name {{
    font-size:0.72rem; font-weight:600;
    color:{THEME['text3']}; text-transform:uppercase;
    letter-spacing:0.6px; margin-bottom:5px; padding:0 6px;
}}

/* BOT bubble — dark card with visible text */
.msg-bot {{
    background: {THEME['bot_bubble']};
    border: 1px solid {THEME['border']};
    border-radius: 4px 18px 18px 18px;
    padding: 13px 17px;
    color: {THEME['text']};
    font-size: 0.95rem;
    line-height: 1.6;
    box-shadow: 0 2px 12px rgba(0,0,0,0.3);
}}

/* USER bubble — teal gradient, always visible */
.msg-user {{
    background: {THEME['user_bg']};
    border-radius: 18px 18px 4px 18px;
    padding: 13px 17px;
    color: white;
    font-size: 0.95rem;
    line-height: 1.6;
    box-shadow: 0 4px 18px rgba(15,118,110,0.45);
}}

/* ══ DARK INPUT CARD ══ */
.input-card {{
    background: {THEME['surface2']};
    border: 1px solid {THEME['border']};
    border-radius: 20px;
    padding: 22px 24px;
    box-shadow: 0 4px 24px rgba(0,0,0,0.4);
    margin-bottom: 16px;
}}

/* ══ SIDEBAR LOGO ══ */
.sb-logo {{
    display:flex; align-items:center; gap:10px; padding:6px 4px 16px;
}}
.sb-logo-icon {{
    width:42px; height:42px;
    background:linear-gradient(135deg,{THEME['primary_dk']},{THEME['accent']});
    border-radius:12px;
    display:flex; align-items:center; justify-content:center;
    font-size:1.4rem; box-shadow:0 4px 14px rgba(20,184,166,0.35);
}}
.sb-logo-text h3 {{ margin:0; font-size:1rem; font-weight:700; color:{THEME['text']}; }}
.sb-logo-text p  {{ margin:0; font-size:0.75rem; color:{THEME['text3']}; }}

/* ══ SIDEBAR CARDS ══ */
.sb-card {{
    background: {THEME['surface']};
    border: 1px solid {THEME['border']};
    border-radius: 14px;
    padding: 14px 16px;
    margin-bottom: 14px;
    box-shadow: 0 2px 10px rgba(0,0,0,0.3);
}}
.sb-card-title {{
    font-size:0.74rem; font-weight:700;
    text-transform:uppercase; letter-spacing:0.8px;
    color:{THEME['accent']}; margin-bottom:12px;
    display:flex; align-items:center; gap:6px;
}}

/* ══ BOOKING PROGRESS DOTS ══ */
.prog-row {{
    display:flex; align-items:center; padding:7px 0;
    border-bottom:1px solid {THEME['border']}; font-size:0.855rem; gap:8px;
}}
.prog-row:last-child {{ border-bottom:none; }}
.prog-dot-done {{
    width:8px; height:8px; border-radius:50%;
    background:{THEME['success']}; flex-shrink:0;
    box-shadow:0 0 0 3px {THEME['success_lt']};
}}
.prog-dot-miss {{
    width:8px; height:8px; border-radius:50%;
    background:{THEME['border']}; flex-shrink:0;
}}
.prog-key      {{ color:{THEME['text2']}; flex:0 0 100px; font-size:0.82rem; }}
.prog-val-done {{ color:{THEME['success']}; font-weight:600; font-size:0.84rem; }}
.prog-val-miss {{ color:{THEME['text3']}; font-style:italic; font-size:0.82rem; }}

/* ══ BOOKING SUCCESS CARD ══ */
.booking-success {{
    background: linear-gradient(135deg,{THEME['success_lt']},#065f46);
    border: 1px solid {THEME['success']};
    border-radius: 14px;
    padding: 18px;
    color: {THEME['success']};
    margin-bottom: 14px;
    box-shadow: 0 4px 20px rgba(52,211,153,0.15);
}}
.booking-success-id   {{ font-size:1.1rem; font-weight:700; margin-bottom:8px; color:#6ee7b7; }}
.booking-success-detail {{ font-size:0.84rem; line-height:1.6; color:#a7f3d0; }}

/* ══ DOCTOR CARDS ══ */
.doc-card {{
    background: {THEME['surface']};
    border: 1px solid {THEME['border']};
    border-radius: 10px;
    padding: 11px 13px;
    margin-bottom: 8px;
    font-size:0.86rem;
}}
.doc-card-name {{ font-weight:700; color:{THEME['accent']}; margin-bottom:3px; }}
.doc-card-spec {{ color:{THEME['text2']}; font-weight:600; font-size:0.80rem; }}
.doc-card-meta {{ color:{THEME['text3']}; font-size:0.76rem; margin-top:4px; }}

/* ══ TIPS BAR ══ */
.tips-bar {{
    background: {THEME['surface']};
    border: 1px solid {THEME['border2']};
    border-radius: 12px;
    padding: 12px 18px;
    font-size: 0.84rem;
    color: {THEME['text2']};
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 12px;
}}

/* ══ STREAMLIT COMPONENT OVERRIDES (dark) ══ */

/* All text defaults */
.stApp, .stMarkdown, p, span, label, div {{
    color: {THEME['text']};
}}

/* Text area */
div[data-testid="stTextArea"] textarea {{
    background: {THEME['surface3']} !important;
    color: {THEME['text']} !important;
    border-radius: 12px !important;
    border: 1.5px solid {THEME['border']} !important;
    font-family: 'Inter', sans-serif;
    font-size: 0.94rem;
    padding: 12px 14px;
    caret-color: {THEME['accent']};
}}
div[data-testid="stTextArea"] textarea:focus {{
    border-color: {THEME['accent']} !important;
    box-shadow: 0 0 0 3px rgba(45,212,191,0.15) !important;
    outline: none !important;
}}
div[data-testid="stTextArea"] textarea::placeholder {{
    color: {THEME['text3']} !important;
}}

/* Selectbox & date input */
div[data-testid="stSelectbox"] > div > div,
div[data-testid="stDateInput"] input {{
    background: {THEME['surface3']} !important;
    color: {THEME['text']} !important;
    border-color: {THEME['border']} !important;
    border-radius: 10px !important;
}}

/* Text inputs */
div[data-testid="stTextInput"] input {{
    background: {THEME['surface3']} !important;
    color: {THEME['text']} !important;
    border: 1.5px solid {THEME['border']} !important;
    border-radius: 10px !important;
}}
div[data-testid="stTextInput"] input:focus {{
    border-color: {THEME['accent']} !important;
    box-shadow: 0 0 0 3px rgba(45,212,191,0.15) !important;
}}
div[data-testid="stTextInput"] input::placeholder {{
    color: {THEME['text3']} !important;
}}

/* Form submit button */
button[kind="formSubmit"] {{
    background: linear-gradient(135deg,{THEME['primary_dk']},{THEME['accent2']}) !important;
    color: white !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    border: none !important;
    font-size: 0.93rem !important;
    box-shadow: 0 4px 14px rgba(20,184,166,0.35) !important;
    transition: all 0.2s !important;
}}
button[kind="formSubmit"]:hover {{
    transform: translateY(-1px);
    box-shadow: 0 6px 20px rgba(20,184,166,0.5) !important;
}}

/* Secondary button (Clear Conversation) */
button[kind="secondary"] {{
    background: {THEME['surface']} !important;
    color: {THEME['text2']} !important;
    border: 1px solid {THEME['border']} !important;
    border-radius: 10px !important;
}}
button[kind="secondary"]:hover {{
    border-color: {THEME['accent']} !important;
    color: {THEME['accent']} !important;
}}

/* Primary button */
button[kind="primary"] {{
    background: linear-gradient(135deg,{THEME['primary_dk']},{THEME['accent2']}) !important;
    color: white !important;
    border: none !important;
    border-radius: 10px !important;
    box-shadow: 0 4px 14px rgba(20,184,166,0.35) !important;
}}

/* Toggle */
label[data-testid="stToggleLabel"] {{ color: {THEME['text']} !important; }}
.stToggle input:checked + div {{ background: {THEME['accent']} !important; }}

/* Expander */
[data-testid="stExpander"] {{
    background: {THEME['surface']} !important;
    border: 1px solid {THEME['border']} !important;
    border-radius: 12px !important;
}}
[data-testid="stExpander"] summary {{
    color: {THEME['text']} !important;
}}
[data-testid="stExpander"] summary:hover {{
    color: {THEME['accent']} !important;
}}

/* Spinner */
.stSpinner > div {{ border-top-color: {THEME['accent']} !important; }}

/* Warning / info / success alerts */
.stAlert {{
    border-radius: 12px;
    background: {THEME['surface2']} !important;
    color: {THEME['text']} !important;
    border-color: {THEME['border']} !important;
}}

/* Audio player */
audio {{
    filter: invert(0.85) hue-rotate(180deg);
    border-radius: 8px;
}}

/* Divider */
hr {{ border-color: {THEME['border']} !important; opacity: 0.5; }}

/* Hide Streamlit chrome */
#MainMenu, footer, [data-testid="stToolbar"] {{ visibility: hidden; }}
header {{ background: transparent !important; }}
</style>
""", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ══════════════════════════════════════════════════════════════════════════════
@st.cache_resource
def get_groq():
    return Groq(api_key=os.getenv("GROQ_API_KEY"))


@st.cache_resource
def setup_db():
    initialize_database()
    return True


def tts_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    gTTS(text=text, lang="en").write_to_fp(buf)
    buf.seek(0)
    return buf.read()


def transcribe(audio_bytes: bytes, ext: str = "wav") -> str:
    result = get_groq().audio.transcriptions.create(
        file=(f"rec.{ext}", audio_bytes),
        model="whisper-large-v3-turbo",
        response_format="text",
    )
    return str(result).strip()


def process_user_input(user_text: str) -> None:
    if not user_text.strip():
        return
    st.session_state.messages.append({"role": "user", "content": user_text})
    with st.spinner("Receptionist is thinking…"):
        new_state = chat_turn(user_text, st.session_state.agent_state)
    st.session_state.agent_state = new_state
    response = new_state.get("response") or "How else may I help you?"
    audio = None
    try:
        if st.session_state.get("tts_enabled", True):
            audio = tts_bytes(response)
    except Exception:
        pass
    st.session_state.messages.append({"role": "assistant", "content": response, "audio": audio})
    if new_state.get("booking_id"):
        st.session_state.last_booking_id = new_state["booking_id"]
        st.session_state.last_booking_info = {
            "doctor":    new_state.get("selected_doctor", ""),
            "specialty": new_state.get("selected_specialty", ""),
            "date":      new_state.get("appointment_date", ""),
            "time":      new_state.get("appointment_time", ""),
            "name":      new_state.get("patient_name", ""),
            "email":     new_state.get("patient_email", ""),
        }
        st.session_state.agent_state = {}


# ══════════════════════════════════════════════════════════════════════════════
#  Session-state init
# ══════════════════════════════════════════════════════════════════════════════
def _init():
    setup_db()
    if "messages" not in st.session_state:
        welcome = ("Hello! Welcome to ABC Hospital. "
                   "I am your virtual receptionist. "
                   "How can I help you today?")
        audio = None
        try:
            audio = tts_bytes(welcome)
        except Exception:
            pass
        st.session_state.messages = [{"role": "assistant", "content": welcome, "audio": audio}]
    defaults = dict(
        agent_state={}, last_audio_hash=None,
        last_booking_id=None, last_booking_info={},
        tts_enabled=True,
    )
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

_init()


# ══════════════════════════════════════════════════════════════════════════════
#  SIDEBAR
# ══════════════════════════════════════════════════════════════════════════════
with st.sidebar:
    # Logo
    st.markdown("""
    <div class="sb-logo">
      <div class="sb-logo-icon">🏥</div>
      <div class="sb-logo-text">
        <h3>ABC Hospital</h3>
        <p>Virtual Receptionist</p>
      </div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown('<hr style="margin:0 0 14px;border:none;border-top:1px solid #99f6e4">', unsafe_allow_html=True)

    # Settings
    st.session_state.tts_enabled = st.toggle("🔊  Voice replies (TTS)", value=st.session_state.tts_enabled)
    st.markdown("<br>", unsafe_allow_html=True)

    # ── Booking progress ──────────────────────────────────────────────────────
    astate = st.session_state.agent_state
    intent = astate.get("intent", "")
    active_booking = intent == "booking" or any(
        astate.get(k) for k in ("specialty", "patient_name", "appointment_date")
    )

    if active_booking:
        def _prow(label, value):
            val = str(value) if value else ""
            dot = '<span class="prog-dot-done"></span>' if val else '<span class="prog-dot-miss"></span>'
            cls = "prog-val-done" if val else "prog-val-miss"
            display = val if val else "Not provided yet"
            st.markdown(
                f'<div class="prog-row">{dot}'
                f'<span class="prog-key">{label}</span>'
                f'<span class="{cls}">{display}</span></div>',
                unsafe_allow_html=True,
            )

        st.markdown("""
        <div class="sb-card">
          <div class="sb-card-title">📋 Booking Progress</div>
        """, unsafe_allow_html=True)
        _prow("Specialty",  astate.get("specialty"))
        _prow("Date",       astate.get("appointment_date"))
        _prow("Time",       astate.get("appointment_time"))
        _prow("Doctor",     astate.get("selected_doctor") or astate.get("doctor_name"))
        _prow("Full Name",  astate.get("patient_name"))
        _prow("Email",      astate.get("patient_email"))
        _prow("Confirmed",  "✓ Yes" if astate.get("confirmed") else "")
        st.markdown("</div>", unsafe_allow_html=True)

    # ── Last booking ──────────────────────────────────────────────────────────
    if st.session_state.last_booking_id:
        info = st.session_state.last_booking_info
        st.markdown(f"""
        <div class="booking-success">
          <div class="booking-success-id">✅ Booking Confirmed  #{st.session_state.last_booking_id}</div>
          <div class="booking-success-detail">
            <b>{info.get('doctor','')}</b><br>
            {info.get('specialty','')} &nbsp;·&nbsp; {info.get('date','')} &nbsp;@&nbsp; {info.get('time','')}<br>
            👤 {info.get('name','')} &nbsp;·&nbsp; 📧 {info.get('email','')}
          </div>
        </div>
        """, unsafe_allow_html=True)
        if st.button("🔄 New Booking", use_container_width=True):
            st.session_state.last_booking_id = None
            st.session_state.last_booking_info = {}
            st.rerun()
        st.markdown("<br>", unsafe_allow_html=True)

    # ── Quick Fill ────────────────────────────────────────────────────────────
    needs = []
    if intent == "booking":
        if not astate.get("specialty"):                                              needs.append("specialty")
        if not astate.get("appointment_date"):                                       needs.append("date")
        if not astate.get("appointment_time") and astate.get("appointment_date"):   needs.append("time")
        if not astate.get("patient_name")     and astate.get("appointment_time"):   needs.append("name")
        if not astate.get("patient_email")    and astate.get("patient_name"):       needs.append("email")
        if (astate.get("patient_email") and not astate.get("confirmed")
                and astate.get("available_slots")):                                  needs.append("confirm")

    if needs:
        st.markdown("""
        <div class="sb-card">
          <div class="sb-card-title">✏️ Quick Fill
            <span style="font-size:0.7rem;font-weight:400;text-transform:none;
                         color:#64748b;letter-spacing:0">
              — use if voice wasn't clear
            </span>
          </div>
        </div>
        """, unsafe_allow_html=True)

        with st.form("quick_fill", clear_on_submit=True):
            filled: dict = {}

            if "specialty" in needs:
                spec = st.selectbox("🩺 Specialty",
                    ["", "Cardiology", "General Medicine", "Pediatrics"])
                if spec: filled["specialty"] = spec

            if "date" in needs:
                min_d = date.today() + timedelta(days=1)
                filled["date"] = str(st.date_input("📅 Date", value=min_d, min_value=min_d))

            if "time" in needs:
                slots_raw, _ = find_available_slots(
                    astate.get("specialty", ""),
                    astate.get("appointment_date", str(date.today())),
                )
                time_opts = sorted({s["time"] for s in slots_raw})
                if time_opts:
                    t = st.selectbox("🕐 Time Slot", [""] + time_opts)
                    if t:
                        filled["time"] = t
                        doc_opts = sorted({s["doctor_name"] for s in slots_raw if s["time"] == t})
                        if doc_opts:
                            d = st.selectbox("👨‍⚕️ Doctor", [""] + doc_opts)
                            if d: filled["doctor"] = d
                else:
                    st.warning("No slots for that date.")

            if "name" in needs:
                n = st.text_input("👤 Full Name")
                if n.strip(): filled["name"] = n.strip()

            if "email" in needs:
                e = st.text_input("📧 Email")
                if e.strip(): filled["email"] = e.strip()

            if "confirm" in needs:
                doc  = astate.get("selected_doctor") or astate.get("doctor_name", "")
                spec = astate.get("specialty", "")
                dt   = astate.get("appointment_date", "")
                tm   = astate.get("appointment_time", "")
                nm   = astate.get("patient_name", "")
                em   = astate.get("patient_email", "")
    st.markdown(f"""
        <div style="background:#064e3b;border:1px solid #059669;border-radius:10px;
                    padding:12px;font-size:0.86rem;color:#6ee7b7;margin-bottom:8px">
          <b>{doc}</b> · {spec}<br>
          📅 {dt} &nbsp; 🕐 {tm}<br>
          👤 {nm} · 📧 {em}
        </div>
        """, unsafe_allow_html=True)
                filled["confirm"] = "yes"

            submitted = st.form_submit_button("✅ Submit Details", use_container_width=True)

        if submitted and filled:
            parts = []
            if "specialty" in filled: parts.append(f"I want {filled['specialty']}")
            if "date"      in filled: parts.append(f"on {filled['date']}")
            if "doctor"    in filled: parts.append(f"with {filled['doctor']}")
            if "time"      in filled: parts.append(f"at {filled['time']}")
            if "name"      in filled: parts.append(f"my name is {filled['name']}")
            if "email"     in filled: parts.append(f"my email is {filled['email']}")
            if "confirm"   in filled: parts.append("yes please confirm the booking")
            process_user_input(", ".join(parts))
            st.rerun()

    # ── Our Doctors ───────────────────────────────────────────────────────────
    with st.expander("👨‍⚕️ Our Specialists", expanded=False):
        for doc in list_doctors():
            st.markdown(f"""
            <div class="doc-card">
              <div class="doc-card-name">{doc['name']}</div>
              <div class="doc-card-spec">{doc['specialty']}</div>
              <div class="doc-card-meta">
                📅 {doc['available_days'].replace(',', ' · ')}<br>
                🕐 {doc['time_slots'].replace(',', ' · ')}
              </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("🗑️ Clear Conversation", use_container_width=True, type="secondary"):
        for k in ("messages", "agent_state", "last_booking_id",
                  "last_booking_info", "last_audio_hash"):
            st.session_state.pop(k, None)
        st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN CONTENT
# ══════════════════════════════════════════════════════════════════════════════

# ── Header banner ─────────────────────────────────────────────────────────────
st.markdown("""
<div class="hosp-header">
  <div class="hosp-header-icon">🏥</div>
  <div class="hosp-header-text">
    <h1>ABC Hospital &mdash; Virtual Receptionist</h1>
    <p>Speak into your microphone <em>or</em> type your message to book an appointment or ask a question.</p>
  </div>
  <div class="hosp-header-badge">🟢 Online Now</div>
</div>
""", unsafe_allow_html=True)

# ── Chat window ───────────────────────────────────────────────────────────────
st.markdown('<div class="chat-area">', unsafe_allow_html=True)

msgs = st.session_state.messages
for idx, msg in enumerate(msgs):
    role    = msg["role"]
    content = msg["content"]
    is_last = idx == len(msgs) - 1

    if role == "assistant":
        st.markdown(f"""
        <div class="msg-wrap">
          <div class="msg-avatar avatar-bot">🏥</div>
          <div class="msg-bubble-wrap">
            <div class="msg-name">Receptionist</div>
            <div class="msg-bot">{content}</div>
          </div>
        </div>
        """, unsafe_allow_html=True)
        if is_last and st.session_state.tts_enabled and msg.get("audio"):
            st.audio(msg["audio"], format="audio/mp3", autoplay=True)
    else:
        st.markdown(f"""
        <div class="msg-wrap user">
          <div class="msg-avatar avatar-user">👤</div>
          <div class="msg-bubble-wrap">
            <div class="msg-name">You</div>
            <div class="msg-user">{content}</div>
          </div>
        </div>
        """, unsafe_allow_html=True)

st.markdown("</div>", unsafe_allow_html=True)   # close .chat-area

# ── Input card ────────────────────────────────────────────────────────────────
st.markdown('<div class="input-card">', unsafe_allow_html=True)

col_voice, col_sep, col_text = st.columns([5, 1, 7], gap="small")

with col_voice:
    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
      <span style="font-size:1.2rem">🎙️</span>
      <span style="font-weight:600;font-size:0.95rem;color:{THEME['accent']}">Voice Input</span>
      <span style="font-size:0.76rem;color:{THEME['text3']};margin-left:4px">via Groq Whisper</span>
    </div>
    """, unsafe_allow_html=True)

    audio_widget = st.audio_input("Record", label_visibility="collapsed")

    st.markdown(f"""
    <div style="text-align:center;font-size:0.79rem;color:{THEME['text3']};margin-top:6px">
      Click mic · speak · click stop to send
    </div>
    """, unsafe_allow_html=True)

    if audio_widget is not None:
        raw   = audio_widget.read()
        ahash = hashlib.md5(raw).hexdigest()
        if ahash != st.session_state.last_audio_hash:
            st.session_state.last_audio_hash = ahash
            with st.spinner("Transcribing your voice…"):
                try:
                    text = transcribe(raw, ext="wav")
                except Exception as exc:
                    st.error(f"Transcription error: {exc}")
                    text = ""
            if text:
                st.markdown(f"""
                <div style="background:#064e3b;border:1px solid #059669;border-radius:10px;
                            padding:9px 12px;font-size:0.85rem;color:#6ee7b7;margin-top:8px">
                  🎤 Heard: <em>"{text}"</em>
                </div>
                """, unsafe_allow_html=True)
                process_user_input(text)
                st.rerun()
            else:
                st.warning("Couldn't transcribe — please try again or type below.")

with col_sep:
    st.markdown(f"""
    <div style="display:flex;flex-direction:column;align-items:center;
                height:140px;justify-content:center;gap:6px;color:{THEME['text3']}">
      <div style="width:1px;flex:1;background:linear-gradient(to bottom,transparent,{THEME['border']})"></div>
      <div style="font-size:0.78rem;font-weight:600;color:{THEME['text3']}">OR</div>
      <div style="width:1px;flex:1;background:linear-gradient(to top,transparent,{THEME['border']})"></div>
    </div>
    """, unsafe_allow_html=True)

with col_text:
    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
      <span style="font-size:1.2rem">⌨️</span>
      <span style="font-weight:600;font-size:0.95rem;color:{THEME['accent']}">Type Your Message</span>
    </div>
    """, unsafe_allow_html=True)

    with st.form("chat_form", clear_on_submit=True):
        user_typed = st.text_area(
            "msg",
            placeholder="e.g. I'd like to book a Cardiology appointment on November 10th…",
            height=90,
            label_visibility="collapsed",
        )
        send_btn = st.form_submit_button("Send Message  ➤", use_container_width=True)

    if send_btn and user_typed.strip():
        process_user_input(user_typed.strip())
        st.rerun()

st.markdown("</div>", unsafe_allow_html=True)   # close .input-card

# ── Tips bar ──────────────────────────────────────────────────────────────────
st.markdown("""
<div class="tips-bar">
  <span style="font-size:1.2rem">💡</span>
  <span>
    <b>Quick start:</b> Say or type &ldquo;<em>I want Cardiology on November 10</em>&rdquo; &nbsp;·&nbsp;
    Use <b>Quick Fill</b> in the sidebar when voice isn't clear &nbsp;·&nbsp;
    Say <em>&ldquo;goodbye&rdquo;</em> to end the session
  </span>
</div>
""", unsafe_allow_html=True)
