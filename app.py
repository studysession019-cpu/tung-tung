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

try:  # time zones (pandas installs tzdata on Windows)
    from zoneinfo import ZoneInfo, available_timezones
except Exception:  # noqa: BLE001
    ZoneInfo = None
    available_timezones = None

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
load_dotenv(Path(__file__).resolve().parent / ".env")
load_dotenv()

def _truthy(v) -> bool:
    return str(v or "").strip().lower() in ("1", "true", "yes", "on")


def _secret(name: str) -> str:
    """Read a setting from Streamlit secrets, then environment variables / .env."""
    try:
        v = st.secrets.get(name)
    except Exception:  # noqa: BLE001
        v = None
    return str(v or os.getenv(name) or "").strip().strip('"').strip("'")


# PUBLIC_MODE=1 is for a shared online deployment: nothing is saved on the server and every visitor
# must bring their own AI key (unless STUDYFLOW_ALLOW_SHARED_KEY=1 lets them use the server's key).
_ON_CLOUD = Path(__file__).resolve().as_posix().startswith("/mount/src")  # Streamlit Community Cloud
PUBLIC_MODE = _truthy(_secret("STUDYFLOW_PUBLIC")) or (_ON_CLOUD and _secret("STUDYFLOW_PUBLIC") == "")
ALLOW_SHARED_KEY = _truthy(_secret("STUDYFLOW_ALLOW_SHARED_KEY"))
SERVER_KEY = _secret("GROQ_API_KEY") or _secret("GEMINI_API_KEY")
API_KEY = SERVER_KEY if (not PUBLIC_MODE or ALLOW_SHARED_KEY) else ""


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

# ----------------------------------------------------------------------------
# Languages, constants and interface text (translated on demand into any language)
# ----------------------------------------------------------------------------
ANSWER_LANGS = {
    "English": "English", "Bangla": "বাংলা", "Hindi": "हिन्दी", "Urdu": "اردو", "Arabic": "العربية",
    "Spanish": "Español", "French": "Français", "Portuguese": "Português", "German": "Deutsch",
    "Italian": "Italiano", "Russian": "Русский", "Turkish": "Türkçe", "Indonesian": "Bahasa Indonesia",
    "Malay": "Bahasa Melayu", "Chinese (Simplified)": "简体中文", "Japanese": "日本語", "Korean": "한국어",
    "Vietnamese": "Tiếng Việt", "Thai": "ไทย", "Filipino": "Filipino", "Swahili": "Kiswahili",
    "Persian": "فارسی", "Tamil": "தமிழ்", "Nepali": "नेपाली", "Polish": "Polski", "Dutch": "Nederlands",
}
LANG_BCP47 = {
    "English": "en-US", "Bangla": "bn-BD", "Hindi": "hi-IN", "Urdu": "ur-PK", "Arabic": "ar-SA",
    "Spanish": "es-ES", "French": "fr-FR", "Portuguese": "pt-BR", "German": "de-DE", "Italian": "it-IT",
    "Russian": "ru-RU", "Turkish": "tr-TR", "Indonesian": "id-ID", "Malay": "ms-MY",
    "Chinese (Simplified)": "zh-CN", "Japanese": "ja-JP", "Korean": "ko-KR", "Vietnamese": "vi-VN",
    "Thai": "th-TH", "Filipino": "fil-PH", "Swahili": "sw-KE", "Persian": "fa-IR", "Tamil": "ta-IN",
    "Nepali": "ne-NP", "Polish": "pl-PL", "Dutch": "nl-NL",
}
RTL_LANGS = {"Arabic", "Urdu", "Persian"}

SUBJECTS = ["Physics", "Chemistry", "Math", "ICT", "Biology", "General"]
MODE_IDS = ["explain", "notes", "mcq", "solve"]
MODE_EMOJI = {"explain": "💡", "notes": "📝", "mcq": "🎯", "solve": "🧩"}
LENGTH_IDS = ["quick", "standard", "deep"]
GUARD_SOURCES = ["browser", "webcam"]

