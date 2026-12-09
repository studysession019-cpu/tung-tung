"""
StudyFlow AI — AI Study App with Pomodoro Timer
------------------------------------------------
Run:   python -m streamlit run app.py
Works with a Groq key (gsk_...) or a Google Gemini key (AIza... / AQ....).
"""

import base64
import hashlib
import io
import json
import math
import os
import re
import time
from datetime import date, datetime, timedelta
from html import escape as esc
from pathlib import Path
from typing import List

import streamlit as st
from dotenv import load_dotenv
from PIL import Image, ImageOps
from pydantic import BaseModel

try:
    from groq import Groq
except ImportError:  # app still starts; user is told to install it when needed
    Groq = None

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

try:  # optional: lets NOVA use your PC webcam
    import cv2
except Exception:  # noqa: BLE001
    cv2 = None

try:  # ships with Streamlit
    import pandas as pd
except Exception:  # noqa: BLE001
    pd = None

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
load_dotenv(Path(__file__).resolve().parent / ".env")
load_dotenv()

# Your key is set right here. (If you leave it empty, the app falls back to .env)
# WARNING: don't share this file or upload it to GitHub while the key is inside.
HARDCODED_API_KEY = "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"
API_KEY = HARDCODED_API_KEY.strip() or (
    os.getenv("GROQ_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
).strip().strip('"').strip("'")


def provider_of(key: str) -> str:
    return "groq" if key.startswith("gsk_") else "gemini"


PROVIDER = provider_of(API_KEY)

# --- Groq models (the app checks which ones your account can really use) ----
GROQ_MODELS = {
    "⚡ GPT-OSS 120B · strongest (text)": "openai/gpt-oss-120b",
    "🚀 GPT-OSS 20B · fastest (text)": "openai/gpt-oss-20b",
    "👁️ Qwen3.6 27B · reads images": "qwen/qwen3.6-27b",
    "🦙 Llama 4 Scout · reads images": "meta-llama/llama-4-scout-17b-16e-instruct",
    "🦙 Llama 3.3 70B · classic": "llama-3.3-70b-versatile",
}
GROQ_IDS = list(GROQ_MODELS.values())
GROQ_VISION = {"qwen/qwen3.6-27b", "meta-llama/llama-4-scout-17b-16e-instruct"}

# --- Gemini models (used only if you paste a Gemini key) --------------------
MODEL_OPTIONS = {
    "⚡ Gemini 3.5 Flash-Lite · fast & efficient": "gemini-3.5-flash-lite",
    "🧠 Gemini 3.8 Flash · stronger reasoning": "gemini-3.8-flash",
    "🛟 Gemini 2.5 Flash-Lite · legacy backup": "gemini-2.5-flash-lite",
    "🧪 Gemini 2.5 Flash · classic": "gemini-2.5-flash",
}
MODEL_IDS = list(MODEL_OPTIONS.values())

SUBJECTS = ["Physics", "Chemistry", "Math", "ICT", "Biology", "General"]

MODES = {
    "💡 Explain Concept Simply": "explain",
    "📝 Generate Bullet-Point Notes": "notes",
    "🎯 Create 5 Practice MCQs": "mcq",
    "🧩 Solve Doubt / Step-by-Step Solution": "solve",
}

LANGUAGES = ["Bangla + English Scientific Terms", "English Only"]
LENGTHS = {"⚡ Quick & sharp": "quick", "📘 Standard": "standard", "🔬 Deep dive": "deep"}

PRESETS = {"Focus": 25, "Short Break": 5, "Long Break": 15}
PRESET_ICONS = {"Focus": "🎯", "Short Break": "☕", "Long Break": "🌴"}
PRESET_COLORS = {"Focus": "#8b7cff", "Short Break": "#35d0ba", "Long Break": "#ffb86b"}

st.set_page_config(page_title="StudyFlow AI", page_icon="📚", layout="wide")

# Convenience: create a dark theme config in the folder you launch from (applies on next restart).
try:
    _cfg = Path.cwd() / ".streamlit" / "config.toml"
    if not _cfg.exists():
        _cfg.parent.mkdir(exist_ok=True)
        _cfg.write_text(
            '[theme]\nbase = "dark"\nprimaryColor = "#8b7cff"\n'
            'backgroundColor = "#0b0d17"\nsecondaryBackgroundColor = "#131628"\ntextColor = "#e8eaf6"\n'
        )
except Exception:  # noqa: BLE001
    pass

# ----------------------------------------------------------------------------
# Styling
# ----------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;700&display=swap');

    .stApp, .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3,
    .stApp input, .stApp textarea { font-family: 'Inter', sans-serif; }
    .stApp {
        color: #e8eaf6;
        background:
            radial-gradient(1100px 560px at 8% -8%, rgba(139,124,255,.20), transparent 60%),
            radial-gradient(900px 480px at 100% 0%, rgba(53,208,186,.12), transparent 55%),
            #0b0d17;
    }
    header[data-testid="stHeader"] { background: transparent; }
    #MainMenu, footer { visibility: hidden; }
    .block-container { padding-top: 2rem; max-width: 1080px; }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #11142b 0%, #0c0f21 100%);
        border-right: 1px solid rgba(255,255,255,.06);
    }
    .brand { font-family: 'Space Grotesk', sans-serif; font-size: 1.35rem; font-weight: 700; margin-bottom: .2rem; }
    .brand span { background: linear-gradient(90deg,#8b7cff,#35d0ba); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .side-sub { opacity: .55; font-size: .8rem; margin-bottom: 1rem; }

    /* Hero */
    .hero { padding: .4rem 0 1.2rem 0; }
    .hero-badge {
        display: inline-block; padding: .25rem .75rem; border-radius: 999px; font-size: .75rem; font-weight: 600;
        background: rgba(139,124,255,.14); border: 1px solid rgba(139,124,255,.35); color: #c9c2ff; margin-bottom: .7rem;
    }
    .hero-title { font-family: 'Space Grotesk', sans-serif; font-size: 2.9rem; font-weight: 700; line-height: 1.1; margin: 0; }
    .hero-title span { background: linear-gradient(90deg,#8b7cff,#35d0ba); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .hero-sub { opacity: .65; margin-top: .5rem; font-size: 1.02rem; }

    /* Stat cards */
    .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: .4rem 0 1.4rem 0; }
    @media (max-width: 760px) { .stats { grid-template-columns: repeat(2, 1fr); } .hero-title { font-size: 2.1rem; } }
    .stat {
        padding: 1rem 1.2rem; border-radius: 18px;
        background: linear-gradient(145deg, rgba(255,255,255,.06), rgba(255,255,255,.02));
        border: 1px solid rgba(255,255,255,.08);
    }
    .stat-num { font-family: 'Space Grotesk', sans-serif; font-size: 1.9rem; font-weight: 700; }
    .stat-lbl { opacity: .6; font-size: .82rem; margin-top: .1rem; }

    /* Cards (st.container(border=True)) */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 18px; background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08);
    }

    /* Timer ring */
    .ring {
        width: 190px; height: 190px; border-radius: 50%; margin: .4rem auto 1rem auto;
        display: flex; align-items: center; justify-content: center;
        box-shadow: 0 0 44px rgba(139,124,255,.18);
    }
    .ring-inner {
        width: 158px; height: 158px; border-radius: 50%; background: #0e1125;
        display: flex; flex-direction: column; align-items: center; justify-content: center;
    }
    .ring-label { font-size: .7rem; letter-spacing: .18em; text-transform: uppercase; opacity: .65; margin-bottom: .35rem; }
    .ring-time { font-family: 'Space Grotesk', sans-serif; font-size: 2.7rem; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
    .ring-state { font-size: .7rem; opacity: .5; margin-top: .4rem; letter-spacing: .08em; }

    /* Buttons */
    .stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
        border-radius: 12px; font-weight: 600; color: #e8eaf6;
        background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.12); transition: all .15s ease;
    }
    .stButton > button:hover, .stFormSubmitButton > button:hover, .stDownloadButton > button:hover {
        border-color: #8b7cff; color: #fff; transform: translateY(-1px);
    }
    .stButton > button:disabled { opacity: .4; }
    .stButton > button[kind="primary"], button[data-testid="stBaseButton-primary"] {
        background: linear-gradient(135deg, #8b7cff, #5b8cff); border: none; color: #fff;
        box-shadow: 0 8px 24px rgba(139,124,255,.35);
    }

    /* Force readable light text/labels even if Streamlit loads its light theme */
    .stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
    [data-testid="stWidgetLabel"] *, [data-testid="stMetric"] *, [data-testid="stCaptionContainer"],
    [data-testid="stExpander"] summary *, [data-testid="stRadio"] label * { color: #e8eaf6 !important; }
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * { color: rgba(232,234,246,.6) !important; }

    /* Chat box / text inputs */
    div[data-baseweb="textarea"], div[data-baseweb="input"], div[data-baseweb="base-input"] {
        background-color: #151831 !important; border: 1px solid rgba(255,255,255,.14) !important;
        border-radius: 14px !important;
    }
    div[data-baseweb="textarea"]:focus-within, div[data-baseweb="input"]:focus-within {
        border-color: #8b7cff !important; box-shadow: 0 0 0 3px rgba(139,124,255,.22) !important;
    }
    div[data-baseweb="textarea"] textarea, div[data-baseweb="base-input"] input, div[data-baseweb="input"] input {
        background: transparent !important; color: #f2f3ff !important; -webkit-text-fill-color: #f2f3ff !important;
        caret-color: #ffffff; font-size: 1rem;
    }
    textarea::placeholder, input::placeholder {
        color: rgba(232,234,246,.45) !important; -webkit-text-fill-color: rgba(232,234,246,.45) !important;
    }

    /* Select boxes + dropdown menus */
    div[data-baseweb="select"] > div { background-color: #151831 !important; border: 1px solid rgba(255,255,255,.14) !important; border-radius: 14px !important; }
    div[data-baseweb="select"] * { color: #f2f3ff !important; }
    ul[role="listbox"], div[data-baseweb="popover"] ul { background: #151831 !important; }
    ul[role="listbox"] li * { color: #f2f3ff !important; }

    /* File uploader */
    [data-testid="stFileUploaderDropzone"] {
        background: #151831 !important; border: 1px dashed rgba(255,255,255,.25) !important; border-radius: 14px !important;
    }
    [data-testid="stFileUploaderDropzone"] *, [data-testid="stFileUploaderDropzone"] small { color: rgba(232,234,246,.8) !important; }
    [data-testid="stFileUploaderDropzone"] button {
        background: rgba(255,255,255,.08) !important; border: 1px solid rgba(255,255,255,.2) !important; color: #f2f3ff !important;
    }

    /* Expanders */
    [data-testid="stExpander"] details { background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.08); border-radius: 14px; }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] { gap: 6px; }
    .stTabs [data-baseweb="tab"] { border-radius: 12px 12px 0 0; padding: .6rem 1.1rem; font-weight: 600; }

    /* ---- Smooth animations / no flicker ---- */
    [data-stale="true"] { opacity: 1 !important; transition: none !important; }
    [data-testid="stStatusWidget"] { visibility: hidden; }
    @keyframes fadeUp { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
    @keyframes bounceDot { 0%, 80%, 100% { transform: scale(.55); opacity: .35; } 40% { transform: scale(1); opacity: 1; } }
    .hero { animation: fadeUp .55s ease both; }
    .stats .stat { animation: fadeUp .55s ease both; }
    .stats .stat:nth-child(2) { animation-delay: .08s; }
    .stats .stat:nth-child(3) { animation-delay: .16s; }
    .stTabs [data-baseweb="tab-panel"] { animation: fadeUp .4s ease both; }
    .stButton > button:active { transform: scale(.97); }
    .typing { display: inline-flex; gap: 7px; padding: .75rem 1.1rem; border-radius: 14px;
        background: rgba(139,124,255,.12); border: 1px solid rgba(139,124,255,.28); margin-bottom: .6rem; }
    .typing span { width: 9px; height: 9px; border-radius: 50%; background: #8b7cff; animation: bounceDot 1.2s infinite ease-in-out; }
    .typing span:nth-child(2) { animation-delay: .15s; }
    .typing span:nth-child(3) { animation-delay: .3s; }

    /* Study Guard card + chat + sidebar headings */
    .side-h { font-size: .72rem; letter-spacing: .16em; opacity: .55; margin: .9rem 0 .4rem 0; font-weight: 600; }
    .guard-card { padding: .8rem 1rem; border-radius: 16px; background: rgba(255,255,255,.04);
        border: 1px solid rgba(255,255,255,.1); margin-bottom: .5rem; }
    .guard-state { font-family: 'Space Grotesk', sans-serif; font-size: 1.05rem; font-weight: 700; }
    .guard-sub { opacity: .75; font-size: .85rem; margin-top: .2rem; }
    .guard-tip { opacity: .95; font-size: .85rem; margin-top: .35rem; font-style: italic; }
    [data-testid="stChatMessage"] { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.07); border-radius: 16px; }
    .nova-hello { opacity: .8; }

    /* Chips */
    .chip {
        display: inline-block; padding: .2rem .7rem; margin: 0 .35rem .6rem 0; border-radius: 999px; font-size: .74rem; font-weight: 600;
        background: rgba(139,124,255,.14); border: 1px solid rgba(139,124,255,.3); color: #c9c2ff;
    }
    .chip.teal { background: rgba(53,208,186,.12); border-color: rgba(53,208,186,.3); color: #8ae9da; }
    .app-footer { text-align: center; opacity: .35; font-size: .78rem; margin-top: 2.5rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------
# Session state
# ----------------------------------------------------------------------------
DATA_FILE = Path(__file__).resolve().parent / "studyflow_data.json"
EMPTY_DAY = {"sessions": 0, "minutes": 0, "checks": 0, "studying": 0}


def load_data() -> dict:
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def today_key() -> str:
    return date.today().isoformat()


def bump_history(**kw) -> None:
    day = st.session_state.history.setdefault(today_key(), dict(EMPTY_DAY))
    for k, v in kw.items():
        day[k] = day.get(k, 0) + v


def persist() -> None:
    """Save goals, progress, notes and durations next to app.py (only when something changed)."""
    ss = st.session_state
    payload = {
        "todos": ss.todos,
        "todo_next_id": ss.todo_next_id,
        "history": ss.history,
        "notes": ss.get("notes", ""),
        "durations": {n: int(ss[f"dur_{n}"]) for n in PRESETS},
    }
    try:
        text = json.dumps(payload, ensure_ascii=False, indent=1)
        if text != ss.get("_last_saved"):
            DATA_FILE.write_text(text, encoding="utf-8")
            ss["_last_saved"] = text
    except Exception:  # noqa: BLE001
        pass


def compute_streak(history: dict) -> int:
    d = date.today()
    if history.get(d.isoformat(), {}).get("sessions", 0) == 0:
        d -= timedelta(days=1)
    streak = 0
    while history.get(d.isoformat(), {}).get("sessions", 0) > 0:
        streak += 1
        d -= timedelta(days=1)
    return streak


def init_state() -> None:
    ss = st.session_state
    saved = load_data() if "history" not in ss else {}
    saved_dur = saved.get("durations") if isinstance(saved.get("durations"), dict) else {}
    for name, minutes in PRESETS.items():
        try:
            val = int(saved_dur.get(name, minutes))
        except Exception:  # noqa: BLE001
            val = minutes
        ss.setdefault(f"dur_{name}", min(max(val, 1), 180))
    ss.setdefault("history", saved.get("history") if isinstance(saved.get("history"), dict) else {})
    ss.setdefault("todos", saved.get("todos") if isinstance(saved.get("todos"), list) else [])
    try:
        ss.setdefault("todo_next_id", int(saved.get("todo_next_id", 1) or 1))
    except Exception:  # noqa: BLE001
        ss.setdefault("todo_next_id", 1)
    ss.setdefault("notes", str(saved.get("notes", "")))
    today = ss.history.get(today_key(), {})
    ss.setdefault("completed", int(today.get("sessions", 0)))
    ss.setdefault("focus_minutes", int(today.get("minutes", 0)))
    ss.setdefault("mode", "Focus")
    ss.setdefault("running", False)
    ss.setdefault("end_time", 0.0)
    ss.setdefault("finished_msg", None)
    ss.setdefault("total", int(ss[f"dur_{ss['mode']}"]) * 60)
    ss.setdefault("remaining", float(ss["total"]))
    ss.setdefault("ai_result", None)
    ss.setdefault("last_model", None)
    ss.setdefault("model_label_groq", list(GROQ_MODELS.keys())[0])
    ss.setdefault("model_label_gemini", list(MODEL_OPTIONS.keys())[0])
    # study settings
    ss.setdefault("subject", SUBJECTS[0])
    ss.setdefault("language", LANGUAGES[0])
    ss.setdefault("length_label", list(LENGTHS.keys())[0])
    ss.setdefault("voice_on", True)
    # Study Guard
    ss.setdefault("guard_on", False)
    ss.setdefault("guard_consent", False)
    ss.setdefault("guard_interval", 45)
    ss.setdefault("guard_only_focus", True)
    ss.setdefault("guard_cam_index", 0)
    ss.setdefault("guard_preview", True)
    ss.setdefault("guard_log", [])
    ss.setdefault("guard_last", None)
    ss.setdefault("guard_streak", 0)
    ss.setdefault("guard_last_ts", 0.0)
    ss.setdefault("guard_errors", 0)
    ss.setdefault("guard_error", "")
    ss.setdefault("guard_suspended", False)
    ss.setdefault("guard_frame", None)
    ss.setdefault("guard_alert", None)
    # NOVA chat
    ss.setdefault("chat", [])


init_state()


def apply_preset() -> None:
    """Switching presets stops the timer and loads the new duration."""
    ss = st.session_state
    ss.running = False
    ss.total = int(ss[f"dur_{ss.mode}"]) * 60
    ss.remaining = float(ss.total)


def on_duration_change(preset_name: str) -> None:
    """Only reload the timer if the edited preset is the one currently selected."""
    if preset_name == st.session_state.mode:
        apply_preset()


# ----------------------------------------------------------------------------
# Pomodoro timer (fragment: only this block refreshes every second)
# ----------------------------------------------------------------------------
def embed_html(html_str: str, height: int) -> bool:
    """Show a small self-contained HTML/JS snippet (works on old and new Streamlit versions)."""
    try:
        if hasattr(st, "iframe"):
            st.iframe(html_str, height=height)
        else:
            import streamlit.components.v1 as components

            components.html(html_str, height=height)
        return True
    except Exception:  # noqa: BLE001
        return False


SPEAK_TEMPLATE = r"""<!doctype html><html><body><script>
try {
  var u = new SpeechSynthesisUtterance(__TEXT__);
  u.rate = 1.0; u.pitch = 0.9; u.lang = 'en-GB';
  var voices = window.speechSynthesis.getVoices();
  var pick = voices.find(function (v) { return /en-(GB|US)/.test(v.lang) && /male|daniel|david|guy|george/i.test(v.name); });
  if (pick) { u.voice = pick; }
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
} catch (e) {}
</script></body></html>"""


def speak(text: str) -> None:
    """NOVA speaks out loud using the browser's built-in voice (best effort)."""
    if st.session_state.get("voice_on") and text:
        embed_html(SPEAK_TEMPLATE.replace("__TEXT__", json.dumps(text)), 1)


RING_TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8"><style>
html, body { margin: 0; background: transparent; font-family: 'Space Grotesk', 'Inter', system-ui, sans-serif; color: #e8eaf6; }
.wrap { display: flex; justify-content: center; padding-top: 6px; }
.box { position: relative; width: 200px; height: 200px; }
svg { transform: rotate(-90deg); }
.track { stroke: rgba(255,255,255,.09); }
.bar { stroke: __COLOR__; stroke-linecap: round; transition: stroke-dashoffset .25s linear; filter: drop-shadow(0 0 6px __COLOR__); }
.pulse .bar { animation: glow 2s ease-in-out infinite; }
@keyframes glow { 0%, 100% { filter: drop-shadow(0 0 4px __COLOR__); } 50% { filter: drop-shadow(0 0 13px __COLOR__); } }
.center { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.lbl { font-size: 11px; letter-spacing: .18em; text-transform: uppercase; opacity: .65; }
.time { font-size: 44px; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.05; margin: 6px 0; }
.state { font-size: 11px; letter-spacing: .1em; opacity: .55; }
</style></head><body>
<div class="wrap"><div class="box" id="box">
<svg width="200" height="200" viewBox="0 0 200 200">
<circle class="track" cx="100" cy="100" r="88" fill="none" stroke-width="10"></circle>
<circle id="bar" class="bar" cx="100" cy="100" r="88" fill="none" stroke-width="10"></circle>
</svg>
<div class="center"><div class="lbl">__LABEL__</div><div class="time" id="t">--:--</div><div class="state" id="s"></div></div>
</div></div>
<script>
var C = 2 * Math.PI * 88;
var total = __TOTAL__, running = __RUNNING__, endMs = __END_MS__, rem = __REMAINING__;
var bar = document.getElementById('bar'), t = document.getElementById('t'), s = document.getElementById('s');
bar.style.strokeDasharray = C;
if (running) { document.getElementById('box').className = 'box pulse'; }
function fmt(x) { x = Math.max(0, Math.ceil(x)); var m = Math.floor(x / 60), sec = x % 60;
  return String(m).padStart(2, '0') + ':' + String(sec).padStart(2, '0'); }
function tick() {
  var r = running ? Math.max(0, (endMs - Date.now()) / 1000) : rem;
  var p = total ? Math.min(Math.max(1 - r / total, 0), 1) : 0;
  bar.style.strokeDashoffset = C * (1 - p);
  t.textContent = fmt(r);
  s.textContent = running ? '\u25CF RUNNING' : (r <= 0 ? 'DONE' : (r < total ? 'PAUSED' : 'READY'));
}
tick();
if (running) { setInterval(tick, 200); }
</script></body></html>"""


def draw_ring(color, mode, running, end_time, remaining, total) -> bool:
    """Smooth, client-side animated timer ring. Returns False if the iframe API is unavailable."""
    html = (
        RING_TEMPLATE.replace("__COLOR__", color)
        .replace("__LABEL__", f"{PRESET_ICONS[mode]} {mode}")
        .replace("__TOTAL__", str(int(total)))
        .replace("__RUNNING__", "true" if running else "false")
        .replace("__END_MS__", str(int(end_time * 1000)) if running else "0")
        .replace("__REMAINING__", "0" if running else f"{remaining:.2f}")
    )
    return embed_html(html, 215)


def timer_panel() -> None:
    ss = st.session_state

    if ss.running:
        ss.remaining = max(0.0, ss.end_time - time.time())
        if ss.remaining <= 0:
            ss.running = False
            if ss.mode == "Focus":
                ss.completed += 1
                ss.focus_minutes += ss.total // 60
                bump_history(sessions=1, minutes=ss.total // 60)
                persist()
                ss.finished_msg = "🎉 Focus session complete! Time for a break."
            else:
                ss.finished_msg = "⏰ Break is over. Ready to focus again?"
            st.rerun()  # full rerun: stops auto-refresh, shows the toast, updates stats

    secs = math.ceil(ss.remaining)
    minutes, seconds = divmod(secs, 60)
    progress = 1 - (ss.remaining / ss.total) if ss.total else 0.0
    progress = min(max(progress, 0.0), 1.0)
    color = PRESET_COLORS[ss.mode]

    if not draw_ring(color, ss.mode, ss.running, ss.end_time, ss.remaining, ss.total):
        # Fallback: static CSS ring (updates once per second)
        if ss.running:
            state = "● RUNNING"
        elif ss.remaining <= 0:
            state = "DONE"
        elif ss.remaining < ss.total:
            state = "PAUSED"
        else:
            state = "READY"
        st.markdown(
            f'<div class="ring" style="background: conic-gradient({color} {progress * 100:.2f}%, rgba(255,255,255,0.08) 0);">'
            f'<div class="ring-inner">'
            f'<div class="ring-label">{PRESET_ICONS[ss.mode]} {ss.mode}</div>'
            f'<div class="ring-time">{minutes:02d}:{seconds:02d}</div>'
            f'<div class="ring-state">{state}</div>'
            f"</div></div>",
            unsafe_allow_html=True,
        )
    st.progress(progress)

    c1, c2, c3 = st.columns(3)
    if c1.button("▶ Start", key="btn_start", disabled=ss.running):
        if ss.remaining <= 0:
            ss.remaining = float(ss.total)
        ss.end_time = time.time() + ss.remaining
        ss.running = True
        st.rerun()
    if c2.button("⏸ Pause", key="btn_pause", disabled=not ss.running):
        ss.remaining = max(0.0, ss.end_time - time.time())
        ss.running = False
        st.rerun()
    if c3.button("↺ Reset", key="btn_reset"):
        ss.running = False
        ss.remaining = float(ss.total)
        st.rerun()

    st.metric("✅ Total Completed Study Sessions", ss.completed)


# ----------------------------------------------------------------------------
# AI helpers (shared)
# ----------------------------------------------------------------------------
class MCQ(BaseModel):
    question: str
    options: List[str]  # exactly 4 option texts, WITHOUT "A." / "B." prefixes
    correct_index: int  # 0-3
    explanation: str


class MCQSet(BaseModel):
    questions: List[MCQ]


RETRYABLE_HINTS = (
    "429", "500", "502", "503", "504", "404", "403", "resource_exhausted", "unavailable",
    "overloaded", "deadline", "not found", "quota", "capacity", "high demand", "permission",
    "not supported", "not available", "decommission", "does not exist", "model_not_found",
    "rate limit", "rate_limit",
)


def is_retryable(exc: Exception) -> bool:
    low = str(exc).lower()
    return any(h in low for h in RETRYABLE_HINTS)


# --- Protection against "word word word word ..." repetition loops -----------
class RepetitionError(Exception):
    pass


LOOP_RE = re.compile(r"(.{3,60}?)\1{5,}", re.DOTALL)
LOOSE_RE = re.compile(r"(.{3,60}?)\1{2,}", re.DOTALL)
LOOP_STATE = {"cut": False}  # set to True when a stream was stopped because of a loop


def _loop_match(text: str, start: int = 0, loose: bool = False):
    for m in (LOOSE_RE if loose else LOOP_RE).finditer(text, start):
        if any(ch.isalnum() for ch in m.group(1)):  # ignore things like "-----" or "====="
            return m
    return None


def has_loop(text: str) -> bool:
    return _loop_match(text, max(0, len(text) - 420)) is not None


def trim_loop(text: str, loose: bool = False) -> str:
    """Cut a repeated phrase down to a single copy (and drop everything after it).
    loose=True also catches the first 3 repeats near the end (used after a stream was cut)."""
    m = _loop_match(text, max(0, len(text) - 700) if loose else 0, loose)
    if not m:
        return text
    return text[: m.start() + len(m.group(1))].rstrip()


def guarded(chunks, release_at: int = 500):
    """Hold back the first ~500 characters; if the model starts looping in that window,
    raise RepetitionError so the caller can switch models before the user sees anything."""
    buf = ""
    released = False
    for text in chunks:
        buf += text
        if has_loop(buf):
            if not released:
                raise RepetitionError("The model started repeating itself.")
            LOOP_STATE["cut"] = True
            return
        if released:
            yield text
        elif len(buf) >= release_at:
            released = True
            yield buf
    if buf and not released:
        yield buf


def build_system_instruction(subject: str, mode_key: str, language: str, length: str = "quick") -> str:
    if language == LANGUAGES[0]:
        lang_rule = (
            "Write in natural, simple spoken Bangla (Bengali script), like a friendly teacher. "
            "Keep scientific, mathematical and technical terms in English as they are (no forced "
            "translations and no repeated bracket translations). Use short sentences and no tables. "
        )
    else:
        lang_rule = "Write in clear, simple English with short sentences. "

    rules = {
        "explain": {
            "quick": (
                "Format: **Idea:** one plain sentence. **How it works:** 2-3 short sentences. "
                "**Example:** one real-life example. **Remember:** one-line takeaway. Under 130 words."
            ),
            "standard": (
                "Format: a short intro, the idea step by step, two real-life examples, and a quick recap "
                "with key terms/formulas. About 250 words."
            ),
            "deep": (
                "Format: intro, step-by-step explanation, formulas, three real-life examples, common "
                "misconceptions and a quick recap. About 500 words."
            ),
        },
        "notes": {
            "quick": (
                "At most 8 bullets, each under 15 words, most exam-likely points first, then one final line "
                "starting with '⭐ Exam tip:'. No paragraphs."
            ),
            "standard": (
                "Exam-focused bullets grouped under short bold labels: definitions, formulas, key points, "
                "common mistakes, revision tip. About 12-15 bullets."
            ),
            "deep": (
                "Complete exam notes grouped under short bold labels: definitions, formulas with units, "
                "key points, worked mini-example, common mistakes, revision checklist."
            ),
        },
        "mcq": {
            "quick": "Keep every question under 25 words and every explanation under 30 words. ",
            "standard": "Keep explanations to 1-2 sentences. ",
            "deep": "Give a thorough 2-3 sentence explanation for each question. ",
        },
        "solve": {
            "quick": (
                "Format: **Given/Find** (one line each), **Steps** (numbered, one equation per line), "
                "**Answer** in bold, **Check** (one line). Under 150 words, no padding."
            ),
            "standard": (
                "Format: Given, To find, Formula used, numbered steps with calculations, bold final answer, "
                "a quick sanity check. About 250 words."
            ),
            "deep": (
                "Format: Given, To find, concept and formula, detailed numbered steps with reasoning, bold "
                "final answer, sanity check, and common mistakes."
            ),
        },
    }

    if mode_key == "mcq":
        task = (
            "Create exactly 5 multiple-choice practice questions on the topic. Each question has exactly 4 "
            "options (give only the option text, no 'A.'/'B.' prefixes), one correct option (correct_index "
            "from 0 to 3), and a clear explanation of why it is correct. Mix easy, medium and exam-level "
            "difficulty. " + rules["mcq"][length]
        )
    else:
        task = rules[mode_key][length]

    return (
        f"You are an expert, patient {subject} tutor. {lang_rule}{task} "
        "Be concise and valuable: lead with the answer, no filler, never restate the question, and never "
        "repeat words or phrases. Use Markdown with no headings bigger than ###. Write math using LaTeX with "
        "$...$ for inline and $$...$$ for display equations. If an image is attached, read it carefully and "
        "base your answer on it. If something is unclear, state your assumption in one line."
    )


MCQ_JSON_HINT = (
    "\n\nReturn ONLY valid JSON, with no extra text and no code fences, in exactly this shape: "
    '{"questions": [{"question": "...", "options": ["...", "...", "...", "..."], '
    '"correct_index": 0, "explanation": "..."}]} containing exactly 5 questions.'
)


def extract_json(text: str) -> str:
    text = (text or "").strip()
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


def image_to_data_url(image: Image.Image) -> str:
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@st.cache_resource
def get_client(api_key: str):
    if provider_of(api_key) == "groq":
        if Groq is None:
            raise RuntimeError("The `groq` package is missing. Run:  python -m pip install groq")
        return Groq(api_key=api_key)
    if genai is None:
        raise RuntimeError("The `google-genai` package is missing. Run:  python -m pip install google-genai")
    # Keys starting with "AQ." are Vertex AI express-mode keys and need vertexai=True.
    if api_key.startswith("AQ."):
        return genai.Client(vertexai=True, api_key=api_key)
    return genai.Client(api_key=api_key)


# ----------------------------------------------------------------------------
# Groq backend
# ----------------------------------------------------------------------------
@st.cache_data(ttl=600, show_spinner=False)
def groq_available(api_key: str) -> list:
    """IDs of the models this Groq account can actually call (empty list if unknown)."""
    try:
        return sorted(m.id for m in get_client(api_key).models.list().data)
    except Exception:  # noqa: BLE001
        return []


def groq_chain(primary: str, need_vision: bool) -> List[str]:
    order = [primary] + [m for m in GROQ_IDS if m != primary]
    if need_vision:
        order = [m for m in order if m in GROQ_VISION]
    available = set(groq_available(API_KEY))
    if available:
        filtered = [m for m in order if m in available]
        if filtered:
            order = filtered
    if not order:
        raise RuntimeError(
            "No image-capable Groq model is available right now. Remove the image or type the question instead."
        )
    return order


def groq_extra(model: str, mode_key: str) -> dict:
    if model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "medium" if mode_key == "solve" else "low"}
    if "qwen" in model:
        return {"reasoning_format": "hidden"}
    return {}


def groq_messages(system_instruction: str, prompt: str, image) -> list:
    if image is not None:
        user_content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": image_to_data_url(image)}},
        ]
    else:
        user_content = prompt
    return [
        {"role": "system", "content": system_instruction},
        {"role": "user", "content": user_content},
    ]


ANTI_LOOP = {"frequency_penalty": 0.4, "presence_penalty": 0.1}


def stream_groq(prompt, image, system_instruction, mode_key, primary):
    client = get_client(API_KEY)
    last_exc: Exception = RuntimeError("No model could answer.")
    for model in groq_chain(primary, image is not None):
        extra = {**groq_extra(model, mode_key), **ANTI_LOOP}
        for use_extra in (True, False):
            emitted = False
            try:
                kwargs = dict(
                    model=model,
                    messages=groq_messages(system_instruction, prompt, image),
                    temperature=0.7,
                    stream=True,
                )
                if use_extra:
                    kwargs.update(extra)
                stream = client.chat.completions.create(**kwargs)

                def raw(stream=stream, model=model):
                    first = True
                    for chunk in stream:
                        if not chunk.choices:
                            continue
                        piece = getattr(chunk.choices[0].delta, "content", None)
                        if piece:
                            if first:
                                st.session_state.last_model = model
                                first = False
                            yield piece

                for piece in guarded(raw()):
                    emitted = True
                    yield piece
                if emitted:
                    return
                last_exc = RuntimeError("The model returned an empty answer. Try rephrasing your question.")
                break
            except Exception as exc:  # noqa: BLE001
                if emitted:
                    raise
                last_exc = exc
                if isinstance(exc, RepetitionError):
                    break  # try the next model
                low = str(exc).lower()
                if use_extra and any(k in low for k in ("reasoning", "unsupported", "invalid", "penalty", "parameter", "400")):
                    continue  # retry the same model without the extra parameters
                if not is_retryable(exc):
                    raise
                time.sleep(1)
                break
    raise last_exc


def mcq_groq(prompt, image, system_instruction, primary):
    client = get_client(API_KEY)
    last_exc: Exception = RuntimeError("No model could answer.")
    for model in groq_chain(primary, image is not None):
        for json_mode, use_extra in ((True, True), (False, True), (False, False)):
            try:
                kwargs = dict(
                    model=model,
                    messages=groq_messages(system_instruction + MCQ_JSON_HINT, prompt, image),
                    temperature=0.6,
                )
                if use_extra:
                    kwargs.update(groq_extra(model, "mcq"))
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}
                response = client.chat.completions.create(**kwargs)
                text = response.choices[0].message.content or ""
                mcq_set = MCQSet.model_validate_json(extract_json(text))
                if not mcq_set.questions:
                    raise ValueError("The model returned no questions.")
                return mcq_set, model
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                low = str(exc).lower()
                if "401" in low or "invalid_api_key" in low:
                    raise
                if "429" in low or "rate limit" in low or "rate_limit" in low:
                    break  # this model is rate-limited; go to the next one
        time.sleep(0.5)
    raise last_exc


# ----------------------------------------------------------------------------
# Gemini backend
# ----------------------------------------------------------------------------
def gemini_chain(primary: str) -> List[str]:
    return [primary] + [m for m in MODEL_IDS if m != primary]


def gemini_config(system_instruction: str, schema=None, thinking: bool = False):
    kwargs = {"system_instruction": system_instruction}
    if schema is not None:
        kwargs["response_mime_type"] = "application/json"
        kwargs["response_schema"] = schema
    if thinking:
        try:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="MEDIUM")
        except Exception:  # noqa: BLE001
            pass
    return types.GenerateContentConfig(**kwargs)


def gemini_wants_thinking(model: str, mode_key: str) -> bool:
    return mode_key == "solve" and model == "gemini-3.5-flash-lite"


def stream_gemini(prompt, image, system_instruction, mode_key, primary):
    client = get_client(API_KEY)
    contents: list = [prompt] + ([image] if image is not None else [])
    last_exc: Exception = RuntimeError("No model could answer.")
    for model in gemini_chain(primary):
        attempts = (True, False) if gemini_wants_thinking(model, mode_key) else (False,)
        for use_thinking in attempts:
            emitted = False
            try:
                stream = client.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=gemini_config(system_instruction, thinking=use_thinking),
                )
                def raw(stream=stream, model=model):
                    first = True
                    for chunk in stream:
                        if chunk.text:
                            if first:
                                st.session_state.last_model = model
                                first = False
                            yield chunk.text

                for piece in guarded(raw()):
                    emitted = True
                    yield piece
                if emitted:
                    return
                last_exc = RuntimeError("The model returned an empty answer. Try rephrasing your question.")
                break
            except Exception as exc:  # noqa: BLE001
                if emitted:
                    raise
                last_exc = exc
                if isinstance(exc, RepetitionError):
                    break
                if use_thinking and "thinking" in str(exc).lower():
                    continue
                if not is_retryable(exc):
                    raise
                time.sleep(1)
                break
    raise last_exc


def mcq_gemini(prompt, image, system_instruction, primary):
    client = get_client(API_KEY)
    contents: list = [prompt] + ([image] if image is not None else [])
    last_exc: Exception = RuntimeError("No model could answer.")
    for model in gemini_chain(primary):
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=gemini_config(system_instruction, schema=MCQSet),
            )
            parsed = getattr(response, "parsed", None)
            mcq_set = parsed if isinstance(parsed, MCQSet) else MCQSet.model_validate_json(response.text)
            if not mcq_set.questions:
                raise ValueError("The model returned no questions.")
            return mcq_set, model
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if not (is_retryable(exc) or isinstance(exc, (ValueError, TypeError))):
                raise
            time.sleep(1)
    raise last_exc


# ----------------------------------------------------------------------------
# Unified entry points
# ----------------------------------------------------------------------------
def selected_primary() -> str:
    if PROVIDER == "groq":
        return GROQ_MODELS[st.session_state.model_label_groq]
    return MODEL_OPTIONS[st.session_state.model_label_gemini]


def stream_text(prompt, image, system_instruction, mode_key, primary, thinking=None):
    backend = stream_groq if PROVIDER == "groq" else stream_gemini
    LOOP_STATE["cut"] = False
    first = True
    for piece in backend(prompt, image, system_instruction, mode_key, primary):
        if first and thinking is not None:
            thinking.empty()  # remove the animated "thinking" dots once text arrives
        first = False
        yield piece


def generate_mcqs(prompt, image, system_instruction, primary):
    if PROVIDER == "groq":
        return mcq_groq(prompt, image, system_instruction, primary)
    return mcq_gemini(prompt, image, system_instruction, primary)


def test_connection(primary: str):
    problems = []
    client = get_client(API_KEY)
    if PROVIDER == "groq":
        for model in groq_chain(primary, False):
            try:
                resp = client.chat.completions.create(
                    model=model, messages=[{"role": "user", "content": "Reply with the single word: OK"}]
                )
                return True, model, (resp.choices[0].message.content or "").strip(), problems
            except Exception as exc:  # noqa: BLE001
                problems.append(f"{model}: {str(exc)[:160]}")
        return False, None, "", problems
    for model in gemini_chain(primary):
        try:
            resp = client.models.generate_content(model=model, contents="Reply with the single word: OK")
            return True, model, (resp.text or "").strip(), problems
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{model}: {str(exc)[:160]}")
    return False, None, "", problems


def friendly_error(exc: Exception) -> str:
    msg = str(exc)
    low = msg.lower()
    if isinstance(exc, RepetitionError):
        return "The AI got stuck repeating itself on every model. Please try again or rephrase the question."
    if "429" in msg or "resource_exhausted" in low or "quota" in low or "rate limit" in low or "rate_limit" in low:
        return (
            "Rate limit reached on every model (free-tier limits). Wait a minute and try again, "
            "or try again later if the daily limit is used up."
        )
    if "api key" in low or "api_key" in low or "401" in msg or "invalid_api_key" in low or "403" in msg or "permission" in low:
        if PROVIDER == "groq":
            return (
                "The Groq API key was rejected. Create a new key at console.groq.com/keys and paste it "
                "into the sidebar box (or into `HARDCODED_API_KEY` in the code)."
            )
        hint = ""
        if API_KEY.startswith("AQ."):
            hint = (
                " Your key starts with `AQ.`, which is a Vertex AI express-mode key. Make sure express mode "
                "is active for it, or use a free Groq key from console.groq.com/keys."
            )
        return "The API key was rejected or lacks permission." + hint
    if "404" in msg or "not found" in low or "decommission" in low:
        return "None of the models were available for your key right now. Click **Test connection** in the sidebar."
    if "503" in msg or "unavailable" in low or "overloaded" in low:
        return "The AI service is temporarily overloaded. Please try again in a moment."
    return f"Something went wrong: {msg}"


# ----------------------------------------------------------------------------
# Study Guard (camera) + NOVA assistant
# ----------------------------------------------------------------------------
GUARD_STATES = ("studying", "distracted", "away", "unclear")
GUARD_STYLE = {
    "studying": ("🟢", "Studying", "#35d0ba"),
    "distracted": ("🟠", "Distracted", "#ffb86b"),
    "away": ("🔴", "Away from desk", "#ff6b6b"),
    "unclear": ("⚪", "Can't tell", "#9aa0c0"),
}
GUARD_SYSTEM = (
    "You are NOVA, a study-focus monitor. You are given ONE webcam frame of a student who is supposed to be "
    "studying. Decide what they are doing and reply with ONLY valid JSON in this shape: "
    '{"state": "studying", "confidence": 0.8, "reason": "short reason", "tip": "short friendly tip"}. '
    "state must be exactly one of: studying, distracted, away, unclear. "
    "studying = looking at a book, notes, laptop or screen, or writing, with a working posture. "
    "distracted = using a phone, looking away from the work, talking to someone, eating, yawning, resting the "
    "head, lying down or sleeping. away = no person visible. unclear = image too dark or blurry to tell. "
    "Be fair: briefly looking down to write or think counts as studying. "
    "reason: at most 12 words. tip: at most 14 words, friendly and specific. "
    "Never identify the person and do not describe the room."
)
TYPING_HTML = '<div class="typing"><span></span><span></span><span></span></div>'
QUICK_PROMPTS = {
    "🎯 Quiz me": "Quiz me on my current subject. Ask one question at a time.",
    "🗓️ Plan 25 min": "Plan my next 25-minute focus session using my goals.",
    "💪 Motivate me": "I'm low on energy. Give me a quick, real motivation boost.",
    "🧠 Study tip": "Give me one high-impact study technique for my subject, in 3 lines.",
}


def jpeg_bytes(image, max_side: int = 360) -> bytes:
    img = image.copy()
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def capture_webcam(index: int = 0):
    """Grab ONE frame from the PC webcam, then release the camera right away."""
    if cv2 is None:
        raise RuntimeError("OpenCV is not installed. Run:  python -m pip install opencv-python-headless")
    backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
    cap = cv2.VideoCapture(int(index), backend)
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(
            "Could not open the webcam. Close other apps using it and check Windows Settings > Privacy > Camera."
        )
    frame = None
    try:
        for _ in range(6):  # let auto-exposure settle
            ok, f = cap.read()
            if ok:
                frame = f
            time.sleep(0.05)
    finally:
        cap.release()
    if frame is None:
        raise RuntimeError("The webcam opened but returned no image.")
    if float(frame.mean()) < 12:
        raise RuntimeError("The camera image is almost black. Is the lens covered or the room very dark?")
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    img.thumbnail((960, 960))
    return img


def vision_json(prompt: str, image, system_instruction: str) -> dict:
    """Ask an image-capable model a question and parse its JSON answer."""
    last_exc: Exception = RuntimeError("No model could answer.")
    if PROVIDER == "groq":
        client = get_client(API_KEY)
        for model in groq_chain("qwen/qwen3.6-27b", True):
            for json_mode, use_extra in ((True, True), (False, True), (False, False)):
                try:
                    kwargs = dict(
                        model=model,
                        messages=groq_messages(system_instruction, prompt, image),
                        temperature=0.2,
                    )
                    if use_extra:
                        kwargs.update(groq_extra(model, "guard"))
                    if json_mode:
                        kwargs["response_format"] = {"type": "json_object"}
                    resp = client.chat.completions.create(**kwargs)
                    return json.loads(extract_json(resp.choices[0].message.content or ""))
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    low = str(exc).lower()
                    if "401" in low or "invalid_api_key" in low:
                        raise
                    if "429" in low or "rate limit" in low or "rate_limit" in low:
                        break
        raise last_exc
    client = get_client(API_KEY)
    for model in gemini_chain(MODEL_OPTIONS[st.session_state.model_label_gemini]):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=[prompt, image],
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction, response_mime_type="application/json"
                ),
            )
            return json.loads(extract_json(resp.text or ""))
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if not (is_retryable(exc) or isinstance(exc, ValueError)):
                raise
    raise last_exc


def analyze_frame(image) -> dict:
    data = vision_json("Classify the student's state from this frame.", image, GUARD_SYSTEM)
    state = str(data.get("state", "unclear")).lower().strip()
    if state not in GUARD_STATES:
        state = "unclear"
    try:
        conf = max(0.0, min(1.0, float(data.get("confidence", 0.5))))
    except Exception:  # noqa: BLE001
        conf = 0.5
    return {
        "state": state,
        "confidence": conf,
        "reason": str(data.get("reason", ""))[:140],
        "tip": str(data.get("tip", ""))[:160],
    }


def jarvis_line(res: dict) -> str:
    if res["state"] == "away":
        return "I can't see you at your desk. Come back and let's finish this focus session."
    return "Focus check. " + (res.get("tip") or "Let's get back to the task.")


def record_guard_result(res: dict, source: str) -> None:
    ss = st.session_state
    entry = {"time": datetime.now().strftime("%H:%M:%S"), "source": source, **res}
    ss.guard_log.append(entry)
    del ss.guard_log[:-150]
    ss.guard_last = entry
    state = res["state"]
    if state != "unclear":
        bump_history(checks=1, studying=1 if state == "studying" else 0)
    if state == "studying":
        ss.guard_streak = 0
    elif state in ("distracted", "away"):
        ss.guard_streak += 1
        if source == "webcam" and ss.guard_streak >= 2 and (ss.guard_streak - 2) % 3 == 0:
            ss.guard_alert = jarvis_line(res)  # nudge on the 2nd, 5th, 8th... bad check in a row
    persist()


def guard_check_webcam() -> dict:
    ss = st.session_state
    img = capture_webcam(ss.guard_cam_index)
    ss.guard_frame = jpeg_bytes(img, 360)
    res = analyze_frame(img)
    record_guard_result(res, "webcam")
    return res


def guard_card_html() -> str:
    ss = st.session_state
    active = bool(ss.guard_on and ss.guard_consent)

    def card(title, sub="", tip="", color="#9aa0c0"):
        return (
            f'<div class="guard-card" style="border-color:{color}66">'
            f'<div class="guard-state" style="color:{color}">{title}</div>'
            + (f'<div class="guard-sub">{esc(sub)}</div>' if sub else "")
            + (f'<div class="guard-tip">{esc(tip)}</div>' if tip else "")
            + "</div>"
        )

    if not active:
        return card("⭕ Off", "Turn on Study Guard in the 👁️ tab and NOVA will check your focus.")
    if cv2 is None:
        return card("⚠️ Needs OpenCV", "Run: python -m pip install opencv-python-headless", color="#ffb86b")
    if ss.guard_suspended:
        return card("⏸ Paused after errors", ss.guard_error or "Open the 👁️ tab and press Resume.", color="#ffb86b")
    if ss.guard_only_focus and not (ss.running and ss.mode == "Focus"):
        return card("⏳ Waiting", "Start a Focus session and NOVA will start watching.")
    last = ss.guard_last
    if not last:
        return card("👀 Looking for you...", "First check is coming up.")
    emoji, label, color = GUARD_STYLE[last["state"]]
    extra = f"\n⚠️ {ss.guard_error}" if ss.guard_error else ""
    return card(f"{emoji} {label}", last["reason"] + extra, last["tip"], color)


def guard_tick() -> None:
    """Sidebar fragment: takes a webcam check when it is due, then draws the status card."""
    ss = st.session_state
    active = bool(ss.guard_on and ss.guard_consent and cv2 is not None and API_KEY)
    in_focus = bool(ss.running and ss.mode == "Focus")
    due = time.time() - ss.guard_last_ts >= ss.guard_interval - 1
    if active and not ss.guard_suspended and (in_focus or not ss.guard_only_focus) and due:
        ss.guard_last_ts = time.time()
        try:
            with st.spinner("NOVA is looking..."):
                guard_check_webcam()
            ss.guard_errors = 0
            ss.guard_error = ""
        except Exception as exc:  # noqa: BLE001
            ss.guard_errors += 1
            ss.guard_error = friendly_error(exc)[:200]
            if ss.guard_errors >= 3:
                ss.guard_suspended = True
    st.markdown(guard_card_html(), unsafe_allow_html=True)
    if ss.guard_alert:
        msg, ss.guard_alert = ss.guard_alert, None
        st.toast(msg, icon="👀")
        speak(msg)


def guard_view() -> None:
    """Study Guard tab: read-only live view (never takes a photo by itself)."""
    ss = st.session_state
    last = ss.guard_last
    c1, c2 = st.columns([1, 1.5])
    with c1:
        if ss.guard_preview and ss.guard_frame:
            st.image(ss.guard_frame, caption=f"Last check · {last['time'] if last else ''}", width=300)
        else:
            st.caption("No camera preview yet.")
    with c2:
        st.markdown(guard_card_html(), unsafe_allow_html=True)
        day = ss.history.get(today_key(), {})
        checks, studying = day.get("checks", 0), day.get("studying", 0)
        st.metric("Focus score today", f"{round(100 * studying / checks)}%" if checks else "—",
                  help="Share of today's checks where NOVA saw you studying.")
    if ss.guard_log:
        rows = [
            {"Time": e["time"], "State": e["state"], "Why": e["reason"], "Tip": e["tip"]}
            for e in reversed(ss.guard_log[-8:])
        ]
        st.dataframe(rows, hide_index=True)


def nova_system() -> str:
    ss = st.session_state
    if ss.language == LANGUAGES[0]:
        lang = "Reply in simple spoken Bangla (Bengali script), keeping technical terms in English. "
    else:
        lang = "Reply in clear, simple English. "
    open_goals = [t["text"] for t in ss.todos if not goal_done(t)][:5]
    done_goals = sum(1 for t in ss.todos if goal_done(t))
    timer = f"{ss.mode} timer is {'running' if ss.running else 'not running'}"
    cam = ss.guard_last["state"] if (ss.guard_last and ss.guard_on and ss.guard_consent) else "not monitored"
    return (
        "You are NOVA, a calm, sharp, slightly witty AI study companion in the style of a personal assistant. "
        "Be brief: aim for under 80 words, lead with the answer, no filler, never restate the question. "
        "Use short bullets only for lists. " + lang +
        f"Student context (use it only when it genuinely helps, and never mention that you were given it): "
        f"subject focus = {ss.subject}; {timer}; goals still open = {open_goals or 'none'}; "
        f"goals done = {done_goals}; camera focus status = {cam}. "
        "If asked to quiz the student, ask ONE question at a time and wait for the answer. "
        "Write math with LaTeX $...$. Never repeat words or phrases."
    )


def chat_prompt(history: list) -> str:
    lines = [("Student" if m["role"] == "user" else "NOVA") + ": " + m["content"] for m in history[-8:]]
    return "Conversation so far:\n" + "\n".join(lines) + "\n\nReply as NOVA to the student's last message."


def queue_chat(text: str) -> None:
    st.session_state.chat_pending = text


def clear_chat() -> None:
    st.session_state.chat = []


# ----------------------------------------------------------------------------
# Result rendering
# ----------------------------------------------------------------------------
LETTERS = "ABCDEFGH"


def render_chips(meta: dict) -> None:
    mode_short = meta["mode"].split(" ", 1)[-1]
    lang_short = "বাংলা + English" if meta["language"] == LANGUAGES[0] else "English"
    st.markdown(
        f'<span class="chip">{meta["subject"]}</span>'
        f'<span class="chip">{mode_short}</span>'
        f'<span class="chip teal">{lang_short}</span>',
        unsafe_allow_html=True,
    )


def render_mcqs(mcq_set: MCQSet) -> None:
    for i, q in enumerate(mcq_set.questions, start=1):
        st.markdown(f"**Q{i}. {q.question}**")
        for letter, option in zip(LETTERS, q.options):
            st.markdown(f"- **{letter}.** {option}")
        with st.expander("Show answer & explanation"):
            idx = q.correct_index
            if 0 <= idx < len(q.options):
                st.success(f"Correct answer: **{LETTERS[idx]}.** {q.options[idx]}")
            st.markdown(q.explanation)
        st.write("")


def result_to_markdown(result: dict) -> str:
    title = f"{result['mode']} — {result['subject']}"
    if result["kind"] != "mcq":
        return f"# {title}\n\n{result['content']}\n"
    mcq_set = MCQSet.model_validate(result["content"])
    lines = [f"# {title}", ""]
    for i, q in enumerate(mcq_set.questions, start=1):
        lines += [f"**Q{i}. {q.question}**", ""]
        lines += [f"- {letter}. {opt}" for letter, opt in zip(LETTERS, q.options)]
        idx = q.correct_index
        if 0 <= idx < len(q.options):
            lines += ["", f"**Answer:** {LETTERS[idx]}. {q.options[idx]}"]
        lines += ["", f"_{q.explanation}_", ""]
    return "\n".join(lines)


def render_footer(result: dict) -> None:
    if result.get("model"):
        st.caption(f"Answered by `{result['model']}`")
    st.download_button(
        "⬇ Save as Markdown",
        data=result_to_markdown(result),
        file_name="studyflow_result.md",
        mime="text/markdown",
        key="dl_result",
    )


def render_stored_result(result: dict) -> None:
    render_chips(result)
    if result["kind"] == "mcq":
        render_mcqs(MCQSet.model_validate(result["content"]))
    else:
        st.markdown(result["content"])
    render_footer(result)


# ----------------------------------------------------------------------------
# To-do helpers
# ----------------------------------------------------------------------------
def goal_done(todo: dict) -> bool:
    return bool(st.session_state.get(f"todo_{todo['id']}", todo["done"]))


def delete_todo(todo_id: int) -> None:
    st.session_state.todos = [t for t in st.session_state.todos if t["id"] != todo_id]
    st.session_state.pop(f"todo_{todo_id}", None)


def clear_completed() -> None:
    keep = []
    for t in st.session_state.todos:
        if goal_done(t):
            st.session_state.pop(f"todo_{t['id']}", None)
        else:
            keep.append(t)
    st.session_state.todos = keep


# ----------------------------------------------------------------------------
# Sidebar
# ----------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="brand">📚 Study<span>Flow</span></div>'
        '<div class="side-sub">Focus deeper. Learn faster.</div>',
        unsafe_allow_html=True,
    )

    st.radio(
        "Timer preset",
        options=list(PRESETS.keys()),
        key="mode",
        format_func=lambda m: f"{PRESET_ICONS[m]} {m} · {st.session_state[f'dur_{m}']} min",
        on_change=apply_preset,
    )

    # Auto-refresh every second only while the timer is running.
    run_every = 1 if st.session_state.running else None
    timer_fragment = st.fragment(run_every=run_every)(timer_panel)
    timer_fragment()

    with st.expander("⚙️ Customize durations"):
        for preset_name in PRESETS:
            st.number_input(
                f"{preset_name} (minutes)",
                min_value=1,
                max_value=180,
                step=1,
                key=f"dur_{preset_name}",
                on_change=on_duration_change,
                args=(preset_name,),
            )

    # ---- Study Guard status (camera) ----
    st.markdown('<div class="side-h">👁️ STUDY GUARD</div>', unsafe_allow_html=True)
    _guard_every = st.session_state.guard_interval if (st.session_state.guard_on and st.session_state.guard_consent) else None
    st.fragment(run_every=_guard_every)(guard_tick)()

    # ---- Study settings ----
    with st.expander("🎛️ Study settings", expanded=True):
        st.selectbox("Subject", SUBJECTS, key="subject")
        st.radio("Language", LANGUAGES, key="language")
        st.selectbox("Answer length", list(LENGTHS.keys()), key="length_label")
        st.toggle("🔊 NOVA voice alerts", key="voice_on")

    st.divider()

    _override = st.text_input(
        "🔑 Paste a different API key (optional)",
        type="password",
        key="key_override",
        help="Groq keys start with gsk_ — Gemini keys start with AIza or AQ. It overrides the key in the code for this session.",
    )
    if _override.strip():
        API_KEY = _override.strip()
    PROVIDER = provider_of(API_KEY)

    if PROVIDER == "groq":
        st.selectbox("🤖 AI model (Groq)", list(GROQ_MODELS.keys()), key="model_label_groq")
        st.caption("Photos are read by an image-capable model automatically. If a model is unavailable or "
                   "rate-limited, the app tries the next one.")
    else:
        st.selectbox("🤖 AI model (Gemini)", list(MODEL_OPTIONS.keys()), key="model_label_gemini")
        st.caption("If a model hits its limit, the app automatically tries the next one.")

    if API_KEY:
        if st.button("🔌 Test connection", key="btn_test"):
            with st.spinner("Contacting the AI service..."):
                try:
                    ok, used, reply, problems = test_connection(selected_primary())
                except Exception as exc:  # noqa: BLE001
                    ok, used, reply, problems = False, None, "", [str(exc)[:200]]
            if ok:
                st.success(f"Connected via `{used}` ✓")
            else:
                st.error("Could not connect.")
            for p_ in problems:
                st.caption(p_)
    else:
        st.error("No API key set. Paste one above or put it in `HARDCODED_API_KEY`.")

if st.session_state.finished_msg:
    st.toast(st.session_state.finished_msg)
    speak(st.session_state.finished_msg)
    if "Focus session complete" in st.session_state.finished_msg:
        st.balloons()
    st.session_state.finished_msg = None


# ----------------------------------------------------------------------------
# Main area
# ----------------------------------------------------------------------------
_provider_name = "Groq" if PROVIDER == "groq" else "Gemini"
st.markdown(
    '<div class="hero">'
    f'<div class="hero-badge">✨ Powered by {_provider_name}</div>'
    '<h1 class="hero-title">Study smarter with <span>StudyFlow AI</span></h1>'
    '<div class="hero-sub">Meet NOVA, your Jarvis-style study companion: it explains, quizzes you, and '
    'keeps you focused with the Pomodoro timer and an optional camera check.</div>'
    "</div>",
    unsafe_allow_html=True,
)

_goals_total = len(st.session_state.todos)
_goals_done = sum(1 for t in st.session_state.todos if goal_done(t))
_today = st.session_state.history.get(today_key(), {})
_checks, _studying = _today.get("checks", 0), _today.get("studying", 0)
_score = f"{round(100 * _studying / _checks)}%" if _checks else "—"
st.markdown(
    '<div class="stats">'
    f'<div class="stat"><div class="stat-num">{st.session_state.completed}</div><div class="stat-lbl">Focus sessions today</div></div>'
    f'<div class="stat"><div class="stat-num">{st.session_state.focus_minutes} min</div><div class="stat-lbl">Time focused today</div></div>'
    f'<div class="stat"><div class="stat-num">{_goals_done}/{_goals_total}</div><div class="stat-lbl">Goals completed</div></div>'
    f'<div class="stat"><div class="stat-num">{_score}</div><div class="stat-lbl">Camera focus score</div></div>'
    "</div>",
    unsafe_allow_html=True,
)

tab_ai, tab_nova, tab_guard, tab_goals, tab_stats = st.tabs(
    ["🤖 Study AI", "💬 NOVA", "👁️ Study Guard", "✅ Goals", "📊 Progress"]
)

# ---------------------------- Study AI tab ----------------------------------
with tab_ai:
    with st.container(border=True):
        mode_label = st.radio("Study mode", list(MODES.keys()), horizontal=True)

        user_text = st.text_area(
            "Your topic or question",
            height=120,
            placeholder="e.g. Explain Newton's second law  •  Solve: a 2 kg block is pushed with a 10 N force...",
        )

        uploaded = st.file_uploader(
            "Optional: upload a photo or screenshot of a textbook problem or note",
            type=["png", "jpg", "jpeg", "webp"],
        )

        image = None
        if uploaded is not None:
            try:
                image = Image.open(uploaded)
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((1400, 1400))
                st.image(image, caption="Uploaded image", width=380)
            except Exception:  # noqa: BLE001
                image = None
                st.error("Could not read that image. Please upload a valid PNG, JPG, or WEBP file.")

        if not API_KEY:
            st.error("No API key found. Paste one in the sidebar or set `HARDCODED_API_KEY` in the code.")

        generate_clicked = st.button("✨ Generate", type="primary", disabled=not API_KEY)

    if generate_clicked:
        if not user_text.strip() and image is None:
            st.warning("Please type a topic/question or upload an image first.")
        else:
            subject = st.session_state.subject
            language = st.session_state.language
            length = LENGTHS[st.session_state.length_label]
            mode_key = MODES[mode_label]
            primary_model = selected_primary()
            prompt = (
                f"Subject: {subject}\n"
                f"Study mode: {mode_label}\n\n"
                f"Student's topic/question:\n"
                f"{user_text.strip() or '(Please see the attached image.)'}"
            )

            system_instruction = build_system_instruction(subject, mode_key, language, length)
            meta = {"subject": subject, "mode": mode_label, "language": language}
            st.session_state.last_model = None

            with st.container(border=True):
                render_chips(meta)
                thinking_slot = st.empty()
                try:
                    if mode_key == "mcq":
                        with st.spinner("Creating your practice MCQs..."):
                            mcq_set, used_model = generate_mcqs(prompt, image, system_instruction, primary_model)
                        result = {**meta, "kind": "mcq", "content": mcq_set.model_dump(), "model": used_model}
                        st.session_state.ai_result = result
                        render_mcqs(mcq_set)
                        render_footer(result)
                    else:
                        thinking_slot.markdown(TYPING_HTML, unsafe_allow_html=True)
                        holder = st.empty()
                        with holder.container():
                            text = st.write_stream(
                                stream_text(prompt, image, system_instruction, mode_key, primary_model, thinking_slot)
                            )
                        thinking_slot.empty()
                        text = text if isinstance(text, str) else str(text)
                        cleaned = trim_loop(text, loose=LOOP_STATE["cut"])
                        if LOOP_STATE["cut"] or cleaned != text:
                            cleaned += (
                                "\n\n*(The AI started repeating itself, so the answer was cut here. "
                                "Try again or pick another model in the sidebar.)*"
                            )
                            holder.markdown(cleaned)
                        result = {
                            **meta,
                            "kind": "text",
                            "content": cleaned,
                            "model": st.session_state.last_model or primary_model,
                        }
                        st.session_state.ai_result = result
                        render_footer(result)
                except Exception as exc:  # noqa: BLE001
                    thinking_slot.empty()
                    st.error(friendly_error(exc))
                    st.caption(f"Technical detail: {str(exc)[:350]}")
    elif st.session_state.ai_result:
        with st.container(border=True):
            render_stored_result(st.session_state.ai_result)

# ---------------------------- NOVA chat tab ---------------------------------
with tab_nova:
    ss = st.session_state
    with st.container(border=True):
        st.subheader("💬 NOVA")
        st.caption("Short, useful answers. NOVA knows your subject, timer and goals.")
        history_box = st.container()

        qcols = st.columns(len(QUICK_PROMPTS))
        for col, (label, text_) in zip(qcols, QUICK_PROMPTS.items()):
            col.button(label, key=f"qp_{label}", on_click=queue_chat, args=(text_,))

        with st.form("chat_form", clear_on_submit=True):
            f1, f2 = st.columns([6, 1])
            typed = f1.text_input("Message NOVA", placeholder="Ask NOVA anything...", label_visibility="collapsed")
            sent = f2.form_submit_button("➤")
        new_msg = (typed.strip() if (sent and typed) else "") or ss.pop("chat_pending", "")
        st.button("🧹 Clear chat", key="btn_clear_chat", on_click=clear_chat)

        with history_box:
            if not ss.chat and not new_msg:
                with st.chat_message("assistant"):
                    st.markdown(
                        '<span class="nova-hello">Hi, I\'m NOVA. Ask me anything, tap a quick action below, '
                        "or start a Focus session and I'll keep you on track.</span>",
                        unsafe_allow_html=True,
                    )
            for m in ss.chat:
                with st.chat_message(m["role"]):
                    st.markdown(m["content"])
            if new_msg:
                if not API_KEY:
                    st.error("No API key set. Paste one in the sidebar first.")
                else:
                    ss.chat.append({"role": "user", "content": new_msg})
                    with st.chat_message("user"):
                        st.markdown(new_msg)
                    with st.chat_message("assistant"):
                        slot = st.empty()
                        slot.markdown(TYPING_HTML, unsafe_allow_html=True)
                        holder = st.empty()
                        try:
                            with holder.container():
                                reply = st.write_stream(
                                    stream_text(chat_prompt(ss.chat), None, nova_system(), "chat", selected_primary(), slot)
                                )
                            slot.empty()
                            reply = reply if isinstance(reply, str) else str(reply)
                            cleaned = trim_loop(reply, loose=LOOP_STATE["cut"])
                            if cleaned != reply or LOOP_STATE["cut"]:
                                holder.markdown(cleaned)
                            ss.chat.append({"role": "assistant", "content": cleaned})
                            ss.chat = ss.chat[-40:]
                        except Exception as exc:  # noqa: BLE001
                            slot.empty()
                            st.error(friendly_error(exc))
                            st.caption(f"Technical detail: {str(exc)[:300]}")

# ---------------------------- Study Guard tab -------------------------------
with tab_guard:
    ss = st.session_state
    with st.container(border=True):
        st.subheader("👁️ Study Guard")
        st.caption(
            "NOVA looks at your webcam every so often while you study and nudges you if you seem distracted "
            "or away. Photos are sent to the AI service for analysis and are never saved to disk."
        )
        if cv2 is None:
            st.warning(
                "OpenCV isn't installed, so automatic webcam checks are off. Run:  "
                "`python -m pip install opencv-python-headless`  then restart the app. "
                "You can still use the manual snapshot below."
            )
        st.checkbox(
            "I understand that camera snapshots are sent to the AI provider for analysis while Study Guard is on.",
            key="guard_consent",
        )
        g1, g2 = st.columns(2)
        g1.toggle("Enable Study Guard (PC webcam)", key="guard_on",
                  disabled=not (ss.guard_consent and cv2 is not None))
        g2.toggle("Only check during Focus sessions", key="guard_only_focus")
        g3, g4 = st.columns(2)
        g3.slider("Check every (seconds)", 15, 180, step=5, key="guard_interval")
        g4.number_input("Camera number", min_value=0, max_value=5, step=1, key="guard_cam_index")
        st.toggle("Show camera preview", key="guard_preview")

        b1, b2 = st.columns(2)
        if b1.button("🎥 Test camera now", disabled=not (API_KEY and ss.guard_consent and cv2 is not None)):
            with st.spinner("NOVA is looking..."):
                try:
                    res = guard_check_webcam()
                    emoji, label, _c = GUARD_STYLE[res["state"]]
                    st.success(f"{emoji} {label}: {res['reason']}")
                except Exception as exc:  # noqa: BLE001
                    st.error(friendly_error(exc))
                    st.caption(f"Technical detail: {str(exc)[:300]}")
        if b2.button("▶ Resume Study Guard", disabled=not ss.guard_suspended):
            ss.guard_suspended = False
            ss.guard_errors = 0
            ss.guard_error = ""

    with st.container(border=True):
        _view_every = 4 if (ss.guard_on and ss.guard_consent) else None
        st.fragment(run_every=_view_every)(guard_view)()

    with st.expander("📱 On your phone, or no webcam? Take a snapshot instead"):
        st.caption("Works on any device. On a phone, camera access needs HTTPS (for example Streamlit Community Cloud).")
        shot = st.camera_input("Photo of you and your study desk", key="cam_shot")
        if shot is not None and API_KEY:
            data = shot.getvalue()
            digest = hashlib.md5(data).hexdigest()
            if digest != ss.get("last_cam_hash"):
                ss.last_cam_hash = digest
                with st.spinner("NOVA is looking..."):
                    try:
                        shot_img = Image.open(io.BytesIO(data)).convert("RGB")
                        shot_img.thumbnail((960, 960))
                        res = analyze_frame(shot_img)
                        record_guard_result(res, "snapshot")
                        emoji, label, _c = GUARD_STYLE[res["state"]]
                        st.success(f"{emoji} {label}: {res['reason']} — {res['tip']}")
                    except Exception as exc:  # noqa: BLE001
                        st.error(friendly_error(exc))
                        st.caption(f"Technical detail: {str(exc)[:300]}")

# ---------------------------- Goals tab -------------------------------------
with tab_goals:
    with st.container(border=True):
        st.subheader("Today's Study Goals")

        with st.form("todo_form", clear_on_submit=True):
            f1, f2 = st.columns([5, 1])
            new_goal = f1.text_input(
                "New goal",
                placeholder="e.g. Physics: Chapter 4 – Work & Energy",
                label_visibility="collapsed",
            )
            added = f2.form_submit_button("➕ Add")

        if added and new_goal.strip():
            st.session_state.todos.append(
                {"id": st.session_state.todo_next_id, "text": new_goal.strip(), "done": False}
            )
            st.session_state.todo_next_id += 1

        todos = st.session_state.todos
        if not todos:
            st.info("No goals yet. Add today's study topics above.")
        else:
            for item in todos:
                key = f"todo_{item['id']}"
                is_done = goal_done(item)
                label = f"~~{item['text']}~~" if is_done else item["text"]
                row1, row2 = st.columns([10, 1])
                item["done"] = row1.checkbox(label, value=item["done"], key=key)
                row2.button(
                    "🗑️",
                    key=f"del_{item['id']}",
                    on_click=delete_todo,
                    args=(item["id"],),
                    help="Remove this goal",
                )

            done_count = sum(1 for t in todos if t["done"])
            st.progress(done_count / len(todos), text=f"{done_count} of {len(todos)} goals completed")
            st.button("Clear completed", on_click=clear_completed)

    with st.container(border=True):
        st.text_area("📝 Scratchpad", key="notes", height=140,
                     placeholder="Formulas to remember, questions for your teacher, quick notes...")

# ---------------------------- Progress tab ----------------------------------
with tab_stats:
    ss = st.session_state
    hist = ss.history
    days = [date.today() - timedelta(days=i) for i in range(6, -1, -1)]
    mins = [int(hist.get(d.isoformat(), {}).get("minutes", 0)) for d in days]
    labels = [d.isoformat() for d in days]
    total_sessions = sum(int(v.get("sessions", 0)) for v in hist.values())
    total_minutes = sum(int(v.get("minutes", 0)) for v in hist.values())
    week_checks = sum(int(hist.get(d.isoformat(), {}).get("checks", 0)) for d in days)
    week_study = sum(int(hist.get(d.isoformat(), {}).get("studying", 0)) for d in days)
    with st.container(border=True):
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("🔥 Day streak", compute_streak(hist))
        m2.metric("🍅 Total sessions", total_sessions)
        m3.metric("⏱️ Total focus", f"{total_minutes // 60}h {total_minutes % 60}m")
        m4.metric("👁️ Focus score (7d)", f"{round(100 * week_study / week_checks)}%" if week_checks else "—")
        st.markdown("**Focus minutes, last 7 days**")
        chart = pd.DataFrame({"Focus minutes": mins}, index=labels) if pd is not None else {"Focus minutes": mins}
        st.bar_chart(chart)
        st.caption("Your progress, goals and notes are saved on this computer in studyflow_data.json.")

st.markdown('<div class="app-footer">StudyFlow AI · built with Streamlit</div>', unsafe_allow_html=True)

persist()
