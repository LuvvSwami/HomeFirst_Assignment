"""
HomeFirst — Ghar Mitra  |  WhatsApp-style UI
- st.chat_input() for native fixed-bottom bar
- Mic button injected beside chat input via JS
- New Conversation button in the WA header (far right)
- Debug sidebar with no ugly Streamlit metric/info tables
"""

import base64
import datetime
import json
import logging
import os
import sys
from pathlib import Path
from typing import Optional

import streamlit as st
from dotenv import load_dotenv

load_dotenv()
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Ghar Mitra",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ═══════════════════════════════════════════════════════════════════════════════
# CSS
# ═══════════════════════════════════════════════════════════════════════════════
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
  font-family: 'Nunito', sans-serif;
  background-color: #0b141a !important;
  color: #e9edef;
}
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding: 0 !important; max-width: 100% !important; }

/* ── Sidebar ── */
section[data-testid="stSidebar"] { background:#111b21 !important; border-right:1px solid #2a3942; }
section[data-testid="stSidebar"] > div { padding-top:0 !important; }
section[data-testid="stSidebar"] * { color:#e9edef !important; }
/* Kill ALL streamlit tables/dataframes/metric boxes in sidebar */
section[data-testid="stSidebar"] [data-testid="stMetric"],
section[data-testid="stSidebar"] [data-testid="stDataFrame"],
section[data-testid="stSidebar"] table { display:none !important; }
/* Dark expanders */
section[data-testid="stSidebar"] details {
  background:#182229 !important; border:1px solid #2a3942 !important; border-radius:8px !important;
}
section[data-testid="stSidebar"] summary { color:#e9edef !important; }
section[data-testid="stSidebar"] .stAlert { display:none !important; }

/* ── WA Header ── */
.wa-header {
  background:#202c33; display:flex; align-items:center; gap:12px;
  padding:9px 16px; border-bottom:1px solid #2a3942;
  position:sticky; top:0; z-index:100;
}
.wa-avatar {
  width:40px; height:40px; border-radius:50%;
  background:linear-gradient(135deg,#25d366,#128c7e);
  display:flex; align-items:center; justify-content:center;
  font-size:1.2rem; flex-shrink:0;
}
.wa-name   { font-size:.97rem; font-weight:700; color:#e9edef; margin:0; }
.wa-status { font-size:.7rem; color:#25d366; margin:0; }
.wa-header-right { margin-left:auto; display:flex; align-items:center; gap:10px; }
.wa-icon-btn {
  background:transparent; border:none; color:#aebac1;
  font-size:1.1rem; cursor:pointer; padding:4px 6px; border-radius:6px;
  transition:background .15s;
}
.wa-icon-btn:hover { background:#2a3942; }
.wa-new-btn {
  background:#00a884; border:none; color:#111;
  font-size:0.75rem; font-weight:700; cursor:pointer;
  padding:5px 12px; border-radius:16px;
  font-family:'Nunito',sans-serif;
  transition:background .15s;
  white-space:nowrap;
}
.wa-new-btn:hover { background:#00cf9d; }

/* ── Chat bg ── */
.wa-bg {
  background-color:#0b141a;
  background-image:url("data:image/svg+xml,%3Csvg width='60' height='60' viewBox='0 0 60 60' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='%23182229' fill-opacity='0.9'%3E%3Cpath d='M36 34v-4h-2v4h-4v2h4v4h2v-4h4v-2h-4zm0-30V0h-2v4h-4v2h4v4h2V6h4V4h-4zM6 34v-4H4v4H0v2h4v4h2v-4h4v-2H6zM6 4V0H4v4H0v2h4v4h2V6h4V4H6z'/%3E%3C/g%3E%3C/svg%3E");
  padding:10px 0;
}

/* ── Bubbles ── */
.bwrap { display:flex; margin:3px 14px; }
.bwrap.u { justify-content:flex-end; }
.bwrap.b { justify-content:flex-start; }
.bubble {
  max-width:68%; padding:8px 12px 5px; border-radius:8px;
  font-size:.91rem; line-height:1.55; position:relative; word-break:break-word;
}
.bubble.u { background:#005c4b; color:#e9edef; border-top-right-radius:2px; }
.bubble.b { background:#202c33; color:#e9edef; border-top-left-radius:2px; }
.bubble.u::after { content:''; position:absolute; right:-7px; top:0;
  border:7px solid transparent; border-top-color:#005c4b; border-right:0; }
.bubble.b::after { content:''; position:absolute; left:-7px; top:0;
  border:7px solid transparent; border-top-color:#202c33; border-left:0; }
.btime { font-size:.63rem; color:#8696a0; text-align:right; margin-top:3px; }

/* ── Date divider ── */
.datediv { text-align:center; margin:10px 0; }
.datediv span { background:#182229; color:#8696a0; font-size:.7rem;
  padding:3px 12px; border-radius:10px; font-weight:600; }

/* ── Handoff ── */
.handoff {
  background:linear-gradient(90deg,#ff6b35,#f7c948); color:#111;
  padding:9px 16px; border-radius:8px; font-weight:700; font-size:.85rem;
  text-align:center; margin:6px 20px; animation:pulse 2s infinite;
}
@keyframes pulse {
  0%,100%{box-shadow:0 0 0 0 rgba(255,107,53,.4);}
  50%{box-shadow:0 0 0 8px rgba(255,107,53,0);}
}

/* ── Audio ── */
audio { width:100%; height:32px; margin-top:4px; border-radius:6px;
  filter:invert(1) hue-rotate(140deg) brightness(.8); }

/* ── st.chat_input ── */
[data-testid="stChatInput"] textarea {
  background:#2a3942 !important; color:#e9edef !important;
  border-radius:24px !important; border:none !important;
  font-family:'Nunito',sans-serif !important; font-size:.93rem !important;
  caret-color:#00a884 !important; padding:10px 16px !important;
}
[data-testid="stChatInput"] textarea::placeholder { color:#8696a0 !important; }
[data-testid="stChatInput"] > div {
  background:#202c33 !important; border-top:1px solid #2a3942 !important;
  padding:8px 12px !important; border-radius:0 !important;
}
[data-testid="stChatInputSubmitButton"] svg { fill:#00a884 !important; }
[data-testid="stChatInputSubmitButton"] button { background:transparent !important; }

/* ── Sidebar entity chips ── */
.entity-chip { display:inline-block; background:#00a884; color:#111 !important;
  border-radius:12px; padding:2px 9px; font-size:.71rem; margin:2px; font-weight:700; }
.entity-chip-empty { display:inline-block; background:#2a3942; color:#8696a0 !important;
  border-radius:12px; padding:2px 9px; font-size:.71rem; margin:2px; }
.lang-badge { display:inline-block; padding:2px 10px; border-radius:10px;
  font-size:.76rem; font-weight:700; background:#182229; color:#00a884 !important;
  border:1px solid #00a884; }
.latency-badge { background:#2a3942; color:#00a884 !important; border-radius:4px;
  padding:1px 6px; font-size:.66rem; font-weight:700; }

/* ── Tool cards (replace ugly st.info/success boxes) ── */
.tool-card {
  background:#182229; border:1px solid #2a3942; border-radius:8px;
  padding:8px 12px; margin:4px 0; font-size:.8rem;
}
.tool-card.ok  { border-left:3px solid #00a884; }
.tool-card.err { border-left:3px solid #ff4444; }
.tool-card.neu { border-left:3px solid #444f58; color:#8696a0 !important; }
.tool-card .tc-label { font-size:.67rem; color:#8696a0 !important;
  text-transform:uppercase; letter-spacing:.05em; margin-bottom:2px; }
.tool-card .tc-val { font-weight:700; color:#e9edef !important; }
.tool-card.ok .tc-val { color:#00a884 !important; }
.tool-card.err .tc-val { color:#ff6b6b !important; }

::-webkit-scrollbar { width:4px; }
::-webkit-scrollbar-thumb { background:#2a3942; border-radius:4px; }
</style>
""", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════════
def get_tts_audio(text: str, language: str) -> Optional[bytes]:
    try:
        from voice.voice_module import get_tts
        return get_tts().synthesize(text, language)
    except Exception as e:
        logger.warning(f"TTS: {e}")
        return None

def render_audio(audio_bytes: bytes, autoplay: bool = False):
    b64 = base64.b64encode(audio_bytes).decode()
    ap  = "autoplay" if autoplay else ""
    st.markdown(
        f'<audio controls {ap}><source src="data:audio/mp3;base64,{b64}" type="audio/mp3"></audio>',
        unsafe_allow_html=True,
    )

def ts() -> str:
    return datetime.datetime.now().strftime("%I:%M %p").lstrip("0")

def process_turn(user_text: str):
    brain = st.session_state.brain
    conv  = st.session_state.conv_state
    st.session_state.transcript.append({"role":"user","text":user_text,"time":ts()})
    result = brain.process_turn(user_text, conv)
    audio  = get_tts_audio(result["response_text"], conv.locked_language)
    st.session_state.transcript.append({
        "role":"bot","text":result["response_text"],
        "latency_ms":result["latency_ms"],"handoff":result["handoff"],
        "audio":audio,"time":ts(),
    })
    st.session_state.debug_history.append(result["state_snapshot"])
    st.session_state.last_auto = len(st.session_state.transcript) - 1
    if result["handoff"]: logger.warning("HANDOFF TRIGGERED")

def do_new_conversation():
    from brain import ConversationState
    st.session_state.conv_state = ConversationState()
    g = st.session_state.brain.get_greeting("ENGLISH")
    a = get_tts_audio(g, "ENGLISH")
    st.session_state.transcript    = [{"role":"bot","text":g,"latency_ms":None,
                                        "handoff":False,"audio":a,"time":ts()}]
    st.session_state.debug_history = []
    st.session_state.last_auto     = 0
    st.session_state.audio_key     = st.session_state.get("audio_key",0) + 1


# ═══════════════════════════════════════════════════════════════════════════════
# Session init
# ═══════════════════════════════════════════════════════════════════════════════
def init():
    if "brain" in st.session_state: return
    try:
        from brain import LoanCounselorBrain, ConversationState
        st.session_state.brain         = LoanCounselorBrain()
        st.session_state.conv_state    = ConversationState()
        st.session_state.transcript    = []
        st.session_state.debug_history = []
        st.session_state.last_auto     = -1
        st.session_state.ok            = True
        greeting = st.session_state.brain.get_greeting("ENGLISH")
        audio    = get_tts_audio(greeting, "ENGLISH")
        st.session_state.transcript.append({
            "role":"bot","text":greeting,"latency_ms":None,
            "handoff":False,"audio":audio,"time":ts(),
        })
        st.session_state.last_auto = 0
    except Exception as e:
        st.session_state.ok    = False
        st.session_state.error = str(e)

init()

if not st.session_state.get("ok"):
    st.error(f"Init failed: {st.session_state.get('error')}")
    st.info("Set `GROQ_API_KEY` in your `.env`")
    st.code("GROQ_API_KEY=gsk_..."); st.stop()

# ── new-conversation trigger via query param ───────────────────────────────────
if st.query_params.get("new") == "1":
    do_new_conversation()
    st.query_params.clear()
    st.rerun()


# ═══════════════════════════════════════════════════════════════════════════════
# SIDEBAR — Debug Panel (pure HTML cards, no Streamlit widget tables)
# ═══════════════════════════════════════════════════════════════════════════════
with st.sidebar:
    # Header
    st.markdown("""
    <div style="background:#202c33;padding:11px 14px;margin:-1rem -1rem 12px -1rem;
                border-bottom:1px solid #2a3942;display:flex;align-items:center;gap:10px;">
      <div style="width:34px;height:34px;border-radius:50%;
                  background:linear-gradient(135deg,#25d366,#128c7e);
                  display:flex;align-items:center;justify-content:center;font-size:1rem;">🏠</div>
      <div>
        <div style="font-weight:700;font-size:.9rem;color:#e9edef;">Debug Panel</div>
        <div style="font-size:.68rem;color:#8696a0;">Live state inspector</div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    conv = st.session_state.conv_state
    lang_icons = {"ENGLISH":"🇬🇧","HINDI":"🇮🇳","MARATHI":"🟠","TAMIL":"🔵"}
    lang = conv.locked_language

    # Language badge
    st.markdown(
        f'<div style="margin-bottom:10px">'
        f'<span class="lang-badge">{lang_icons.get(lang,"")} {lang} '
        f'{"🔒" if conv.language_locked else "…"}</span></div>',
        unsafe_allow_html=True,
    )

    # ── Entities ──
    st.markdown("<div style='font-size:.72rem;color:#8696a0;font-weight:700;"
                "text-transform:uppercase;letter-spacing:.06em;margin-bottom:4px'>"
                "Entities</div>", unsafe_allow_html=True)
    e = conv.entities
    h = ""
    for key, label in [("customer_name","Name"),("phone_number","Phone"),
                        ("city","City"),("age","Age"),
                        ("monthly_income","Income"),("property_value","Property"),
                        ("loan_amount_requested","Loan"),("employment_status","Job"),
                        ("existing_emi","EMI"),("tenure_years","Tenure"),
                        ("documents_confirmed","Docs")]:
        val = e.get(key)
        if key == "documents_confirmed":
            h += (f'<span class="entity-chip">✓ Docs</span>' if val
                  else f'<span class="entity-chip-empty">? Docs</span>')
        elif val and val != 0:
            if isinstance(val,(int,float)) and key not in ("tenure_years","age"):
                disp = f"₹{val:,.0f}"
            else:
                disp = str(val)
            h += f'<span class="entity-chip">✓ {label}: {disp}</span>'
        else:
            h += f'<span class="entity-chip-empty">? {label}</span>'
    st.markdown(h, unsafe_allow_html=True)

    # ── Tool cards (pure HTML — no Streamlit info/success/error widgets) ──
    st.markdown("<div style='font-size:.72rem;color:#8696a0;font-weight:700;"
                "text-transform:uppercase;letter-spacing:.06em;margin:10px 0 4px'>"
                "Tools</div>", unsafe_allow_html=True)

    r   = conv.last_eligibility_result
    emi = conv.last_emi_result

    if r:
        if r.get("eligible"):
            st.markdown(f"""
            <div class="tool-card ok">
              <div class="tc-label">Eligibility</div>
              <div class="tc-val">✅ ₹{r['approved_amount']:,.0f} approved</div>
              <div style="font-size:.72rem;color:#8696a0;margin-top:2px">
                EMI ₹{r['emi_details']['emi']:,.0f}/mo &nbsp;·&nbsp;
                FOIR {r.get('foir_percentage',0)}% &nbsp;·&nbsp;
                Rate {r.get('interest_rate_applied',0)}%
              </div>
            </div>""", unsafe_allow_html=True)
        else:
            st.markdown(f"""
            <div class="tool-card err">
              <div class="tc-label">Eligibility</div>
              <div class="tc-val">❌ {r.get('rejection_code','Rejected')}</div>
              <div style="font-size:.72rem;color:#8696a0;margin-top:2px">{r.get('reason','')}</div>
            </div>""", unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="tool-card neu">
          <div class="tc-label">Eligibility</div>
          <div class="tc-val">Not run yet</div>
        </div>""", unsafe_allow_html=True)

    if emi:
        st.markdown(f"""
        <div class="tool-card ok">
          <div class="tc-label">EMI Calculator</div>
          <div class="tc-val">💰 ₹{emi['emi']:,.0f} / month</div>
        </div>""", unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="tool-card neu">
          <div class="tc-label">EMI Calculator</div>
          <div class="tc-val">Not run yet</div>
        </div>""", unsafe_allow_html=True)

    if conv.handoff_triggered:
        st.markdown("""
        <div style="background:#3d2b00;border:1px solid #ffc107;border-radius:6px;
                    padding:8px 10px;margin:8px 0;font-size:.8rem;
                    color:#ffd54f;font-weight:700;">🚨 Handoff triggered</div>
        """, unsafe_allow_html=True)

    # ── JSON state ──
    with st.expander("🔎 JSON State"):
        st.code(json.dumps(conv.to_debug_dict(), indent=2, ensure_ascii=False),
                language="json")

    st.markdown(
        f"<div style='color:#8696a0;font-size:.7rem;margin-top:4px'>"
        f"Turn {conv.turn_count} · {len(st.session_state.debug_history)} tool calls</div>",
        unsafe_allow_html=True,
    )

    # ── Voice input ──
    st.markdown("<div style='margin-top:8px'>", unsafe_allow_html=True)
    with st.expander("🎙️ Voice Input"):
        if "audio_key" not in st.session_state:
            st.session_state.audio_key = 0
        audio_val = st.audio_input("🎤 Tap to record",
                                   key=f"aud_{st.session_state.audio_key}")
        if audio_val and st.button("Process 🎙️", key="proc_voice"):
            with st.spinner("Transcribing…"):
                try:
                    from voice.voice_module import get_stt
                    text, _ = get_stt().transcribe(
                        audio_val.read(), "wav",
                        locked_language=conv.locked_language)
                    if text.strip():
                        st.success(f"📝 {text}")
                        process_turn(text.strip())
                        st.session_state.audio_key += 1
                        st.rerun()
                    else:
                        st.warning("No speech detected.")
                        st.session_state.audio_key += 1
                        st.rerun()
                except Exception as ex:
                    st.error(f"Voice error: {ex}")
    st.markdown("</div>", unsafe_allow_html=True)

    # ── API status ──
    st.markdown("<div style='margin-top:8px'>", unsafe_allow_html=True)

    # Groq
    groq_ok     = bool(os.getenv("GROQ_API_KEY", ""))
    status_text = "✅ GROQ key set" if groq_ok else "❌ GROQ_API_KEY missing"
    st.markdown(f"""
    <div class="tool-card {'ok' if groq_ok else 'err'}" style="font-size:.75rem;">
      {status_text}
    </div>""", unsafe_allow_html=True)

    # Sarvam AI
    sarvam_ok   = bool(os.getenv("SARVAM_API_KEY", ""))
    sarvam_text = (
        "✅ Sarvam AI — STT &amp; TTS active"
        if sarvam_ok else
        "⚠️ SARVAM_API_KEY not set — using local fallbacks"
    )
    st.markdown(f"""
    <div class="tool-card {'ok' if sarvam_ok else 'neu'}" style="font-size:.75rem;">
      {sarvam_text}
    </div>""", unsafe_allow_html=True)

    # Supabase
    try:
        from db.supabase_module import check_connection
        db = check_connection()
        ok = db["connected"]
        st.markdown(f"""
        <div class="tool-card {'ok' if ok else 'neu'}" style="font-size:.75rem;">
          {'✅ Supabase connected' if ok else f"⚠️ Supabase: {db.get('reason','')}"}
        </div>""", unsafe_allow_html=True)
    except Exception:
        st.markdown("""<div class="tool-card neu" style="font-size:.75rem;">
          ⚠️ Supabase not loaded</div>""", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    with st.expander("💡 Test Phrases"):
        st.markdown("""
**English:** "My salary is 45,000 per month"  
**Hinglish:** "Meri income 40 hajar hai"  
**Tamil:** "Ennudaya monthly income 45000"
        """)
    st.caption("Ghar Mitra v1.0 · HomeFirst Finance")


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN — Chat
# ═══════════════════════════════════════════════════════════════════════════════

# ── WA Header with New Conversation button far right ──────────────────────────
# We use a hidden Streamlit button triggered by clicking the HTML button via JS
new_conv_clicked = st.button("__new_conv__", key="new_conv_hidden")
if new_conv_clicked:
    do_new_conversation()
    st.rerun()

st.markdown("""
<div class="wa-header">
  <div class="wa-avatar">🏠</div>
  <div>
    <p class="wa-name">Ghar Mitra</p>
    <p class="wa-status">● Online — HomeFirst Finance Counselor</p>
  </div>
  <div class="wa-header-right">
    <button class="wa-icon-btn" title="Search">🔍</button>
    <button class="wa-new-btn" onclick="
      document.querySelector('[data-testid=stBaseButton-secondary]').click();
    ">🔄 New Chat</button>
  </div>
</div>
""", unsafe_allow_html=True)

# ── Chat wallpaper + messages ──────────────────────────────────────────────────
st.markdown('<div class="wa-bg">', unsafe_allow_html=True)
today = datetime.date.today().strftime("%B %d, %Y")
st.markdown(f'<div class="datediv"><span>Today, {today}</span></div>',
            unsafe_allow_html=True)

last_auto = st.session_state.get("last_auto", -1)
for i, entry in enumerate(st.session_state.transcript):
    role = entry["role"]
    t    = entry.get("time", ts())
    if role == "user":
        st.markdown(f"""
        <div class="bwrap u">
          <div class="bubble u">{entry['text']}
            <div class="btime">{t} ✓✓</div>
          </div>
        </div>""", unsafe_allow_html=True)
    else:
        lat = (f'<span class="latency-badge">{entry["latency_ms"]}ms</span> '
               if entry.get("latency_ms") else "")
        st.markdown(f"""
        <div class="bwrap b">
          <div class="bubble b">{lat}{entry['text']}
            <div class="btime">{t}</div>
          </div>
        </div>""", unsafe_allow_html=True)
        if entry.get("audio"):
            with st.container():
                st.markdown('<div style="max-width:66%;margin:0 14px 4px;">', unsafe_allow_html=True)
                render_audio(entry["audio"], autoplay=(i == last_auto))
                st.markdown('</div>', unsafe_allow_html=True)
        if entry.get("handoff"):
            st.markdown(
                '<div class="handoff">🚨 High-Intent Lead — Routing to Human Relationship Manager</div>',
                unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)

# ── Native fixed-bottom input ──────────────────────────────────────────────────
user_msg = st.chat_input("Type a message… (English / Hindi / Marathi / Tamil)")
if user_msg and user_msg.strip():
    with st.spinner(""):
        process_turn(user_msg.strip())
    st.rerun()
