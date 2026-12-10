# StudyFlow AI

A study app with a Pomodoro timer, an AI tutor, **NOVA** (a Jarvis-style assistant), a camera **Study Guard**,
flashcards with spaced repetition, goals, exam countdowns, XP levels (up to *Legend*), focus sounds and progress
tracking. The interface and AI answers work in 26 languages.

## Highlights
- **Study Agent** (🛰️ tab): watches your timer, goals, flashcards and camera, and *evolves* as you level up:
  Scout → Cadet → Tutor → Analyst → Mentor → Strategist → **Prime (Legend)**. Higher levels unlock planning, quizzes,
  focus analysis, weekly reviews, exam battle plans and an automatic recap after every session.
- **Camera Study Guard** with a **front/back camera** choice (browser camera works on PC and phone).
- **🩺 Run AI check** (sidebar → Connect AI) tests your key and models step by step if answers ever fail.

## Run it on your computer (Windows / Mac / Linux)

```bash
python -m pip install -r requirements.txt
cp .env.example .env        # Windows PowerShell: copy .env.example .env   (then put your key inside)
python -m streamlit run app.py
```

Free AI keys: <https://console.groq.com/keys> (starts with `gsk_`) or <https://aistudio.google.com/apikey>.
You can also paste a key in the sidebar under **Connect AI** instead of using `.env`.
On your own computer your goals, cards and progress are saved automatically in `studyflow_data.json`.

## Put it online for everyone (free): Streamlit Community Cloud

1. Create a GitHub repo and upload everything in this folder (`.env` and `secrets.toml` are git-ignored, keep it that way).
2. Go to <https://share.streamlit.io>, choose the repo and `app.py`, press **Deploy**.
3. (Optional) In the app's **Settings → Secrets** you can set it explicitly. The app already turns on public mode by itself when it runs on Streamlit Cloud:
   ```toml
   STUDYFLOW_PUBLIC = "1"
   ```
   Public mode means: no data is stored on the server and every visitor brings their own free AI key.
   Visitors can **Export / Import** their data from the Progress tab to keep it between visits.
4. Share the link. Camera features work on phones because Streamlit Cloud uses HTTPS.

Never put an API key inside `app.py`.

## Privacy
- Study Guard is off until the user ticks a consent box. Snapshots are sent to the AI provider for analysis and are
  never written to disk. The PC webcam option releases the camera after every check.
- In public mode nothing is saved on the server.

## Files
- `.env.example`, `.gitignore`, `.streamlit/config.toml` — dot-files (some upload tools rename them to `_env.example` / `_gitignore`; rename them back)
- `app.py` — the whole app
- `studyflow_cam/index.html` — the browser-camera component (created automatically if missing)
- `requirements.txt`, `.streamlit/config.toml` — dependencies and dark theme
