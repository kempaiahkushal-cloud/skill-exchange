# SkillExchange – Student Skill Exchange & Mentorship Platform

React + Flask + SQLAlchemy (MySQL-ready) + Flask-SocketIO. Students find mentors by skill, send a request, and once it is
**accepted** they get a real-time one-to-one chat, can schedule sessions, review each other, and use AI tools.
Diagrams, algorithm details, evaluation and security checklist: **[docs/DESIGN.md](docs/DESIGN.md)**.

## Features
| Area | What you get |
|---|---|
| Core | JWT auth · skills (teach **and** learn) · mentorship requests · accepted-only chat · block / report |
| Real-time | Socket.IO messaging, typing indicator, read receipts, unread badges, live notifications (bell + toasts) |
| Sessions | Propose → confirm → complete from chat, calendar-style Sessions page, chat system messages |
| Trust | 1–5★ reviews, badges, mentor profiles, dashboard with stats and hours |
| ✨ AI | Own explainable **matching algorithm** · learning-path generator · session-time detection from chat · session summaries & action items · smart replies · intro-message drafter · bio helper · rule-based moderation |
| UX | Dark mode · ⌘K command palette · skeletons · animated score rings · mobile bottom navigation · reduced-motion support |

## Run it
```bash
# 1) backend  (port 5001; SQLite by default, set DATABASE_URL for MySQL)
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional: SECRET_KEY, DATABASE_URL, ANTHROPIC_API_KEY
python seed.py                  # applies migrations + 60 demo students (password: password123)
python run.py

# 2) frontend (port 5173)
cd frontend && npm install && cp .env.example .env && npm run dev
```
Demo logins: `alice@example.com`, `bob@example.com`, `carol@example.com` (password `password123`; also `student1…57@example.com`).
Use a normal window + an incognito window to chat between two students.

Why 5001, not 5000? macOS AirPlay Receiver occupies 5000 and answers 403.

### Turn on Claude (optional)
Put `ANTHROPIC_API_KEY=…` in `backend/.env` and restart. Without a key – or on any API error/timeout – every AI feature falls back to
rule-based logic, so the app always works. Model is configurable with `AI_MODEL` (default `claude-haiku-5-5`).

## Tests, evaluation, CI
```bash
cd backend && pytest                 # 16 tests: security, sessions, reviews, AI, matching
python evaluate_matching.py          # P@5 / NDCG@5 vs baselines (for your report)
cd frontend && npm test              # Vitest + Testing Library
```
GitHub Actions (`.github/workflows/ci.yml`) runs all of the above on every push.

## Database migrations
`backend/migrations/` holds the Alembic migration; `run.py` and `seed.py` apply it automatically. After changing models:
```bash
cd backend && export FLASK_APP=run.py
flask db migrate -m "describe change" && flask db upgrade
```
For MySQL: create the DB (`CREATE DATABASE skill_exchange CHARACTER SET utf8mb4;`) and set
`DATABASE_URL=mysql+pymysql://user:pass@localhost:3306/skill_exchange`.

## Known limitations (be upfront about these in your viva)
- Rate limiter and socket-session map are in-memory → single process. Use Redis (Socket.IO message queue) to scale out.
- JWT is kept in `localStorage` (simple, but XSS-sensitive). An httpOnly cookie would be the production choice.
- No email notifications / password reset (in-app notifications only).
- Matching is evaluated on synthetic data; the Claude-powered paths are tested with a mocked model, not a live API.
- Developed and tested on SQLite; the schema is MySQL-compatible but not yet exercised against a MySQL server.

## Troubleshooting
CORS / socket won't connect → add the frontend URL to `CORS_ORIGINS` in `backend/.env` · green dot in the header = socket live ·
`Path doesn't exist: migrations` → fixed by the absolute path in `app/__init__.py`; run from anywhere.
