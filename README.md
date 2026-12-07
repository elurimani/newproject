# Enlango – English Communication Platform (Telugu → English)

Full MVP: FastAPI backend + PostgreSQL/SQLite + AI layer + web frontend (served by the backend).

## Run (3 steps)
1. Install Python 3.10+.
2. `cd backend && ./run.sh`   (Windows: `python -m venv venv`, `venv\Scripts\activate`, `pip install -r requirements.txt`, `copy .env.example .env`, `uvicorn main:app --reload`)
3. Open http://localhost:8000  — API docs at http://localhost:8000/docs

OTP shows on screen while `DEV_MODE=true`. Admin = mobile number listed in `ADMIN_MOBILES` (.env) when that number registers.

## Files
- backend/main.py – all API endpoints (auth, users, placement, courses, lessons, practice, speaking, AI chat, assessments, progress, dashboard, unlock system, admin)
- backend/models.py – the 16 database tables
- backend/ai_service.py – AI teacher (LLM), speech-to-text, text-to-speech, pronunciation scoring, revision tips
- backend/content.py + seed.py – 10 days of lessons (40 lessons) and auto-generated practice questions
- frontend/index.html – all 9 screens

## PostgreSQL
Create DB, then in `.env`: `DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/enlango`

## AI keys (all in backend/.env, optional)
- `OPENAI_API_KEY` → AI teacher with Telugu corrections + Whisper speech-to-text (any OpenAI-compatible URL via OPENAI_BASE_URL)
- `SARVAM_API_KEY` → Telugu/English TTS + speech-to-text
Without keys the app still works: browser voice + browser speech recognition + simple fallback replies.
Use Chrome for best speech recognition.

## Honest limits
- 10 course days included (not 30). Add days: POST /api/admin/days, or extend content.py.
- Pronunciation score is approximate (recognised words vs target).
- SMS OTP: wire MSG91/Twilio inside `send_sms()` in main.py before going live.
- Videos: admin pastes a 3-minute video URL per lesson (Admin screen).