UI_EN = {
    # --- sidebar / connection ---
    "connect_ai": "🔑 Connect AI",
    "paste_key": "Paste your API key",
    "paste_key_help": "Groq keys start with gsk_, Gemini keys start with AIza or AQ. The key stays in this browser session only.",
    "key_set": "AI connected ({provider})",
    "key_missing": "No AI key yet. Paste one above to unlock the AI features.",
    "get_key_groq": "Get a free Groq key",
    "get_key_gemini": "Get a free Gemini key",
    "model_groq": "🤖 AI model (Groq)",
    "model_gemini": "🤖 AI model (Gemini)",
    "model_hint": "If a model is unavailable or rate-limited, the app automatically tries the next one.",
    "test_conn": "🔌 Test connection",
    "contacting": "Contacting the AI service...",
    "connected_via": "Connected via {model} ✓",
    "conn_failed": "Could not connect.",
    "level": "Level",
    "lvl0": "Rookie", "lvl1": "Learner", "lvl2": "Scholar", "lvl3": "Brainiac",
    "lvl4": "Master", "lvl5": "Genius", "lvl6": "Legend",
    "xp_next": "{xp} XP · next level at {nxt}",
    "xp_max": "{xp} XP · maximum level reached",
    "timer_preset": "Timer preset",
    "p_Focus": "Focus", "p_Short Break": "Short Break", "p_Long Break": "Long Break",
    "customize": "⚙️ Customize durations",
    "dur_label": "{name} (minutes)",
    "start": "▶ Start", "pause": "⏸ Pause", "reset": "↺ Reset",
    "sessions_total": "✅ Total Completed Study Sessions",
    "st_running": "RUNNING", "st_done": "DONE", "st_paused": "PAUSED", "st_ready": "READY",
    "guard_head": "👁️ STUDY GUARD",
    "settings": "🎛️ Study settings",
    "subject": "Subject",
    "subj_Physics": "Physics", "subj_Chemistry": "Chemistry", "subj_Math": "Math",
    "subj_ICT": "ICT", "subj_Biology": "Biology", "subj_General": "General",
    "answer_lang": "Answer language",
    "keep_terms": "Keep scientific terms in English",
    "answer_len": "Answer length",
    "len_quick": "⚡ Quick & sharp", "len_standard": "📘 Standard", "len_deep": "🔬 Deep dive",
    "timezone": "Time zone",
    "tz_help": "Pick your time zone so your streaks reset at your own midnight.",
    "daily_goal": "Daily focus goal (minutes)",
    "voice": "🔊 NOVA voice alerts",
    "sounds": "🎧 Focus sounds",
    "snd_brown": "Brown noise", "snd_rain": "Rain", "snd_off": "Off",
    "msg_focus_done": "🎉 Focus session complete! Time for a break.",
    "msg_break_done": "⏰ Break is over. Ready to focus again?",
    # --- hero / dashboard ---
    "hero_badge": "✨ Powered by {provider}",
    "hero_title_a": "Study smarter with",
    "hero_title_b": "StudyFlow AI",
    "hero_sub": "Meet NOVA, your Jarvis-style study companion: it explains, quizzes you, and keeps you focused with the Pomodoro timer and an optional camera check.",
    "next_exam": "📅 {name}: {days} days left",
    "exam_today": "📅 {name}: today!",
    "stat_sessions": "Focus sessions today",
    "stat_time": "Time focused today",
    "stat_goals": "Goals completed",
    "stat_score": "Camera focus score",
    "daily_progress": "Daily goal: {done} of {goal} min",
    "tab_ai": "🤖 Study AI", "tab_nova": "💬 NOVA", "tab_guard": "👁️ Study Guard",
    "tab_goals": "✅ Goals", "tab_cards": "🃏 Flashcards", "tab_stats": "📊 Progress",
    "ob_title": "👋 Welcome to StudyFlow AI",
    "ob_body": "The timer, goals, flashcards and progress work right away. To unlock the AI tutor, NOVA and the camera guard, connect a free AI key in the sidebar under 🔑 Connect AI.",
    "ob_steps": "1. Create a free key: {groq} or {gemini}\n2. Paste it in the sidebar\n3. Start studying!",
    # --- study AI ---
    "mode_label": "Study mode",
    "mode_explain": "Explain Concept Simply",
    "mode_notes": "Generate Bullet-Point Notes",
    "mode_mcq": "Create 5 Practice MCQs",
    "mode_solve": "Solve Doubt / Step-by-Step Solution",
    "q_label": "Your topic or question",
    "q_placeholder": "e.g. Explain Newton's second law  •  Solve: a 2 kg block is pushed with a 10 N force...",
    "upload_label": "Optional: upload a photo or screenshot of a textbook problem or note",
    "uploaded_caption": "Uploaded image",
    "img_error": "Could not read that image. Please upload a valid PNG, JPG, or WEBP file.",
    "need_key": "Connect an AI key in the sidebar first (🔑 Connect AI).",
    "generate": "✨ Generate",
    "need_input": "Please type a topic/question or upload an image first.",
    "making_mcq": "Creating your practice MCQs...",
    "answered_by": "Answered by {model}",
    "save_md": "⬇ Save as Markdown",
    "show_answer": "Show answer & explanation",
    "correct_answer": "Correct answer: {letter}. {option}",
    "tech_detail": "Technical detail: {detail}",
    "cut_note": "(The AI started repeating itself, so the answer was cut here. Try again or pick another model in the sidebar.)",
    # --- NOVA ---
    "nova_title": "💬 NOVA",
    "nova_caption": "Short, useful answers. NOVA knows your subject, timer and goals.",
    "nova_hello": "Hi, I'm NOVA. Ask me anything, tap a quick action, or start a Focus session and I'll keep you on track.",
    "qp_quiz": "🎯 Quiz me", "qp_plan": "🗓️ Plan 25 min", "qp_motivate": "💪 Motivate me", "qp_tip": "🧠 Study tip",
    "qp_quiz_text": "Quiz me on my current subject. Ask one question at a time.",
    "qp_plan_text": "Plan my next 25-minute focus session using my goals.",
    "qp_motivate_text": "I'm low on energy. Give me a quick, real motivation boost.",
    "qp_tip_text": "Give me one high-impact study technique for my subject, in 3 lines.",
    "nova_placeholder": "Ask NOVA anything...",
    "clear_chat": "🧹 Clear chat",
    # --- Study Guard ---
    "gt_title": "👁️ Study Guard",
    "gt_caption": "NOVA looks at your camera every so often while you study and nudges you if you seem distracted or away. Photos are sent to the AI service for analysis and are never saved to disk.",
    "cam_source": "Camera source",
    "src_browser": "🌐 Browser camera (PC + phone)",
    "src_pc": "💻 PC webcam (OpenCV)",
    "src_help": "The browser camera works on PC and phone. The PC webcam option uses OpenCV on the computer running the app.",
    "cv_warn": "OpenCV isn't installed, so the PC webcam option is off. Run: python -m pip install opencv-python-headless then restart the app, or use the Browser camera.",
    "consent": "I understand that camera snapshots are sent to the AI provider for analysis while Study Guard is on.",
    "enable_guard": "Enable Study Guard",
    "only_focus": "Only check during Focus sessions",
    "check_every": "Check every (seconds)",
    "cam_number": "Camera number",
    "show_preview": "Show camera preview",
    "test_pc": "🎥 Test PC webcam now",
    "looking": "NOVA is looking...",
    "resume_guard": "▶ Resume Study Guard",
    "browser_cam": "🌐 Browser camera",
    "browser_cam_caption": "Allow camera access when your browser asks. Keep this page open while you study.",
    "comp_missing": "The live browser camera isn't available in this Streamlit version. Use the snapshot option below.",
    "cam_waiting": "Camera is on. NOVA will start checking when you start a Focus session.",
    "snap_title": "📱 On your phone, or no webcam? Take a snapshot instead",
    "snap_caption": "Works on any device. On a phone, camera access needs HTTPS (for example Streamlit Community Cloud).",
    "snap_label": "Photo of you and your study desk",
    "last_check": "Last check · {time}",
    "no_preview": "No camera preview yet.",
    "focus_score_today": "Focus score today",
    "focus_score_help": "Share of today's checks where NOVA saw you studying.",
    "col_time": "Time", "col_state": "State", "col_why": "Why", "col_tip": "Tip",
    "g_off_title": "⭕ Off",
    "g_off_sub": "Turn on Study Guard in the 👁️ tab and NOVA will check your focus.",
    "g_needs_cv": "⚠️ Needs OpenCV",
    "g_needs_cv_sub": "Run: python -m pip install opencv-python-headless",
    "g_paused": "⏸ Paused after errors",
    "g_paused_sub": "Open the 👁️ tab and press Resume.",
    "g_wait": "⏳ Waiting",
    "g_wait_sub": "Start a Focus session and NOVA will start watching.",
    "g_look": "👀 Looking for you...",
    "g_look_sub": "First check is coming up.",
    "g_studying": "Studying", "g_distracted": "Distracted", "g_away": "Away from desk", "g_unclear": "Can't tell",
    "g_away_line": "I can't see you at your desk. Come back and let's finish this focus session.",
    "g_focus_check": "Focus check.",
    "g_default_tip": "Let's get back to the task.",
    # --- goals / exams ---
    "goals_title": "Today's Study Goals",
    "goal_label": "New goal",
    "goal_placeholder": "e.g. Physics: Chapter 4 – Work & Energy",
    "add": "➕ Add",
    "no_goals": "No goals yet. Add today's study topics above.",
    "goals_progress": "{done} of {total} goals completed",
    "clear_done": "Clear completed",
    "remove_goal": "Remove this goal",
    "scratchpad": "📝 Scratchpad",
    "scratch_ph": "Formulas to remember, questions for your teacher, quick notes...",
    "exams_title": "📅 Exam countdown",
    "exam_name": "Exam name",
    "exam_name_ph": "e.g. Physics final",
    "exam_date": "Exam date",
    "no_exams": "No exams added yet.",
    "days_left": "{days} days left",
    "exam_is_today": "Today!",
    "exam_passed": "Passed",
    "remove": "Remove",
    # --- flashcards ---
    "fc_title": "🃏 Flashcards",
    "fc_caption": "AI makes the cards; spaced repetition shows them again right before you would forget.",
    "fc_topic": "Topic for new cards",
    "fc_topic_ph": "e.g. Photosynthesis",
    "fc_count": "How many cards",
    "fc_generate": "✨ Generate cards",
    "fc_from_notes": "📝 From my scratchpad",
    "fc_making": "Making flashcards...",
    "fc_made": "Added {n} new cards.",
    "fc_fail": "Couldn't make cards: {err}",
    "fc_empty_topic": "Type a topic first.",
    "fc_total": "Total", "fc_due": "Due today", "fc_mastered": "Mastered",
    "fc_show": "Show answer",
    "fc_got": "✅ Got it", "fc_again": "🔁 Again",
    "fc_done": "🎉 Nothing due right now. Come back later or add more cards.",
    "fc_add_manual": "Add a card yourself",
    "fc_front": "Front (question)",
    "fc_back": "Back (answer)",
    "fc_delete_all": "🗑️ Delete all cards",
    "fc_no_cards": "No cards yet. Generate some above.",
    # --- progress ---
    "pr_streak": "🔥 Day streak",
    "pr_sessions": "🍅 Total sessions",
    "pr_total": "⏱️ Total focus",
    "pr_score7": "👁️ Focus score (7d)",
    "pr_chart": "Focus minutes, last 7 days",
    "pr_saved_local": "Your progress, goals and notes are saved on this computer in studyflow_data.json.",
    "pr_saved_public": "This is a shared server, so nothing is stored here. Use Export to keep your data.",
    "pr_xp": "⭐ Level and XP",
    "pr_badges": "🏅 Achievements",
    "ach_first": "First session", "ach_hour": "1 hour focused", "ach_streak3": "3-day streak",
    "ach_streak7": "7-day streak", "ach_marathon": "2-hour day", "ach_sharp": "Laser focus (80%+)",
    "ach_goals10": "10 goals done", "ach_legend": "Legend",
    "pr_export": "⬇ Export my data",
    "pr_import": "⬆ Import a backup",
    "import_ok": "Backup imported ✓",
    "import_fail": "That file isn't a valid StudyFlow backup.",
    # --- errors ---
    "err_rate": "Rate limit reached on every model (free-tier limits). Wait a minute and try again, or try again later if the daily limit is used up.",
    "err_key_groq": "The Groq API key was rejected. Create a new key at console.groq.com/keys and paste it into the sidebar.",
    "err_key": "The API key was rejected or lacks permission.",
    "err_key_aq": " Your key starts with AQ., which is a Vertex AI express-mode key. Use a free Groq or AI Studio key instead.",
    "err_404": "None of the models were available for your key right now. Click Test connection in the sidebar.",
    "err_503": "The AI service is temporarily overloaded. Please try again in a moment.",
    "err_loop": "The AI got stuck repeating itself on every model. Please try again or rephrase the question.",
    "err_generic": "Something went wrong: {msg}",
    # --- camera facing / key setup / diagnostics ---
    "cam_facing_label": "Which camera?",
    "cam_front": "🤳 Front camera",
    "cam_back": "📷 Back camera",
    "cam_start": "Start camera",
    "cam_switch": "🔄 Switch",
    "cam_on": "Camera on. NOVA checks every {s} seconds.",
    "cam_blocked": "Camera blocked ({e}). Allow camera access for this site, then press Start camera.",
    "cam_https": "The camera needs HTTPS (or http://localhost on this computer).",
    "paste_key_main": "Paste your free API key here",
    "key_session_only": "This key is only used for this session.",
    "save_key": "💾 Remember on this computer",
    "key_saved": "Saved. The key will load automatically next time.",
    "key_save_fail": "Couldn't save the key file: {err}",
    "diag_btn": "🩺 Run AI check",
    "diag_running": "Checking the AI connection...",
    # --- study agent ---
    "tab_agent": "🛰️ Agent",
    "ag_head": "🛰️ STUDY AGENT",
    "ag_idle": "Watching quietly. I'll speak up when something matters.",
    "ag_caption": "Your agent watches your timer, goals, cards and camera, and evolves as you level up.",
    "ag_name1": "NOVA Scout", "ag_name2": "NOVA Cadet", "ag_name3": "NOVA Tutor", "ag_name4": "NOVA Analyst",
    "ag_name5": "NOVA Mentor", "ag_name6": "NOVA Strategist", "ag_name7": "NOVA Prime",
    "ag_level_line": "Level {n} · {title}",
    "ag_next_form": "Evolves into {emoji} {name} at level {n}.",
    "ag_max_form": "Fully evolved. You are a Legend. 👑",
    "ag_abilities": "Abilities",
    "ag_locked": "unlocks at level {n}",
    "ab_watcher": "Watcher: cheers you on and warns you when you drift",
    "ab_planner": "Planner: builds your plan for the day",
    "ab_quizmaster": "Quizmaster: quick quizzes on demand",
    "ab_analyst": "Analyst: reads your focus data",
    "ab_coach": "Coach: weekly review and streak protection",
    "ab_strategist": "Strategist: exam battle plans",
    "ab_autopilot": "Autopilot: writes a recap after every session",
    "ag_btn_plan": "📋 Plan my day",
    "ag_btn_quiz": "🎯 Quiz me now",
    "ag_btn_report": "📈 Analyze my focus",
    "ag_btn_review": "🗓️ Weekly review",
    "ag_btn_battle": "⚔️ Exam battle plan",
    "ag_btn_recap": "🧾 Recap now",
    "ag_autopilot": "Autopilot: write a recap after every session",
    "ag_no_exam": "Add an exam in the Goals tab first.",
    "ag_report_ready": "Report ready: {title}",
    "ag_feed": "Live feed",
    "ag_feed_empty": "I'm watching. I'll speak up when something matters.",
    "ag_half": "Halfway through this session. Keep going.",
    "ag_five": "5 minutes left. Finish strong.",
    "ag_nudge": "Ready to start? Your next goal: {goal}",
    "ag_cards": "{n} flashcards are waiting for you.",
    "ag_exam": "{name} is in {days} days, and you still have {left} focus minutes to reach today's goal.",
    "ag_goal_done": "Daily goal reached. Excellent work!",
    "ag_dip": "Your camera focus score today is {pct}%. Try shorter 15-minute sessions with one clear target.",
    "ag_streak": "Your {days}-day streak ends tonight unless you finish a session.",
    "ag_session_done": "Session {n} done. {minutes} minutes focused today.",
    "ag_long_break": "Four sessions in a row. Take a long break.",
    "ag_levelup": "LEVEL UP! You are level {level}: {title}. Your agent evolved into {agent}.",
    "ag_guard_distracted": "I noticed you drifted: {reason}",
    "ag_guard_away": "I can't see you at your desk.",
    "ag_back": "Welcome back. Nice recovery.",
    "min_short": "min",
    "footer": "StudyFlow AI · built with Streamlit",
}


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

    /* Study agent */
    .agent-card { padding: .7rem .9rem; border-radius: 16px; margin-bottom: .5rem; border: 1px solid rgba(255,255,255,.1);
        background: linear-gradient(145deg, rgba(53,208,186,.10), rgba(139,124,255,.10)); }
    .agent-top { display: flex; gap: .7rem; align-items: center; }
    .agent-emoji { font-size: 1.9rem; }
    .agent-name { font-family: 'Space Grotesk', sans-serif; font-weight: 700; }
    .agent-name.big { font-size: 1.6rem; }
    .agent-lvl { opacity: .65; font-size: .8rem; }
    .agent-msg { margin-top: .55rem; font-size: .85rem; opacity: .92; }
    .agent-hero { display: flex; gap: 1rem; align-items: center; }
    .agent-big { font-size: 3.6rem; line-height: 1; animation: floaty 3s ease-in-out infinite; }
    @keyframes floaty { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-6px); } }

    /* Level card, flashcards, badges */
    .level-card { padding: .7rem .9rem; border-radius: 16px; margin: .6rem 0 .8rem 0;
        background: linear-gradient(145deg, rgba(139,124,255,.14), rgba(53,208,186,.08)); border: 1px solid rgba(255,255,255,.1); }
    .level-name { font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: .98rem; }
    .xpbar { height: 8px; border-radius: 99px; background: rgba(255,255,255,.1); overflow: hidden; margin: .5rem 0 .3rem 0; }
    .xpbar div { height: 100%; background: linear-gradient(90deg, #8b7cff, #35d0ba); border-radius: 99px; transition: width .6s ease; }
    .level-sub { opacity: .6; font-size: .76rem; }
    .flash { padding: 1.4rem 1.2rem; border-radius: 18px; text-align: center; margin: .6rem 0 .8rem 0;
        background: linear-gradient(145deg, rgba(139,124,255,.16), rgba(255,255,255,.04));
        border: 1px solid rgba(139,124,255,.3); animation: fadeUp .35s ease both; }
    .flash-q { font-size: 1.25rem; font-weight: 700; }
    .flash-a { margin-top: .9rem; padding-top: .9rem; border-top: 1px dashed rgba(255,255,255,.2); font-size: 1.05rem; color: #8ae9da; }
    .chip.locked { opacity: .35; filter: grayscale(1); }
    .hero-badge.exam { margin-left: .5rem; background: rgba(255,184,107,.14); border-color: rgba(255,184,107,.4); color: #ffd7a6; }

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
# ----------------------------------------------------------------------------
# Interface translation engine (any language, translated once and cached)
# ----------------------------------------------------------------------------
def t(key: str, **kw) -> str:
    ss = st.session_state
    text = (ss.get("ui_strings") or {}).get(key) or UI_EN.get(key, key)
    if kw:
        try:
            return text.format(**kw)
        except Exception:  # noqa: BLE001
            try:
                return UI_EN.get(key, key).format(**kw)
            except Exception:  # noqa: BLE001
                return text
    return text


@st.cache_resource
def ui_cache() -> dict:
    return {}


def translate_ui(lang: str):
    """Translate every interface string into `lang` with the AI. Returns None if it fails."""
    keys = list(UI_EN.keys())
    system = (
        f"You are a professional app localizer. Translate the JSON values from English into {lang}. "
        "Return ONLY a JSON object with exactly the same keys. Keep emojis, markdown (**bold**), line breaks and "
        "{placeholders} exactly as they are. Keep these names unchanged: StudyFlow AI, NOVA, Pomodoro, Groq, "
        "Gemini, OpenCV, Streamlit, XP. Keep every translation short and natural for a mobile app."
    )
    out = {}
    for i in range(0, len(keys), 55):
        chunk = {k: UI_EN[k] for k in keys[i : i + 55]}
        try:
            data = vision_json(json.dumps(chunk, ensure_ascii=False), None, system)
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(data, dict):
            continue
        for k, en in chunk.items():
            v = data.get(k)
            if (
                isinstance(v, str)
                and v.strip()
                and set(re.findall(r"\{\w+\}", v)) == set(re.findall(r"\{\w+\}", en))
            ):
                out[k] = v.strip()
    return out if len(out) >= len(keys) * 0.6 else None


def ensure_ui() -> None:
    """Load (or create) the translated interface for the chosen language."""
    ss = st.session_state
    lang = ss.get("ui_lang", "English")
    if lang == "English":
        ss.ui_strings = {}
        return
    cache = ui_cache()
    if lang in cache:
        ss.ui_strings = cache[lang]
        return
    ss.ui_strings = {}
    sig = (lang, API_KEY[-6:])
    if not API_KEY or ss.get("ui_tried") == sig:
        return
    ss.ui_tried = sig
    with st.spinner("🌐 Translating the interface..."):
        translated = translate_ui(lang)
    if translated:
        cache[lang] = translated
        ss.ui_strings = translated


# ----------------------------------------------------------------------------
# Time zones, persistence and state
# ----------------------------------------------------------------------------
LOCAL_TZ = "Local (server) time"
DATA_FILE = Path(__file__).resolve().parent / "studyflow_data.json"
EMPTY_DAY = {"sessions": 0, "minutes": 0, "checks": 0, "studying": 0, "goals": 0, "reviews": 0}


@st.cache_resource
def tz_options() -> list:
    try:
        return [LOCAL_TZ] + sorted(available_timezones())
    except Exception:  # noqa: BLE001
        return [LOCAL_TZ]


def now_local() -> datetime:
    name = st.session_state.get("tz_name", LOCAL_TZ)
    if name and name != LOCAL_TZ and ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo(name))
        except Exception:  # noqa: BLE001
            pass
    return datetime.now()


def today_date() -> date:
    return now_local().date()


def today_key() -> str:
    return today_date().isoformat()


def load_data() -> dict:
    if PUBLIC_MODE:
        return {}
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def bump_history(**kw) -> None:
    day = st.session_state.history.setdefault(today_key(), dict(EMPTY_DAY))
    for k, v in kw.items():
        day[k] = day.get(k, 0) + v


def export_payload() -> dict:
    ss = st.session_state
    return {
        "app": "StudyFlow AI",
        "version": 3,
        "todos": ss.todos,
        "todo_next_id": ss.todo_next_id,
        "history": ss.history,
        "notes": ss.get("notes", ""),
        "cards": ss.cards,
        "card_next_id": ss.card_next_id,
        "exams": ss.exams,
        "durations": {n: int(ss[f"dur_{n}"]) for n in PRESETS},
        "settings": {
            "ui_lang": ss.ui_lang,
            "language": ss.language,
            "keep_terms": bool(ss.keep_terms),
            "tz_name": ss.tz_name,
            "daily_goal": int(ss.daily_goal),
        },
    }


def persist() -> None:
    """Auto-save on a personal computer. On a shared (public) server nothing is written."""
    if PUBLIC_MODE:
        return
    try:
        text = json.dumps(export_payload(), ensure_ascii=False, indent=1)
        if text != st.session_state.get("_last_saved"):
            DATA_FILE.write_text(text, encoding="utf-8")
            st.session_state["_last_saved"] = text
    except Exception:  # noqa: BLE001
        pass


def apply_data(d: dict) -> None:
    """Load saved/imported data into the session (call before widgets exist or from a callback)."""
    ss = st.session_state
    if not isinstance(d, dict):
        raise ValueError("not a backup")
    if isinstance(d.get("history"), dict):
        ss.history = {
            str(k): {kk: int(vv) for kk, vv in v.items() if isinstance(vv, (int, float))}
            for k, v in d["history"].items()
            if isinstance(v, dict)
        }
    if isinstance(d.get("todos"), list):
        for k in [k for k in list(ss.keys()) if str(k).startswith("todo_") and str(k)[5:].isdigit()]:
            del ss[k]
        todos = []
        for item in d["todos"]:
            if isinstance(item, dict) and "id" in item and "text" in item:
                try:
                    todos.append({"id": int(item["id"]), "text": str(item["text"])[:300],
                                  "done": bool(item.get("done")), "xp": bool(item.get("xp"))})
                except Exception:  # noqa: BLE001
                    continue
        ss.todos = todos
        try:
            wanted = int(d.get("todo_next_id", 1) or 1)
        except Exception:  # noqa: BLE001
            wanted = 1
        ss.todo_next_id = max([wanted] + [x["id"] + 1 for x in todos])
    if "notes" in d:
        ss.notes = str(d.get("notes") or "")
    if isinstance(d.get("cards"), list):
        cards = []
        for c in d["cards"]:
            if isinstance(c, dict) and c.get("front") and c.get("back"):
                try:
                    cards.append({
                        "id": int(c.get("id", len(cards) + 1)), "front": str(c["front"])[:300],
                        "back": str(c["back"])[:600], "box": min(5, max(1, int(c.get("box", 1)))),
                        "due": str(c.get("due") or today_key()), "seen": int(c.get("seen", 0)),
                        "subject": str(c.get("subject", "")),
                    })
                except Exception:  # noqa: BLE001
                    continue
        ss.cards = cards
        ss.card_next_id = max([int(d.get("card_next_id", 1) or 1)] + [c["id"] + 1 for c in cards])
    if isinstance(d.get("exams"), list):
        ss.exams = [
            {"name": str(e["name"])[:80], "date": str(e["date"])}
            for e in d["exams"]
            if isinstance(e, dict) and e.get("name") and e.get("date")
        ]
    if isinstance(d.get("durations"), dict):
        for name in PRESETS:
            try:
                ss[f"dur_{name}"] = min(max(int(d["durations"].get(name, PRESETS[name])), 1), 180)
            except Exception:  # noqa: BLE001
                pass
    s = d.get("settings") if isinstance(d.get("settings"), dict) else {}
    if s.get("ui_lang") in ANSWER_LANGS:
        ss.ui_lang = s["ui_lang"]
    if s.get("language") in ANSWER_LANGS:
        ss.language = s["language"]
    if "keep_terms" in s:
        ss.keep_terms = bool(s["keep_terms"])
    if isinstance(s.get("tz_name"), str) and s["tz_name"] in tz_options():
        ss.tz_name = s["tz_name"]
    try:
        if "daily_goal" in s:
            ss.daily_goal = min(max(int(s["daily_goal"]), 10), 720)
    except Exception:  # noqa: BLE001
        pass


def do_import() -> None:
    """File-uploader callback: import a StudyFlow backup."""
    ss = st.session_state
    f = ss.get("import_file")
    if f is None:
        return
    try:
        apply_data(json.loads(f.getvalue().decode("utf-8")))
        ss.import_msg = "ok"
    except Exception:  # noqa: BLE001
        ss.import_msg = "fail"


def compute_streak(history: dict) -> int:
    d = today_date()
    if history.get(d.isoformat(), {}).get("sessions", 0) == 0:
        d -= timedelta(days=1)
    streak = 0
    while history.get(d.isoformat(), {}).get("sessions", 0) > 0:
        streak += 1
        d -= timedelta(days=1)
    return streak


# ----------------------------------------------------------------------------
# XP, levels, achievements, exams, flashcards
# ----------------------------------------------------------------------------
LEVELS = [(0, "lvl0"), (100, "lvl1"), (300, "lvl2"), (700, "lvl3"), (1500, "lvl4"), (3000, "lvl5"), (6000, "lvl6")]
ACHIEVEMENT_IDS = [("first", "🚀"), ("hour", "⏱️"), ("streak3", "🔥"), ("streak7", "🌋"),
                   ("marathon", "🏃"), ("sharp", "🎯"), ("goals10", "✅"), ("legend", "👑")]
BOX_DAYS = {1: 0, 2: 1, 3: 3, 4: 7, 5: 14}


def day_xp(day: dict) -> int:
    return (int(day.get("minutes", 0)) * 2 + int(day.get("sessions", 0)) * 20 + int(day.get("studying", 0)) * 3
            + int(day.get("goals", 0)) * 10 + int(day.get("reviews", 0)) * 2)


def total_xp(history: dict) -> int:
    return sum(day_xp(d) for d in history.values())


def level_info(xp: int):
    idx = 0
    for i, (need, _k) in enumerate(LEVELS):
        if xp >= need:
            idx = i
    cur = LEVELS[idx][0]
    nxt = LEVELS[idx + 1][0] if idx + 1 < len(LEVELS) else None
    frac = 1.0 if nxt is None else (xp - cur) / (nxt - cur)
    return idx, LEVELS[idx][1], nxt, max(0.0, min(1.0, frac))


def achievement_state(history: dict) -> dict:
    days = list(history.values())
    sessions = sum(int(d.get("sessions", 0)) for d in days)
    minutes = sum(int(d.get("minutes", 0)) for d in days)
    best_day = max([int(d.get("minutes", 0)) for d in days] or [0])
    goals = sum(int(d.get("goals", 0)) for d in days)
    checks = sum(int(d.get("checks", 0)) for d in days)
    studying = sum(int(d.get("studying", 0)) for d in days)
    streak = compute_streak(history)
    return {
        "first": sessions >= 1, "hour": minutes >= 60, "streak3": streak >= 3, "streak7": streak >= 7,
        "marathon": best_day >= 120, "sharp": checks >= 10 and studying / checks >= 0.8,
        "goals10": goals >= 10, "legend": total_xp(history) >= 6000,
    }


def nearest_exam():
    best = None
    for e in st.session_state.exams:
        try:
            days = (date.fromisoformat(e["date"]) - today_date()).days
        except Exception:  # noqa: BLE001
            continue
        if days >= 0 and (best is None or days < best[1]):
            best = (e["name"], days)
    return best


def add_exam(name: str, when: date) -> None:
    st.session_state.exams.append({"name": name.strip()[:80], "date": when.isoformat()})
    st.session_state.exams.sort(key=lambda e: e["date"])


def delete_exam(index: int) -> None:
    if 0 <= index < len(st.session_state.exams):
        del st.session_state.exams[index]


def due_cards() -> list:
    td = today_key()
    due = [c for c in st.session_state.cards if c.get("due", td) <= td]
    return sorted(due, key=lambda c: (c.get("seen", 0), c["id"]))


def add_card(front: str, back: str, subject: str = "") -> None:
    ss = st.session_state
    ss.cards.append({"id": ss.card_next_id, "front": front.strip(), "back": back.strip(), "box": 1,
                     "due": today_key(), "seen": 0, "subject": subject})
    ss.card_next_id += 1


def reveal_card() -> None:
    st.session_state.card_show = True


def rate_card(card_id: int, ok: bool) -> None:
    ss = st.session_state
    for c in ss.cards:
        if c["id"] == card_id:
            c["box"] = min(5, c["box"] + 1) if ok else 1
            c["due"] = (today_date() + timedelta(days=BOX_DAYS[c["box"]])).isoformat()
            c["seen"] = c.get("seen", 0) + 1
            break
    ss.card_show = False
    bump_history(reviews=1)


def delete_all_cards() -> None:
    st.session_state.cards = []
    st.session_state.card_show = False


def generate_cards(topic: str, n: int) -> int:
    ss = st.session_state
    terms = " but keep scientific terms in English" if (ss.keep_terms and ss.language != "English") else ""
    system = (
        "You create concise study flashcards. Reply with ONLY valid JSON: "
        '{"cards": [{"front": "question or term", "back": "short answer"}]}. '
        "Fronts under 15 words, backs under 30 words, one idea per card, accurate and exam-relevant. "
        f"Write the cards in {ss.language}{terms}."
    )
    data = vision_json(f"Subject: {ss.subject}. Make exactly {n} flashcards about: {topic}", None, system)
    made = 0
    for c in (data.get("cards") or [])[: n + 3]:
        if isinstance(c, dict) and str(c.get("front", "")).strip() and str(c.get("back", "")).strip():
            add_card(str(c["front"])[:300], str(c["back"])[:600], ss.subject)
            made += 1
    if made == 0:
        raise ValueError("The AI returned no cards.")
    return made


def init_state() -> None:
    ss = st.session_state
    first = "history" not in ss
    for name, minutes in PRESETS.items():
        ss.setdefault(f"dur_{name}", minutes)
    ss.setdefault("history", {})
    ss.setdefault("todos", [])
    ss.setdefault("todo_next_id", 1)
    ss.setdefault("notes", "")
    ss.setdefault("cards", [])
    ss.setdefault("card_next_id", 1)
    ss.setdefault("card_show", False)
    ss.setdefault("exams", [])
    ss.setdefault("ui_lang", "English")
    ss.setdefault("ui_strings", {})
    ss.setdefault("language", "English")
    ss.setdefault("keep_terms", True)
    _browser_tz = getattr(getattr(st, "context", None), "timezone", None)
    ss.setdefault("tz_name", _browser_tz if (_browser_tz and _browser_tz in tz_options()) else LOCAL_TZ)
    ss.setdefault("daily_goal", 120)
    if first:
        try:
            apply_data(load_data())
        except Exception:  # noqa: BLE001
            pass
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
    ss.setdefault("subject", SUBJECTS[0])
    ss.setdefault("length", "quick")
    ss.setdefault("voice_on", True)
    # Study Guard
    ss.setdefault("guard_on", False)
    ss.setdefault("guard_consent", False)
    ss.setdefault("guard_interval", 45)
    ss.setdefault("guard_only_focus", True)
    ss.setdefault("guard_cam_index", 0)
    ss.setdefault("guard_source", GUARD_SOURCES[0])
    ss.setdefault("guard_cam_ts", None)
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
    ss.setdefault("chat", [])
    ss.setdefault("guard_facing", "user")
    ss.setdefault("guard_prev_state", None)
    # study agent
    ss.setdefault("agent_feed", [])
    ss.setdefault("agent_cool", {})
    ss.setdefault("agent_marks", set())
    ss.setdefault("agent_toasts", [])
    ss.setdefault("agent_last_active", time.time())
    ss.setdefault("agent_goal_day", "")
    ss.setdefault("agent_autopilot", False)
    ss.setdefault("agent_report", None)
    ss.setdefault("last_level", level_info(total_xp(ss.history))[0] + 1)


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
  var code = __LANG__;
  u.lang = code; u.rate = 1.0; u.pitch = 0.95;
  var voices = window.speechSynthesis.getVoices() || [];
  var pre = code.slice(0, 2).toLowerCase();
  var same = voices.filter(function (v) { return (v.lang || '').toLowerCase().indexOf(pre) === 0; });
  var pick = same.find(function (v) { return /male|daniel|david|guy|george|google/i.test(v.name); }) || same[0];
  if (pick) { u.voice = pick; }
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
} catch (e) {}
</script></body></html>"""


def speak(text: str, lang_name: str = None) -> None:
    """NOVA speaks out loud using the browser's built-in voice (best effort)."""
    ss = st.session_state
    if ss.get("voice_on") and text:
        code = LANG_BCP47.get(lang_name or ss.get("ui_lang", "English"), "en-US")
        embed_html(SPEAK_TEMPLATE.replace("__TEXT__", json.dumps(text)).replace("__LANG__", json.dumps(code)), 1)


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
  s.textContent = running ? __S_RUN__ : (r <= 0 ? __S_DONE__ : (r < total ? __S_PAUSED__ : __S_READY__));
}
tick();
if (running) { setInterval(tick, 200); }
</script></body></html>"""


def draw_ring(color, mode, running, end_time, remaining, total) -> bool:
    """Smooth, client-side animated timer ring. Returns False if the iframe API is unavailable."""
    html = (
        RING_TEMPLATE.replace("__COLOR__", color)
        .replace("__LABEL__", esc(f"{PRESET_ICONS[mode]} {t('p_' + mode)}"))
        .replace("__TOTAL__", str(int(total)))
        .replace("__RUNNING__", "true" if running else "false")
        .replace("__END_MS__", str(int(end_time * 1000)) if running else "0")
        .replace("__REMAINING__", "0" if running else f"{remaining:.2f}")
        .replace("__S_RUN__", json.dumps("\u25CF " + t("st_running")))
        .replace("__S_DONE__", json.dumps(t("st_done")))
        .replace("__S_PAUSED__", json.dumps(t("st_paused")))
        .replace("__S_READY__", json.dumps(t("st_ready")))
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
                ss.finished_msg = "focus"
            else:
                ss.finished_msg = "break"
            st.rerun()  # full rerun: stops auto-refresh, shows the toast, updates stats

    secs = math.ceil(ss.remaining)
    minutes, seconds = divmod(secs, 60)
    progress = 1 - (ss.remaining / ss.total) if ss.total else 0.0
    progress = min(max(progress, 0.0), 1.0)
    color = PRESET_COLORS[ss.mode]

    if not draw_ring(color, ss.mode, ss.running, ss.end_time, ss.remaining, ss.total):
        # Fallback: static CSS ring (updates once per second)
        if ss.running:
            state = "● " + t("st_running")
        elif ss.remaining <= 0:
            state = t("st_done")
        elif ss.remaining < ss.total:
            state = t("st_paused")
        else:
            state = t("st_ready")
        st.markdown(
            f'<div class="ring" style="background: conic-gradient({color} {progress * 100:.2f}%, rgba(255,255,255,0.08) 0);">'
            f'<div class="ring-inner">'
            f'<div class="ring-label">{PRESET_ICONS[ss.mode]} {esc(t("p_" + ss.mode))}</div>'
            f'<div class="ring-time">{minutes:02d}:{seconds:02d}</div>'
            f'<div class="ring-state">{esc(state)}</div>'
            f"</div></div>",
            unsafe_allow_html=True,
        )
    st.progress(progress)

    c1, c2, c3 = st.columns(3)
    if c1.button(t("start"), key="btn_start", disabled=ss.running):
        if ss.remaining <= 0:
            ss.remaining = float(ss.total)
        ss.end_time = time.time() + ss.remaining
        ss.running = True
        st.rerun()
    if c2.button(t("pause"), key="btn_pause", disabled=not ss.running):
        ss.remaining = max(0.0, ss.end_time - time.time())
        ss.running = False
        st.rerun()
    if c3.button(t("reset"), key="btn_reset"):
        ss.running = False
        ss.remaining = float(ss.total)
        st.rerun()

    st.metric(t("sessions_total"), ss.completed)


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


def build_system_instruction(subject: str, mode_key: str, language: str, length: str = "quick",
                             keep_terms: bool = True) -> str:
    if language == "English":
        lang_rule = "Write in clear, simple English with short sentences. "
    else:
        lang_rule = f"Write in natural, simple {language} (in its native script), like a friendly teacher. "
        if keep_terms:
            lang_rule += (
                "Keep scientific, mathematical and technical terms in English as they are (no forced "
                "translations and no repeated bracket translations). "
            )
        lang_rule += "Use short sentences and no tables. "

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
        return t("err_loop")
    if "429" in msg or "resource_exhausted" in low or "quota" in low or "rate limit" in low or "rate_limit" in low:
        return t("err_rate")
    if "api key" in low or "api_key" in low or "401" in msg or "invalid_api_key" in low or "403" in msg or "permission" in low:
        if PROVIDER == "groq":
            return t("err_key_groq")
        return t("err_key") + (t("err_key_aq") if API_KEY.startswith("AQ.") else "")
    if "404" in msg or "not found" in low or "decommission" in low:
        return t("err_404")
    if "503" in msg or "unavailable" in low or "overloaded" in low:
        return t("err_503")
    return t("err_generic", msg=msg)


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
            "Could not open the PC webcam. Close other apps using it, check Windows Settings > Privacy > Camera, or switch Camera source to the Browser camera."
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
        for model in groq_chain("qwen/qwen3.6-27b" if image is not None else GROQ_IDS[0], image is not None):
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
                contents=[prompt] + ([image] if image is not None else []),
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
    lang = st.session_state.language
    data = vision_json(
        f"Classify the student's state from this frame. Write the 'reason' and 'tip' values in {lang}.",
        image,
        GUARD_SYSTEM,
    )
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
        return t("g_away_line")
    return t("g_focus_check") + " " + (res.get("tip") or t("g_default_tip"))


def record_guard_result(res: dict, source: str) -> None:
    ss = st.session_state
    entry = {"time": now_local().strftime("%H:%M:%S"), "source": source, **res}
    ss.guard_log.append(entry)
    del ss.guard_log[:-150]
    ss.guard_last = entry
    state = res["state"]
    agent_guard_event(state, res)
    if state != "unclear":
        bump_history(checks=1, studying=1 if state == "studying" else 0)
    if state == "studying":
        ss.guard_streak = 0
    elif state in ("distracted", "away"):
        ss.guard_streak += 1
        if source in ("webcam", "browser") and ss.guard_streak >= 2 and (ss.guard_streak - 2) % 3 == 0:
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
            f'<div class="guard-state" style="color:{color}">{esc(title)}</div>'
            + (f'<div class="guard-sub">{esc(sub)}</div>' if sub else "")
            + (f'<div class="guard-tip">{esc(tip)}</div>' if tip else "")
            + "</div>"
        )

    if not active:
        return card(t("g_off_title"), t("g_off_sub"))
    if ss.guard_source == "webcam" and cv2 is None:
        return card(t("g_needs_cv"), t("g_needs_cv_sub"), color="#ffb86b")
    if ss.guard_suspended:
        return card(t("g_paused"), ss.guard_error or t("g_paused_sub"), color="#ffb86b")
    if ss.guard_only_focus and not (ss.running and ss.mode == "Focus"):
        return card(t("g_wait"), t("g_wait_sub"))
    last = ss.guard_last
    if not last:
        return card(t("g_look"), t("g_look_sub"))
    emoji, _label, color = GUARD_STYLE[last["state"]]
    extra = f" ⚠️ {ss.guard_error}" if ss.guard_error else ""
    return card(f"{emoji} {t('g_' + last['state'])}", last["reason"] + extra, last["tip"], color)


def guard_tick() -> None:
    """Sidebar fragment: takes a webcam check when it is due, then draws the status card."""
    ss = st.session_state
    active = bool(ss.guard_on and ss.guard_consent and API_KEY)
    use_webcam = ss.guard_source == GUARD_SOURCES[1]
    in_focus = bool(ss.running and ss.mode == "Focus")
    due = time.time() - ss.guard_last_ts >= ss.guard_interval - 1
    if use_webcam and cv2 is not None and active and not ss.guard_suspended and (in_focus or not ss.guard_only_focus) and due:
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
        speak(msg, st.session_state.language)


def guard_view() -> None:
    """Study Guard tab: read-only live view (never takes a photo by itself)."""
    ss = st.session_state
    last = ss.guard_last
    c1, c2 = st.columns([1, 1.5])
    with c1:
        if ss.guard_preview and ss.guard_frame:
            st.image(ss.guard_frame, caption=t("last_check", time=last["time"] if last else ""), width=300)
        else:
            st.caption(t("no_preview"))
    with c2:
        st.markdown(guard_card_html(), unsafe_allow_html=True)
        day = ss.history.get(today_key(), {})
        checks, studying = day.get("checks", 0), day.get("studying", 0)
        st.metric(t("focus_score_today"), f"{round(100 * studying / checks)}%" if checks else "—",
                  help=t("focus_score_help"))
    if ss.guard_log:
        rows = [
            {t("col_time"): e["time"], t("col_state"): t("g_" + e["state"]), t("col_why"): e["reason"],
             t("col_tip"): e["tip"]}
            for e in reversed(ss.guard_log[-8:])
        ]
        st.dataframe(rows, hide_index=True)


CAM_HTML = r"""<!doctype html><html><head><meta charset="utf-8"><style>
html, body { margin: 0; background: transparent; font-family: system-ui, sans-serif; color: #e8eaf6; }
.row { display: flex; gap: 14px; align-items: center; }
video { width: 168px; height: 126px; border-radius: 14px; background: #000; object-fit: cover; }
button { padding: 8px 12px; border-radius: 10px; border: 1px solid rgba(255,255,255,.25); background: rgba(255,255,255,.08);
         color: #fff; font-weight: 600; cursor: pointer; margin-right: 6px; }
#msg { font-size: 13px; opacity: .85; margin-top: 8px; max-width: 320px; }
</style></head><body>
<div class="row"><video id="v" autoplay playsinline muted></video>
<div><button id="b">Start camera</button><button id="sw">Switch</button><div id="msg">...</div></div></div>
<canvas id="c" style="display:none"></canvas>
<script>
function post(type, data) { window.parent.postMessage(Object.assign({isStreamlitMessage: true, type: type}, data || {}), "*"); }
var interval = 45, facing = "user", argFacing = null, stream = null, timer = null, started = false;
var T = {"start": "Start camera", "switch": "Switch", "on": "Camera on. NOVA checks every {s} seconds.",
         "blocked": "Camera blocked ({e}). Allow camera access for this site, then press Start camera.",
         "https": "The camera needs HTTPS (or http://localhost on this computer)."};
var v = document.getElementById("v"), c = document.getElementById("c"), msg = document.getElementById("msg");
var bStart = document.getElementById("b"), bSw = document.getElementById("sw");
function say(x) { msg.textContent = x; }
function mirror() { v.style.transform = (facing === "user") ? "scaleX(-1)" : "none"; }
function stopStream() { if (stream) { stream.getTracks().forEach(function (tr) { tr.stop(); }); stream = null; } }
function snap() {
  if (!stream || !v.videoWidth) { return; }
  var w = 480; c.width = w; c.height = Math.round(w * v.videoHeight / v.videoWidth);
  c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
  post("streamlit:setComponentValue", {value: {ts: Date.now(), facing: facing, img: c.toDataURL("image/jpeg", 0.7)}, dataType: "json"});
}
function schedule() { if (timer) { clearInterval(timer); } timer = setInterval(snap, interval * 1000); }
async function start() {
  if (!window.isSecureContext) { say(T["https"]); return; }
  stopStream();
  var size = {width: {ideal: 640}, height: {ideal: 480}};
  var tries = [
    {facingMode: {exact: facing}, width: size.width, height: size.height},
    {facingMode: {ideal: facing}, width: size.width, height: size.height},
    size
  ];
  var lastErr = null;
  for (var i = 0; i < tries.length && !stream; i++) {
    try { stream = await navigator.mediaDevices.getUserMedia({video: tries[i], audio: false}); } catch (e) { lastErr = e; }
  }
  if (!stream) { say(T["blocked"].replace("{e}", (lastErr && lastErr.name) ? lastErr.name : "error")); return; }
  v.srcObject = stream; mirror();
  say(T["on"].replace("{s}", interval)); schedule(); setTimeout(snap, 2500);
}
bStart.addEventListener("click", start);
bSw.addEventListener("click", function () { facing = (facing === "user") ? "environment" : "user"; start(); });
window.addEventListener("message", function (ev) {
  if (ev.data && ev.data.type === "streamlit:render") {
    var a = ev.data.args || {};
    if (a.texts) { Object.keys(a.texts).forEach(function (k) { T[k] = a.texts[k]; }); bStart.textContent = T["start"]; bSw.textContent = T["switch"]; }
    if (a.interval) { interval = a.interval; if (timer) { schedule(); } }
    post("streamlit:setFrameHeight", {height: 150});
    if (a.facing && a.facing !== argFacing) { argFacing = a.facing; facing = a.facing; if (started) { start(); } }
    if (!started) { started = true; start(); }
  }
});
post("streamlit:componentReady", {apiVersion: 1});
post("streamlit:setFrameHeight", {height: 150});
</script></body></html>"""


def get_cam_component():
    """Browser-camera component (works on PC and phone). Returns None if unavailable."""
    try:
        import streamlit.components.v1 as components

        folder = Path(__file__).resolve().parent / "studyflow_cam"
        folder.mkdir(exist_ok=True)
        page = folder / "index.html"
        if not page.exists() or page.read_text(encoding="utf-8") != CAM_HTML:
            page.write_text(CAM_HTML, encoding="utf-8")
        return components.declare_component("studyflow_cam", path=str(folder))
    except Exception:  # noqa: BLE001
        return None


def guard_browser_panel() -> None:
    """Fragment: shows the browser camera and analyses each frame it sends."""
    ss = st.session_state
    comp = get_cam_component()
    if comp is None:
        st.warning(t("comp_missing"))
        return
    texts = {
        "start": t("cam_start"), "switch": t("cam_switch"), "on": t("cam_on"),
        "blocked": t("cam_blocked"), "https": t("cam_https"),
    }
    val = comp(interval=int(ss.guard_interval), facing=ss.guard_facing, texts=texts, key="guard_cam", default=None)
    if not (isinstance(val, dict) and val.get("img")) or val.get("ts") == ss.guard_cam_ts:
        return
    ss.guard_cam_ts = val.get("ts")
    in_focus = bool(ss.running and ss.mode == "Focus")
    if ss.guard_only_focus and not in_focus:
        st.caption(t("cam_waiting"))
        return
    if ss.guard_suspended or not API_KEY:
        return
    try:
        raw = base64.b64decode(val["img"].split(",", 1)[1])
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        ss.guard_frame = jpeg_bytes(img, 360)
        res = analyze_frame(img)
        record_guard_result(res, "browser")
        ss.guard_errors = 0
        ss.guard_error = ""
    except Exception as exc:  # noqa: BLE001
        ss.guard_errors += 1
        ss.guard_error = friendly_error(exc)[:200]
        if ss.guard_errors >= 3:
            ss.guard_suspended = True


def nova_system() -> str:
    ss = st.session_state
    if ss.language == "English":
        lang = "Reply in clear, simple English. "
    else:
        lang = f"Reply in simple, natural {ss.language}. " + (
            "Keep technical terms in English. " if ss.keep_terms else ""
        )
    open_goals = [g["text"] for g in ss.todos if not goal_done(g)][:5]
    done_goals = sum(1 for g in ss.todos if goal_done(g))
    timer = f"{ss.mode} timer is {'running' if ss.running else 'not running'}"
    cam = ss.guard_last["state"] if (ss.guard_last and ss.guard_on and ss.guard_consent) else "not monitored"
    exam = nearest_exam()
    exam_txt = f"next exam = {exam[0]} in {exam[1]} days; " if exam else ""
    return (
        "You are NOVA, a calm, sharp, slightly witty AI study companion in the style of a personal assistant. "
        "Be brief: aim for under 80 words, lead with the answer, no filler, never restate the question. "
        "Use short bullets only for lists. " + lang +
        f"Student context (use it only when it genuinely helps, and never mention that you were given it): "
        f"subject focus = {ss.subject}; {timer}; goals still open = {open_goals or 'none'}; "
        f"goals done = {done_goals}; {exam_txt}camera focus status = {cam}. "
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


def lang_fmt(name: str) -> str:
    return ANSWER_LANGS[name] if name == "English" else f"{ANSWER_LANGS[name]} · {name}"


def level_card_html() -> str:
    xp = total_xp(st.session_state.history)
    idx, key, nxt, frac = level_info(xp)
    sub = t("xp_next", xp=xp, nxt=nxt) if nxt else t("xp_max", xp=xp)
    return (
        '<div class="level-card">'
        f'<div class="level-name">⭐ {esc(t("level"))} {idx + 1} · {esc(t(key))}</div>'
        f'<div class="xpbar"><div style="width:{frac * 100:.0f}%"></div></div>'
        f'<div class="level-sub">{esc(sub)}</div></div>'
    )


AMBIENT_TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8"><style>
html, body { margin: 0; background: transparent; font-family: system-ui, sans-serif; color: #e8eaf6; }
.row { display: flex; gap: 6px; }
button { flex: 1; padding: 8px 4px; border-radius: 10px; border: 1px solid rgba(255,255,255,.2);
         background: rgba(255,255,255,.07); color: #fff; cursor: pointer; font-size: 12px; font-weight: 600; }
button.on { background: linear-gradient(135deg, #8b7cff, #5b8cff); border-color: transparent; }
input { width: 100%; margin-top: 10px; }
</style></head><body>
<div class="row"><button id="b1">__N1__</button><button id="b2">__N2__</button><button id="b0">__N0__</button></div>
<input id="vol" type="range" min="0" max="100" value="35">
<script>
var ctx = null, src = null, gain = null;
function mark(n) { ['b0', 'b1', 'b2'].forEach(function (id) { document.getElementById(id).className = (id === 'b' + n) ? 'on' : ''; }); }
function makeBuffer(brown) {
  var n = ctx.sampleRate * 4, buf = ctx.createBuffer(1, n, ctx.sampleRate), d = buf.getChannelData(0), last = 0;
  for (var i = 0; i < n; i++) { var w = Math.random() * 2 - 1;
    if (brown) { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; } else { d[i] = w; } }
  return buf;
}
function stop() { if (src) { try { src.stop(); } catch (e) {} src = null; } }
function play(kind) {
  stop(); mark(kind);
  if (kind === 0) { return; }
  if (!ctx) { ctx = new (window.AudioContext || window.webkitAudioContext)(); gain = ctx.createGain(); gain.connect(ctx.destination); }
  if (ctx.state === 'suspended') { ctx.resume(); }
  gain.gain.value = document.getElementById('vol').value / 100 * 0.5;
  src = ctx.createBufferSource(); src.loop = true; src.buffer = makeBuffer(kind === 1);
  var lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = (kind === 1) ? 900 : 3200;
  src.connect(lp); lp.connect(gain); src.start();
}
document.getElementById('b1').onclick = function () { play(1); };
document.getElementById('b2').onclick = function () { play(2); };
document.getElementById('b0').onclick = function () { play(0); };
document.getElementById('vol').oninput = function () { if (gain) { gain.gain.value = this.value / 100 * 0.5; } };
mark(0);
</script></body></html>"""


def ambient_html() -> str:
    return (
        AMBIENT_TEMPLATE.replace("__N1__", esc(t("snd_brown")))
        .replace("__N2__", esc(t("snd_rain")))
        .replace("__N0__", esc(t("snd_off")))
    )


# ----------------------------------------------------------------------------
# Study Agent: watches your study and evolves as you level up
# ----------------------------------------------------------------------------
AGENT_FORMS = [("🥚", "ag_name1"), ("🐣", "ag_name2"), ("🤖", "ag_name3"), ("🧠", "ag_name4"),
               ("🛰️", "ag_name5"), ("🚀", "ag_name6"), ("👑", "ag_name7")]
AGENT_ABILITIES = [(1, "watcher"), (2, "planner"), (3, "quizmaster"), (4, "analyst"),
                   (5, "coach"), (6, "strategist"), (7, "autopilot")]
AGENT_ACTIONS = [(2, "plan"), (3, "quiz"), (4, "report"), (5, "review"), (6, "battle"), (7, "recap")]


def user_level() -> int:
    return level_info(total_xp(st.session_state.history))[0] + 1


def agent_say(text: str, kind: str = "info", icon: str = "💬", cooldown: int = 0, notify: bool = False) -> bool:
    """Add a line to the agent's live feed (with an optional cooldown so it never spams)."""
    ss = st.session_state
    now = time.time()
    if cooldown and now - ss.agent_cool.get(kind, 0.0) < cooldown:
        return False
    ss.agent_cool[kind] = now
    if ss.agent_feed and ss.agent_feed[-1]["text"] == text:
        return False
    ss.agent_feed.append({"time": now_local().strftime("%H:%M"), "icon": icon, "text": text, "kind": kind})
    del ss.agent_feed[:-40]
    if notify:
        ss.agent_toasts.append(text)
    return True


def agent_guard_event(state: str, res: dict) -> None:
    """Called after every camera check: the agent comments when your state changes."""
    ss = st.session_state
    prev = ss.get("guard_prev_state")
    if state == "unclear" or state == prev:
        return
    ss.guard_prev_state = state
    if state == "studying":
        if prev in ("distracted", "away"):
            agent_say(t("ag_back"), "guard", "👏")
    elif state == "away":
        agent_say(t("ag_guard_away"), "guard", "👀")
    else:
        agent_say(t("ag_guard_distracted", reason=res.get("reason", "")), "guard", "👀")


def agent_card_html() -> str:
    ss = st.session_state
    lvl = user_level()
    emoji, name_key = AGENT_FORMS[lvl - 1]
    last = ss.agent_feed[-1] if ss.agent_feed else None
    msg = last["text"] if last else t("ag_idle")
    icon = last["icon"] if last else "👀"
    if len(msg) > 170:
        msg = msg[:167] + "..."
    return (
        '<div class="agent-card">'
        f'<div class="agent-top"><span class="agent-emoji">{emoji}</span><div>'
        f'<div class="agent-name">{esc(t(name_key))}</div>'
        f'<div class="agent-lvl">{esc(t("ag_level_line", n=lvl, title=t(LEVELS[lvl - 1][1])))}</div></div></div>'
        f'<div class="agent-msg">{icon} {esc(msg)}</div></div>'
    )


def agent_tick() -> None:
    """Sidebar fragment: the agent watches the session and speaks up (rules get smarter with your level)."""
    ss = st.session_state
    lvl = user_level()
    now = time.time()
    today = ss.history.get(today_key(), {})
    open_goals = [g["text"] for g in ss.todos if not goal_done(g)]

    if ss.running and ss.mode == "Focus":
        ss.agent_last_active = now
        sid = int(ss.end_time)
        left = max(0.0, ss.end_time - now)
        elapsed = ss.total - left
        if ss.total >= 600 and elapsed >= ss.total / 2 and (sid, "half") not in ss.agent_marks:
            ss.agent_marks.add((sid, "half"))
            agent_say(t("ag_half"), "half", "⏳", notify=True)
        if ss.total >= 900 and left <= 300 and (sid, "five") not in ss.agent_marks:
            ss.agent_marks.add((sid, "five"))
            agent_say(t("ag_five"), "five", "🏁", notify=True)
    else:
        idle = now - ss.agent_last_active
        if lvl >= 2 and idle > 1200 and open_goals:
            agent_say(t("ag_nudge", goal=open_goals[0]), "nudge", "👉", cooldown=1200, notify=True)
        n_due = len(due_cards())
        if lvl >= 2 and n_due >= 3:
            agent_say(t("ag_cards", n=n_due), "cards", "🃏", cooldown=1800, notify=True)

    exam = nearest_exam()
    if lvl >= 3 and exam and exam[1] <= 7 and ss.focus_minutes < ss.daily_goal:
        agent_say(t("ag_exam", name=exam[0], days=exam[1], left=ss.daily_goal - ss.focus_minutes),
                  "exam", "📅", cooldown=3600, notify=True)
    if ss.focus_minutes >= ss.daily_goal and ss.agent_goal_day != today_key():
        ss.agent_goal_day = today_key()
        agent_say(t("ag_goal_done"), "goal", "🏆", notify=True)
    checks, studying = today.get("checks", 0), today.get("studying", 0)
    if lvl >= 4 and checks >= 6 and studying / checks < 0.6:
        agent_say(t("ag_dip", pct=round(100 * studying / checks)), "dip", "📉", cooldown=3600, notify=True)
    streak = compute_streak(ss.history)
    if lvl >= 5 and streak > 0 and today.get("sessions", 0) == 0 and now_local().hour >= 18:
        agent_say(t("ag_streak", days=streak), "streak", "🔥", cooldown=7200, notify=True)

    while ss.agent_toasts:
        msg = ss.agent_toasts.pop(0)
        st.toast(msg, icon="🤖")
    st.markdown(agent_card_html(), unsafe_allow_html=True)


def agent_feed_view() -> None:
    ss = st.session_state
    st.markdown(f"**{t('ag_feed')}**")
    if not ss.agent_feed:
        st.caption(t("ag_feed_empty"))
        return
    for e in reversed(ss.agent_feed[-12:]):
        st.markdown(f"`{e['time']}` {e['icon']} {e['text']}")


def agent_context() -> str:
    ss = st.session_state
    hist = ss.history
    days = [today_date() - timedelta(days=i) for i in range(7)]
    wk_min = sum(int(hist.get(d.isoformat(), {}).get("minutes", 0)) for d in days)
    wk_checks = sum(int(hist.get(d.isoformat(), {}).get("checks", 0)) for d in days)
    wk_study = sum(int(hist.get(d.isoformat(), {}).get("studying", 0)) for d in days)
    score = f"{round(100 * wk_study / wk_checks)}%" if wk_checks else "no camera data"
    open_goals = [g["text"] for g in ss.todos if not goal_done(g)][:8]
    done_goals = sum(1 for g in ss.todos if goal_done(g))
    exams = [f"{e['name']} on {e['date']}" for e in ss.exams][:4]
    return (
        f"Subject focus: {ss.subject}. Student level: {user_level()} of 7. "
        f"Today: {ss.focus_minutes} focus minutes toward a {ss.daily_goal}-minute goal, {ss.completed} sessions. "
        f"Day streak: {compute_streak(hist)}. Last 7 days: {wk_min} focus minutes, camera focus score {score}. "
        f"Open goals: {open_goals or 'none'}; goals done: {done_goals}. "
        f"Flashcards due: {len(due_cards())} of {len(ss.cards)}. Exams: {exams or 'none'}."
    )


def agent_ai_request(kind: str):
    ss = st.session_state
    lvl = user_level()
    name = UI_EN[AGENT_FORMS[lvl - 1][1]]
    lang = ss.language
    system = (
        f"You are {name}, the student's personal study agent (rank {lvl} of 7). Use ONLY the data provided and "
        "never invent numbers. Be concrete and brief (under 130 words), use short bullets, and finish with one "
        f"clear next action. Reply in {lang}" + (", keeping technical terms in English." if (ss.keep_terms and lang != "English") else ".")
    )
    tasks = {
        "plan": "Plan the rest of today as a short checklist of 25-minute focus blocks, using the open goals and due flashcards.",
        "quiz": "Ask 3 quick quiz questions (do not give answers yet) about the student's subject or open goals. Number them.",
        "report": "Analyze the focus data: what is going well, what to fix, and one experiment for tomorrow.",
        "review": "Write a weekly review in 5 bullets: wins, weak spots, and the goal for next week.",
        "battle": "Write an exam battle plan for the nearest exam: days left, daily minutes target, priority order of topics from the open goals, and a routine for the last 3 days.",
        "recap": "Write a 3-line recap of today's study session and the single best next step.",
    }
    return system, agent_context() + "\n\nTask: " + tasks[kind]


# ----------------------------------------------------------------------------
# API key helpers and the AI self-check
# ----------------------------------------------------------------------------
def save_key_to_env(key: str) -> None:
    """Remember the key on this computer by writing it to .env (never used in public mode)."""
    var = "GROQ_API_KEY" if provider_of(key) == "groq" else "GEMINI_API_KEY"
    path = Path(__file__).resolve().parent / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [ln for ln in lines if not ln.strip().startswith(("GROQ_API_KEY=", "GEMINI_API_KEY="))]
    lines.append(f"{var}={key}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def diagnose_ai() -> list:
    """Step-by-step AI health check. Returns rows of (step, ok, detail)."""
    rows = []
    if not API_KEY:
        return [("Key", False, "No API key found. Paste one in the sidebar (Connect AI).")]
    rows.append(("Key", True, f"{PROVIDER} key, {len(API_KEY)} characters"))
    try:
        client = get_client(API_KEY)
    except Exception as exc:  # noqa: BLE001
        return rows + [("Client", False, str(exc)[:200])]
    primary = selected_primary()
    if PROVIDER == "groq":
        if hasattr(groq_available, "clear"):
            groq_available.clear()
        avail = groq_available(API_KEY)
        rows.append(("Models", bool(avail),
                     (f"{len(avail)} available, e.g. " + ", ".join(avail[:6])) if avail
                     else "Could not list models (wrong key or no access?)"))
        models = groq_chain(primary, False)[:3]
    else:
        models = gemini_chain(primary)[:3]
    working = None
    for model in models:
        try:
            if PROVIDER == "groq":
                r = client.chat.completions.create(model=model, messages=[{"role": "user", "content": "Say OK"}])
                out = (r.choices[0].message.content or "").strip()
            else:
                r = client.models.generate_content(model=model, contents="Say OK")
                out = (r.text or "").strip()
            rows.append((f"Model {model}", True, f"answered: {out[:40] or '(empty, still reachable)'}"))
            working = working or model
        except Exception as exc:  # noqa: BLE001
            rows.append((f"Model {model}", False, str(exc)[:220]))
    try:
        text = "".join(stream_text("Reply with exactly five words.", None, "You are a helpful assistant.", "chat", primary))
        rows.append(("Streaming", bool(text.strip()), f"{len(text)} characters via {st.session_state.last_model}"))
    except Exception as exc:  # noqa: BLE001
        rows.append(("Streaming", False, str(exc)[:220]))
    return rows


# ----------------------------------------------------------------------------
# Result rendering
# ----------------------------------------------------------------------------
LETTERS = "ABCDEFGH"


def render_chips(meta: dict) -> None:
    mode_short = t(f"mode_{meta['mode']}")
    lang_short = ANSWER_LANGS.get(meta["language"], meta["language"])
    st.markdown(
        f'<span class="chip">{esc(t("subj_" + meta["subject"]))}</span>'
        f'<span class="chip">{esc(mode_short)}</span>'
        f'<span class="chip teal">{esc(lang_short)}</span>',
        unsafe_allow_html=True,
    )


def render_mcqs(mcq_set: MCQSet) -> None:
    for i, q in enumerate(mcq_set.questions, start=1):
        st.markdown(f"**Q{i}. {q.question}**")
        for letter, option in zip(LETTERS, q.options):
            st.markdown(f"- **{letter}.** {option}")
        with st.expander(t("show_answer")):
            idx = q.correct_index
            if 0 <= idx < len(q.options):
                st.success(t("correct_answer", letter=LETTERS[idx], option=q.options[idx]))
            st.markdown(q.explanation)
        st.write("")


def result_to_markdown(result: dict) -> str:
    title = f"{UI_EN['mode_' + result['mode']]} — {result['subject']}"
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
        st.caption(t("answered_by", model=f"`{result['model']}`"))
    st.download_button(
        t("save_md"),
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
_ov = str(st.session_state.get("key_override", "") or st.session_state.get("key_main", "") or "").strip()
if _ov:
    API_KEY = _ov
PROVIDER = provider_of(API_KEY)
ensure_ui()  # load/translate the interface for the chosen language

if st.session_state.ui_lang in RTL_LANGS:
    st.markdown(
        "<style>.stApp { direction: rtl; } .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3 "
        "{ text-align: right; }</style>",
        unsafe_allow_html=True,
    )

_lvl_now = user_level()
if _lvl_now > st.session_state.last_level:
    _form = AGENT_FORMS[_lvl_now - 1]
    agent_say(
        t("ag_levelup", level=_lvl_now, title=t(LEVELS[_lvl_now - 1][1]), agent=f"{_form[0]} {t(_form[1])}"),
        "level", "🎉", notify=True,
    )
    st.balloons()
st.session_state.last_level = _lvl_now

with st.sidebar:
    st.markdown(
        '<div class="brand">📚 Study<span>Flow</span></div>'
        '<div class="side-sub">Focus deeper. Learn faster.</div>',
        unsafe_allow_html=True,
    )
    st.selectbox("🌐 Language", list(ANSWER_LANGS.keys()), key="ui_lang", format_func=lang_fmt)

    # ---- Connect AI ----
    _prov_name = "Groq" if PROVIDER == "groq" else "Gemini"
    with st.expander(t("connect_ai"), expanded=not API_KEY):
        st.text_input(t("paste_key"), type="password", key="key_override", help=t("paste_key_help"))
        if API_KEY:
            st.success(t("key_set", provider=_prov_name))
        else:
            st.info(t("key_missing"))
            st.markdown(
                f"[{t('get_key_groq')}](https://console.groq.com/keys) · "
                f"[{t('get_key_gemini')}](https://aistudio.google.com/apikey)"
            )
        if PROVIDER == "groq":
            st.selectbox(t("model_groq"), list(GROQ_MODELS.keys()), key="model_label_groq")
        else:
            st.selectbox(t("model_gemini"), list(MODEL_OPTIONS.keys()), key="model_label_gemini")
        st.caption(t("model_hint"))
        if API_KEY and st.button(t("test_conn"), key="btn_test"):
            with st.spinner(t("contacting")):
                try:
                    ok, used, reply, problems = test_connection(selected_primary())
                except Exception as exc:  # noqa: BLE001
                    ok, used, reply, problems = False, None, "", [str(exc)[:200]]
            if ok:
                st.success(t("connected_via", model=f"`{used}`"))
            else:
                st.error(t("conn_failed"))
            for p_ in problems:
                st.caption(p_)
        if st.button(t("diag_btn"), key="btn_diag"):
            with st.spinner(t("diag_running")):
                try:
                    _rows = diagnose_ai()
                except Exception as exc:  # noqa: BLE001
                    _rows = [("Check", False, str(exc)[:200])]
            for _step, _ok, _detail in _rows:
                st.markdown(f"{'✅' if _ok else '❌'} **{_step}**: {_detail}")

    st.markdown(level_card_html(), unsafe_allow_html=True)

    st.radio(
        t("timer_preset"),
        options=list(PRESETS.keys()),
        key="mode",
        format_func=lambda m: f"{PRESET_ICONS[m]} {t('p_' + m)} · {st.session_state[f'dur_{m}']} {t('min_short')}",
        on_change=apply_preset,
    )

    # Auto-refresh every second only while the timer is running.
    run_every = 1 if st.session_state.running else None
    timer_fragment = st.fragment(run_every=run_every)(timer_panel)
    timer_fragment()

    with st.expander(t("customize")):
        for preset_name in PRESETS:
            st.number_input(
                t("dur_label", name=t("p_" + preset_name)),
                min_value=1,
                max_value=180,
                step=1,
                key=f"dur_{preset_name}",
                on_change=on_duration_change,
                args=(preset_name,),
            )

    # ---- Study Guard status (camera) ----
    st.markdown(f'<div class="side-h">{esc(t("guard_head"))}</div>', unsafe_allow_html=True)
    _guard_every = 5 if (st.session_state.guard_on and st.session_state.guard_consent) else None
    st.fragment(run_every=_guard_every)(guard_tick)()

    # ---- Study Agent ----
    st.markdown(f'<div class="side-h">{esc(t("ag_head"))}</div>', unsafe_allow_html=True)
    st.fragment(run_every=30)(agent_tick)()

    # ---- Study settings ----
    with st.expander(t("settings")):
        st.selectbox(t("subject"), SUBJECTS, key="subject", format_func=lambda s_: t("subj_" + s_))
        st.selectbox(t("answer_lang"), list(ANSWER_LANGS.keys()), key="language", format_func=lang_fmt)
        st.checkbox(t("keep_terms"), key="keep_terms")
        st.selectbox(t("answer_len"), LENGTH_IDS, key="length", format_func=lambda k_: t("len_" + k_))
        st.selectbox(t("timezone"), tz_options(), key="tz_name", help=t("tz_help"))
        st.number_input(t("daily_goal"), min_value=10, max_value=720, step=10, key="daily_goal")
        st.toggle(t("voice"), key="voice_on")

    with st.expander(t("sounds")):
        embed_html(ambient_html(), 90)

if st.session_state.finished_msg:
    _code = st.session_state.finished_msg
    _msg = t("msg_focus_done") if _code == "focus" else t("msg_break_done")
    st.toast(_msg)
    speak(_msg, st.session_state.ui_lang)
    if _code == "focus":
        st.balloons()
        agent_say(t("ag_session_done", n=st.session_state.completed, minutes=st.session_state.focus_minutes), "done", "✅")
        if st.session_state.completed % 4 == 0:
            agent_say(t("ag_long_break"), "longbreak", "🌴", notify=True)
        if user_level() >= 7 and st.session_state.agent_autopilot and API_KEY:
            try:
                _sys, _prm = agent_ai_request("recap")
                _txt = "".join(stream_text(_prm, None, _sys, "chat", selected_primary()))
                agent_say(trim_loop(_txt, loose=LOOP_STATE["cut"]), "recap", "🧾")
            except Exception:  # noqa: BLE001
                pass
    st.session_state.finished_msg = None


# ----------------------------------------------------------------------------
# Main area
# ----------------------------------------------------------------------------
_exam = nearest_exam()
_exam_html = ""
if _exam:
    _exam_txt = t("exam_today", name=_exam[0]) if _exam[1] == 0 else t("next_exam", name=_exam[0], days=_exam[1])
    _exam_html = f'<span class="hero-badge exam">{esc(_exam_txt)}</span>'
st.markdown(
    '<div class="hero">'
    f'<div class="hero-badge">{esc(t("hero_badge", provider=_prov_name))}</div>{_exam_html}'
    f'<h1 class="hero-title">{esc(t("hero_title_a"))} <span>{esc(t("hero_title_b"))}</span></h1>'
    f'<div class="hero-sub">{esc(t("hero_sub"))}</div>'
    "</div>",
    unsafe_allow_html=True,
)

_goals_total = len(st.session_state.todos)
_goals_done = sum(1 for g in st.session_state.todos if goal_done(g))
_today = st.session_state.history.get(today_key(), {})
_checks, _studying = _today.get("checks", 0), _today.get("studying", 0)
_score = f"{round(100 * _studying / _checks)}%" if _checks else "—"
st.markdown(
    '<div class="stats">'
    f'<div class="stat"><div class="stat-num">{st.session_state.completed}</div><div class="stat-lbl">{esc(t("stat_sessions"))}</div></div>'
    f'<div class="stat"><div class="stat-num">{st.session_state.focus_minutes} {esc(t("min_short"))}</div><div class="stat-lbl">{esc(t("stat_time"))}</div></div>'
    f'<div class="stat"><div class="stat-num">{_goals_done}/{_goals_total}</div><div class="stat-lbl">{esc(t("stat_goals"))}</div></div>'
    f'<div class="stat"><div class="stat-num">{_score}</div><div class="stat-lbl">{esc(t("stat_score"))}</div></div>'
    "</div>",
    unsafe_allow_html=True,
)
_goal_min = int(st.session_state.daily_goal)
st.progress(
    min(1.0, st.session_state.focus_minutes / max(1, _goal_min)),
    text=t("daily_progress", done=st.session_state.focus_minutes, goal=_goal_min),
)

if API_KEY and _ov and not PUBLIC_MODE and _ov != SERVER_KEY:
    _k1, _k2 = st.columns([4, 1])
    _k1.caption(t("key_session_only"))
    if _k2.button(t("save_key"), key="btn_save_key"):
        try:
            save_key_to_env(_ov)
            st.success(t("key_saved"))
        except Exception as exc:  # noqa: BLE001
            st.error(t("key_save_fail", err=str(exc)[:120]))

if not API_KEY:
    with st.container(border=True):
        st.markdown(f"### {t('ob_title')}")
        st.markdown(t("ob_body"))
        st.text_input(t("paste_key_main"), type="password", key="key_main")
        st.markdown(
            t(
                "ob_steps",
                groq="[Groq](https://console.groq.com/keys)",
                gemini="[Google AI Studio](https://aistudio.google.com/apikey)",
            )
        )

tab_ai, tab_nova, tab_agent, tab_guard, tab_goals, tab_cards, tab_stats = st.tabs(
    [t("tab_ai"), t("tab_nova"), t("tab_agent"), t("tab_guard"), t("tab_goals"), t("tab_cards"), t("tab_stats")]
)

# ---------------------------- Study AI tab ----------------------------------
with tab_ai:
    with st.container(border=True):
        mode_id = st.radio(
            t("mode_label"),
            MODE_IDS,
            format_func=lambda m: f"{MODE_EMOJI[m]} {t('mode_' + m)}",
            horizontal=True,
        )

        user_text = st.text_area(t("q_label"), height=120, placeholder=t("q_placeholder"))

        uploaded = st.file_uploader(t("upload_label"), type=["png", "jpg", "jpeg", "webp"])

        image = None
        if uploaded is not None:
            try:
                image = Image.open(uploaded)
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((1400, 1400))
                st.image(image, caption=t("uploaded_caption"), width=380)
            except Exception:  # noqa: BLE001
                image = None
                st.error(t("img_error"))

        if not API_KEY:
            st.warning(t("need_key"))

        generate_clicked = st.button(t("generate"), type="primary", disabled=not API_KEY)

    if generate_clicked:
        if not user_text.strip() and image is None:
            st.warning(t("need_input"))
        else:
            subject = st.session_state.subject
            language = st.session_state.language
            length = st.session_state.length
            mode_key = mode_id
            primary_model = selected_primary()
            prompt = (
                f"Subject: {subject}\n"
                f"Study mode: {UI_EN['mode_' + mode_key]}\n\n"
                f"Student's topic/question:\n"
                f"{user_text.strip() or '(Please see the attached image.)'}"
            )

            system_instruction = build_system_instruction(
                subject, mode_key, language, length, st.session_state.keep_terms
            )
            meta = {"subject": subject, "mode": mode_key, "language": language}
            st.session_state.last_model = None

            with st.container(border=True):
                render_chips(meta)
                thinking_slot = st.empty()
                try:
                    if mode_key == "mcq":
                        with st.spinner(t("making_mcq")):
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
                            cleaned += "\n\n*" + t("cut_note") + "*"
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
                    st.caption(t("tech_detail", detail=str(exc)[:350]))
    elif st.session_state.ai_result:
        with st.container(border=True):
            render_stored_result(st.session_state.ai_result)

# ---------------------------- NOVA chat tab ---------------------------------
with tab_nova:
    ss = st.session_state
    with st.container(border=True):
        st.subheader(t("nova_title"))
        st.caption(t("nova_caption"))
        history_box = st.container()

        _qps = [("qp_quiz", "qp_quiz_text"), ("qp_plan", "qp_plan_text"),
                ("qp_motivate", "qp_motivate_text"), ("qp_tip", "qp_tip_text")]
        qcols = st.columns(len(_qps))
        for col, (label_key, text_key) in zip(qcols, _qps):
            col.button(t(label_key), key=f"qp_{label_key}", on_click=queue_chat, args=(t(text_key),))

        with st.form("chat_form", clear_on_submit=True):
            f1, f2 = st.columns([6, 1])
            typed = f1.text_input(t("nova_placeholder"), placeholder=t("nova_placeholder"), label_visibility="collapsed")
            sent = f2.form_submit_button("➤")
        new_msg = (typed.strip() if (sent and typed) else "") or ss.pop("chat_pending", "")
        st.button(t("clear_chat"), key="btn_clear_chat", on_click=clear_chat)

        with history_box:
            if not ss.chat and not new_msg:
                with st.chat_message("assistant"):
                    st.markdown(f'<span class="nova-hello">{esc(t("nova_hello"))}</span>', unsafe_allow_html=True)
            for m in ss.chat:
                with st.chat_message(m["role"]):
                    st.markdown(m["content"])
            if new_msg:
                if not API_KEY:
                    st.warning(t("need_key"))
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
                            st.caption(t("tech_detail", detail=str(exc)[:300]))

# ---------------------------- Study Agent tab -------------------------------
with tab_agent:
    ss = st.session_state
    _lvl = user_level()
    _emoji, _name_key = AGENT_FORMS[_lvl - 1]
    with st.container(border=True):
        st.markdown(
            f'<div class="agent-hero"><div class="agent-big">{_emoji}</div><div>'
            f'<div class="agent-name big">{esc(t(_name_key))}</div>'
            f'<div class="agent-lvl">{esc(t("ag_level_line", n=_lvl, title=t(LEVELS[_lvl - 1][1])))}</div>'
            "</div></div>",
            unsafe_allow_html=True,
        )
        st.caption(t("ag_caption"))
        if _lvl < 7:
            _ne, _nk = AGENT_FORMS[_lvl]
            st.markdown(t("ag_next_form", emoji=_ne, name=t(_nk), n=_lvl + 1))
        else:
            st.markdown(t("ag_max_form"))

    with st.container(border=True):
        st.markdown(f"**{t('ag_abilities')}**")
        for _need, _ab in AGENT_ABILITIES:
            if _lvl >= _need:
                st.markdown(f"✅ {t('ab_' + _ab)}")
            else:
                st.markdown(f"🔒 ~~{t('ab_' + _ab)}~~ · {t('ag_locked', n=_need)}")

    with st.container(border=True):
        _clicked = None
        for _row in (AGENT_ACTIONS[:3], AGENT_ACTIONS[3:]):
            _cols = st.columns(3)
            for _col, (_need, _kind) in zip(_cols, _row):
                if _col.button(t("ag_btn_" + _kind), key=f"agb_{_kind}", disabled=(_lvl < _need) or not API_KEY):
                    _clicked = _kind
        st.toggle(t("ag_autopilot"), key="agent_autopilot", disabled=_lvl < 7)

        if _clicked == "battle" and not ss.exams:
            st.info(t("ag_no_exam"))
        elif _clicked:
            _sys, _prm = agent_ai_request(_clicked)
            _slot = st.empty()
            _slot.markdown(TYPING_HTML, unsafe_allow_html=True)
            _holder = st.empty()
            try:
                with _holder.container():
                    _txt = st.write_stream(stream_text(_prm, None, _sys, "chat", selected_primary(), _slot))
                _slot.empty()
                _txt = _txt if isinstance(_txt, str) else str(_txt)
                _clean = trim_loop(_txt, loose=LOOP_STATE["cut"])
                if _clean != _txt or LOOP_STATE["cut"]:
                    _holder.markdown(_clean)
                ss.agent_report = {"kind": _clicked, "text": _clean}
                agent_say(t("ag_report_ready", title=t("ag_btn_" + _clicked)), "report", "✨")
            except Exception as exc:  # noqa: BLE001
                _slot.empty()
                st.error(friendly_error(exc))
                st.caption(t("tech_detail", detail=str(exc)[:300]))
        elif ss.agent_report:
            st.markdown(f"**{t('ag_btn_' + ss.agent_report['kind'])}**")
            st.markdown(ss.agent_report["text"])

    with st.container(border=True):
        st.fragment(run_every=15)(agent_feed_view)()

# ---------------------------- Study Guard tab -------------------------------
with tab_guard:
    ss = st.session_state
    with st.container(border=True):
        st.subheader(t("gt_title"))
        st.caption(t("gt_caption"))
        st.radio(
            t("cam_source"),
            GUARD_SOURCES,
            key="guard_source",
            horizontal=True,
            format_func=lambda s_: t("src_browser") if s_ == "browser" else t("src_pc"),
            help=t("src_help"),
        )
        if ss.guard_source == "browser":
            st.radio(
                t("cam_facing_label"),
                ["user", "environment"],
                key="guard_facing",
                horizontal=True,
                format_func=lambda f_: t("cam_front") if f_ == "user" else t("cam_back"),
            )
        if ss.guard_source == "webcam" and cv2 is None:
            st.warning(t("cv_warn"))
        st.checkbox(t("consent"), key="guard_consent")
        g1, g2 = st.columns(2)
        g1.toggle(t("enable_guard"), key="guard_on",
                  disabled=not (ss.guard_consent and (cv2 is not None or ss.guard_source == "browser")))
        g2.toggle(t("only_focus"), key="guard_only_focus")
        g3, g4 = st.columns(2)
        g3.slider(t("check_every"), 15, 180, step=5, key="guard_interval")
        if ss.guard_source == "webcam":
            g4.number_input(t("cam_number"), min_value=0, max_value=5, step=1, key="guard_cam_index")
        st.toggle(t("show_preview"), key="guard_preview")

        b1, b2 = st.columns(2)
        if b1.button(t("test_pc"), disabled=not (API_KEY and ss.guard_consent and cv2 is not None and ss.guard_source == "webcam")):
            with st.spinner(t("looking")):
                try:
                    res = guard_check_webcam()
                    emoji, _lbl, _c = GUARD_STYLE[res["state"]]
                    st.success(f"{emoji} {t('g_' + res['state'])}: {res['reason']}")
                except Exception as exc:  # noqa: BLE001
                    st.error(friendly_error(exc))
                    st.caption(t("tech_detail", detail=str(exc)[:300]))
        if b2.button(t("resume_guard"), disabled=not ss.guard_suspended):
            ss.guard_suspended = False
            ss.guard_errors = 0
            ss.guard_error = ""

    if ss.guard_on and ss.guard_consent and ss.guard_source == "browser":
        with st.container(border=True):
            st.markdown(f"**{t('browser_cam')}**")
            st.caption(t("browser_cam_caption"))
            st.fragment(guard_browser_panel)()

    with st.container(border=True):
        _view_every = 4 if (ss.guard_on and ss.guard_consent) else None
        st.fragment(run_every=_view_every)(guard_view)()

    with st.expander(t("snap_title")):
        st.caption(t("snap_caption"))
        shot = st.camera_input(t("snap_label"), key="cam_shot")
        if shot is not None and API_KEY:
            data = shot.getvalue()
            digest = hashlib.md5(data).hexdigest()
            if digest != ss.get("last_cam_hash"):
                ss.last_cam_hash = digest
                with st.spinner(t("looking")):
                    try:
                        shot_img = Image.open(io.BytesIO(data)).convert("RGB")
                        shot_img.thumbnail((960, 960))
                        res = analyze_frame(shot_img)
                        record_guard_result(res, "snapshot")
                        emoji, _lbl, _c = GUARD_STYLE[res["state"]]
                        st.success(f"{emoji} {t('g_' + res['state'])}: {res['reason']} — {res['tip']}")
                    except Exception as exc:  # noqa: BLE001
                        st.error(friendly_error(exc))
                        st.caption(t("tech_detail", detail=str(exc)[:300]))

# ---------------------------- Goals tab -------------------------------------
with tab_goals:
    with st.container(border=True):
        st.subheader(t("goals_title"))

        with st.form("todo_form", clear_on_submit=True):
            f1, f2 = st.columns([5, 1])
            new_goal = f1.text_input(t("goal_label"), placeholder=t("goal_placeholder"), label_visibility="collapsed")
            added = f2.form_submit_button(t("add"))

        if added and new_goal.strip():
            st.session_state.todos.append(
                {"id": st.session_state.todo_next_id, "text": new_goal.strip(), "done": False, "xp": False}
            )
            st.session_state.todo_next_id += 1

        todos = st.session_state.todos
        if not todos:
            st.info(t("no_goals"))
        else:
            for item in todos:
                key = f"todo_{item['id']}"
                is_done = goal_done(item)
                label = f"~~{item['text']}~~" if is_done else item["text"]
                row1, row2 = st.columns([10, 1])
                checked = row1.checkbox(label, value=item["done"], key=key)
                if checked and not item.get("xp"):
                    item["xp"] = True  # XP is given once per goal
                    bump_history(goals=1)
                item["done"] = bool(checked)
                row2.button(
                    "🗑️",
                    key=f"del_{item['id']}",
                    on_click=delete_todo,
                    args=(item["id"],),
                    help=t("remove_goal"),
                )

            done_count = sum(1 for g in todos if g["done"])
            st.progress(done_count / len(todos), text=t("goals_progress", done=done_count, total=len(todos)))
            st.button(t("clear_done"), on_click=clear_completed)

    with st.container(border=True):
        st.subheader(t("exams_title"))
        with st.form("exam_form", clear_on_submit=True):
            e1, e2, e3 = st.columns([3, 2, 1])
            ex_name = e1.text_input(t("exam_name"), placeholder=t("exam_name_ph"), label_visibility="collapsed")
            ex_date = e2.date_input(t("exam_date"), value=today_date() + timedelta(days=14), label_visibility="collapsed")
            ex_add = e3.form_submit_button(t("add"))
        if ex_add and ex_name.strip():
            add_exam(ex_name, ex_date)
        if not st.session_state.exams:
            st.caption(t("no_exams"))
        for i, ex in enumerate(st.session_state.exams):
            try:
                days = (date.fromisoformat(ex["date"]) - today_date()).days
            except Exception:  # noqa: BLE001
                continue
            status = t("exam_passed") if days < 0 else (t("exam_is_today") if days == 0 else t("days_left", days=days))
            x1, x2 = st.columns([10, 1])
            x1.markdown(f"**{ex['name']}** · {ex['date']} · {status}")
            x2.button("🗑️", key=f"delexam_{i}", on_click=delete_exam, args=(i,), help=t("remove"))

    with st.container(border=True):
        st.text_area(t("scratchpad"), key="notes", height=140, placeholder=t("scratch_ph"))

# ---------------------------- Flashcards tab --------------------------------
with tab_cards:
    ss = st.session_state
    with st.container(border=True):
        st.subheader(t("fc_title"))
        st.caption(t("fc_caption"))
        topic = st.text_input(t("fc_topic"), placeholder=t("fc_topic_ph"), key="card_topic")
        n_cards = st.slider(t("fc_count"), 3, 15, 8, key="card_count")
        cb1, cb2 = st.columns(2)
        gen_clicked = cb1.button(t("fc_generate"), disabled=not API_KEY, key="btn_fc_gen")
        notes_clicked = cb2.button(t("fc_from_notes"), disabled=not (API_KEY and str(ss.notes).strip()), key="btn_fc_notes")
        if gen_clicked or notes_clicked:
            src_topic = topic.strip() if gen_clicked else str(ss.notes).strip()[:1500]
            if not src_topic:
                st.warning(t("fc_empty_topic"))
            else:
                with st.spinner(t("fc_making")):
                    try:
                        made = generate_cards(src_topic, int(n_cards))
                        st.success(t("fc_made", n=made))
                    except Exception as exc:  # noqa: BLE001
                        st.error(t("fc_fail", err=friendly_error(exc)))

    with st.container(border=True):
        _cards = ss.cards
        _due = due_cards()
        k1, k2, k3 = st.columns(3)
        k1.metric(t("fc_total"), len(_cards))
        k2.metric(t("fc_due"), len(_due))
        k3.metric(t("fc_mastered"), sum(1 for c in _cards if c["box"] >= 4))
        if not _cards:
            st.info(t("fc_no_cards"))
        elif not _due:
            st.success(t("fc_done"))
        else:
            card = _due[0]
            back_html = f'<div class="flash-a">{esc(card["back"])}</div>' if ss.card_show else ""
            st.markdown(
                f'<div class="flash"><div class="flash-q">{esc(card["front"])}</div>{back_html}</div>',
                unsafe_allow_html=True,
            )
            if not ss.card_show:
                st.button(t("fc_show"), on_click=reveal_card, key="btn_fc_show")
            else:
                r1, r2 = st.columns(2)
                r1.button(t("fc_again"), on_click=rate_card, args=(card["id"], False), key="btn_fc_again")
                r2.button(t("fc_got"), on_click=rate_card, args=(card["id"], True), key="btn_fc_got")

    with st.expander(t("fc_add_manual")):
        with st.form("card_form", clear_on_submit=True):
            mf = st.text_input(t("fc_front"))
            mb = st.text_input(t("fc_back"))
            m_add = st.form_submit_button(t("add"))
        if m_add and mf.strip() and mb.strip():
            add_card(mf[:300], mb[:600], ss.subject)
        st.button(t("fc_delete_all"), on_click=delete_all_cards, key="btn_fc_delall")

# ---------------------------- Progress tab ----------------------------------
with tab_stats:
    ss = st.session_state
    hist = ss.history
    days = [today_date() - timedelta(days=i) for i in range(6, -1, -1)]
    mins = [int(hist.get(d.isoformat(), {}).get("minutes", 0)) for d in days]
    labels = [d.isoformat() for d in days]
    total_sessions = sum(int(v.get("sessions", 0)) for v in hist.values())
    total_minutes = sum(int(v.get("minutes", 0)) for v in hist.values())
    week_checks = sum(int(hist.get(d.isoformat(), {}).get("checks", 0)) for d in days)
    week_study = sum(int(hist.get(d.isoformat(), {}).get("studying", 0)) for d in days)
    with st.container(border=True):
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(t("pr_streak"), compute_streak(hist))
        m2.metric(t("pr_sessions"), total_sessions)
        m3.metric(t("pr_total"), f"{total_minutes // 60}h {total_minutes % 60}m")
        m4.metric(t("pr_score7"), f"{round(100 * week_study / week_checks)}%" if week_checks else "—")
        st.markdown(f"**{t('pr_chart')}**")
        chart = pd.DataFrame({t("pr_chart"): mins}, index=labels) if pd is not None else {t("pr_chart"): mins}
        st.bar_chart(chart)

    with st.container(border=True):
        xp = total_xp(hist)
        idx, lkey, nxt, frac = level_info(xp)
        st.markdown(f"**{t('pr_xp')}** — {t('level')} {idx + 1} · {t(lkey)}")
        st.progress(frac, text=t("xp_next", xp=xp, nxt=nxt) if nxt else t("xp_max", xp=xp))
        st.markdown(f"**{t('pr_badges')}**")
        _ach = achievement_state(hist)
        st.markdown(
            "".join(
                f'<span class="chip {"teal" if _ach[a] else "locked"}">{emoji} {esc(t("ach_" + a))}</span>'
                for a, emoji in ACHIEVEMENT_IDS
            ),
            unsafe_allow_html=True,
        )

    with st.container(border=True):
        st.download_button(
            t("pr_export"),
            data=json.dumps(export_payload(), ensure_ascii=False, indent=1),
            file_name="studyflow_backup.json",
            mime="application/json",
            key="dl_backup",
        )
        st.file_uploader(t("pr_import"), type=["json"], key="import_file", on_change=do_import)
        _msg = ss.pop("import_msg", None)
        if _msg == "ok":
            st.success(t("import_ok"))
        elif _msg == "fail":
            st.error(t("import_fail"))
        st.caption(t("pr_saved_public") if PUBLIC_MODE else t("pr_saved_local"))

st.markdown(f'<div class="app-footer">{esc(t("footer"))}</div>', unsafe_allow_html=True)

persist()
