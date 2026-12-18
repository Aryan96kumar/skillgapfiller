# AI-Based Career Skill Gap Filler

A full-stack career guidance, skill assessment, and personalized learning roadmap web application built with **Flask**, **SQLite (`.db`)**, **Bootstrap 5**, and **Chart.js**.

Students choose a target career, assess their current proficiency through self-ratings, multiple-choice quizzes (standard or adaptive timed mode), and interactive mock interviews, inspect prioritized skill gaps, and generate personalized learning recommendations and an interactive weekly roadmap.

---

## Table of Contents

1. [Features](#features)
2. [Tech Stack](#tech-stack)
3. [Project Structure](#project-structure)
4. [How the Core Logic Works](#how-the-core-logic-works)
5. [Database Schema & Seed Data](#database-schema--seed-data)
6. [Routes & API Endpoints](#routes--api-endpoints)
7. [Environment Variables](#environment-variables)
8. [Local Setup & Running](#local-setup--running)
9. [Testing](#testing)
10. [Security & Production Notes](#security--production-notes)

---

## Features

### Student Workflow
- **Authentication & Account Management**: Registration, login, "Remember me" sessions, logout, timed password reset tokens (`itsdangerous`, valid for 1 hour and invalidated upon password change), and brute-force login throttling (5 failed attempts per `(email, IP)` in 10 minutes).
- **Student Profile**: Manage education, college, course, graduation year, experience level, technical interests, and profile avatar uploads (validated by extension and file magic bytes for PNG, JPG, GIF, WEBP up to 2 MB).
- **Career Goal Selection**: Search and select from **25 active career tracks** (including Web, Full-Stack, Frontend, Backend, Python, Software, Mobile, API/Microservices, Data Analyst, Data Scientist, Data Engineer, ML Engineer, AI/LLM Engineer, BI Developer, Business Analyst, DBA, DevOps, Cloud Architect, SRE, Cybersecurity Analyst, QA Automation, UI/UX Designer, Product Designer, Technical PM, and Accessibility Specialist), each mapped to required skills, target levels (`1–5`), and importance weights (`1–5`).
- **Dual-Mode Skill Assessment**:
  - **Standard / Practice Quiz**: Combine optional `1–5` self-ratings with career-filtered multiple-choice questions, featuring **All / Beginner / Intermediate / Expert** level filters and an optional 10-minute practice challenge timer.
  - **Timed Quiz (Adaptive & Strict Level Check)**: Choose between **Adaptive (auto-adjusts)** or **Strict level check** (`fixed` tier), starting at **Beginner** (`easy`, 60s/question), **Intermediate** (`medium`, 45s/question), or **Expert** (`hard`, 30s/question). Displays instant feedback, detailed answer explanations, and a **Self-Judgment Level Verdict** (`Beginner Level`, `Intermediate Level/Ready`, or `Expert Ready`) on the result card.
  - Unassessed skills are tracked separately as **Not assessed** and are never counted as `0`.
- **AI Mock Interview & Skill Verification Chat** (`/mock-interview`):
  - 3-question adaptive conceptual/practical interview per skill.
  - Uses Anthropic/OpenAI when `AI_API_KEY` is set, or automatically falls back to a curated `INTERVIEW_BANK` and deterministic rubric evaluator (`evaluate_with_rubric`).
  - Scores each answer (`1–5`) with strengths and missing concepts, and blends the awarded level into `user_skills.interview_level`.
- **Skill Gap Analysis & Visualization** (`/analyze-skills`):
  - Computes `Gap = Required Level - Current Level`, categorizes skills as `met`, `weak`, `missing`, or `not_assessed`, ranks learning order, and renders Chart.js bar and radar charts.
- **AI Recommendations & Weekly Roadmap** (`/ai-recommendations`, `/roadmap`):
  - Generates prioritized skill recommendations, topics, practical assignments, and a weekly task plan (up to 12 weeks).
  - Supports **Anthropic** and **OpenAI** server-side without sending student PII (no names or emails). Strictly validates AI JSON responses, strips HTML, enforces computed priorities, and discards any unverified or invented resource IDs.
  - Automatically falls back to the built-in rule-based engine (`skill_playbook.py` + `roadmap_generator.py`) if no API key is configured or if the AI response fails validation/network checks.
  - Students can check off tasks in real time, track estimated hours, and regenerate roadmaps whenever skill levels change.
- **Progress Tracking & Verified Resources** (`/dashboard`, `/progress`, `/resources`):
  - Dynamic notifications bar, weekly activity charts, assessment score trends, first-vs-latest skill improvement comparison, and a searchable/filterable library of admin-verified learning resources.

### Admin Dashboard (`/admin`)
- **Platform Statistics**: Student counts, assessment attempts, average quiz score, completed roadmap tasks, AI vs. rule-based recommendation breakdown, and students-per-career chart.
- **Student Management**: Enable/disable student accounts or permanently delete students and their data.
- **Full Content CRUD**: Create, edit, and delete careers, skills, per-career skill requirements (`required_level`, `importance`), quiz questions/options (with difficulty and explanations), and verify/unverify learning resources.

---

## Tech Stack

- **Backend**: Python 3.10+ (tested on Python 3.14), Flask 3 (`Flask>=3.0,<4`), `Flask-WTF` (CSRF protection), `Werkzeug` (PBKDF2 password hashing & file safety), `itsdangerous`, `requests`, `python-dotenv`
- **Database**: SQLite via Python's standard-library `sqlite3` (`WAL` journal mode, `PRAGMA foreign_keys = ON`), stored in a local `.db` file (`project/database/skill_gap_filler.db`)
- **Frontend**: Jinja2 templates, Bootstrap 5, Bootstrap Icons, and Chart.js (all vendored locally under `project/static/vendor/` so the UI works offline)
- **Testing**: `pytest` (unit tests) + standalone Python end-to-end smoke test (`tests/e2e_smoke.py`)

---

## Project Structure

```text
Skill_Gap_Filler/
├── README.md                              # Complete project documentation
└── project/
    ├── app.py                             # Flask app factory, auto-DB init, CSRF, headers, error handlers
    ├── config.py                          # Environment config, .db path resolution, proficiency constants
    ├── utils.py                           # Auth/role decorators, sanitizers, validators
    ├── requirements.txt                   # Runtime Python dependencies
    ├── requirements-dev.txt               # Dev/test dependencies (pytest)
    ├── .env.example                       # Environment template
    ├── database/
    │   ├── schema.sql                     # 17-table SQLite schema + sample seed data
    │   ├── db_connection.py               # SQLite helpers (query, execute, transaction, timestamp parsing)
    │   ├── init_db.py                     # CLI script to create/reset the .db file from schema.sql
    │   ├── migrations.py                  # Idempotent schema initialization & column/table upgrades
    │   └── skill_gap_filler.db            # Local SQLite database file (created on init/startup)
    ├── models/                            # Parameterized SQL data-access modules
    │   ├── career.py                      # Career & career-skill queries
    │   ├── roadmap.py                     # Roadmaps, grouped weeks, task toggling, progress counts
    │   ├── skill.py                       # Requirements, user levels, quiz questions, verified resources
    │   └── user.py                        # User accounts, profiles, avatars, career selection
    ├── routes/                            # Flask blueprints
    │   ├── admin.py                       # /admin dashboard & CRUD routes
    │   ├── analysis.py                    # /analyze-skills & /api/analysis
    │   ├── assessment.py                  # /assessment, /submit-assessment, adaptive quiz API
    │   ├── auth.py                        # /, /register, /login, /admin/login, /logout, password reset
    │   ├── career.py                      # /careers, /select-career
    │   ├── interview.py                   # /mock-interview, start & turn answer API
    │   ├── profile.py                     # /profile & avatar upload
    │   ├── progress.py                    # /dashboard, /progress, /api/dashboard-data, /api/progress-data
    │   └── recommendation.py              # /ai-recommendations, /roadmap, task toggle, /resources
    ├── services/                          # Core business logic
    │   ├── ai_recommender.py              # AI prompt builder, strict JSON validator, fallback pipeline
    │   ├── mock_interviewer.py            # 3-turn mock interview bank, AI & rubric evaluators
    │   ├── report_service.py              # Readiness report builder & formula-safe CSV exporter
    │   ├── roadmap_generator.py           # Week-fitting & deterministic weekly task generator
    │   ├── skill_analyzer.py              # Gap math, priority ranking, level blending, adaptive picker
    │   └── skill_playbook.py              # Curated topic lists & mini-projects for fallback plans
    ├── static/
    │   ├── css/style.css                  # Custom theme & component styles
    │   ├── js/main.js                     # CSRF fetch helper, adaptive quiz UI, interview chat, modals
    │   ├── js/charts.js                   # Chart.js dashboards & progress visualizations
    │   ├── uploads/                       # Uploaded student profile avatars
    │   └── vendor/                        # Vendored Bootstrap 5, Bootstrap Icons, Chart.js
    ├── templates/                         # 19 Jinja2 HTML templates (public, student, admin, errors)
    └── tests/
        ├── test_logic.py                  # Unit tests for pure logic (no DB required)
        └── e2e_smoke.py                   # Full E2E smoke test against SQLite .db
```

---

## How the Core Logic Works

### Proficiency Scale
Proficiency levels range from `1` to `5`:
`1: Beginner`, `2: Basic`, `3: Intermediate`, `4: Advanced`, `5: Expert`.

### Gap Classification & Priority
For every assessed skill required by the selected career:
- `Gap = Required Level - Current Level`
- `gap <= 0` → **`met`** (no priority)
- `gap == 1` → **`weak`** (`low` priority)
- `gap == 2` → **`weak`** (`medium` priority)
- `gap >= 3` → **`missing`** (`high` priority)
- Skills with no row in `user_skills` → **`not_assessed`** (excluded from gap calculations; readiness is computed over assessed skills as `sum(min(current, required)) / sum(required)`).
- Learning order sorts gaps by `gap × importance` descending, then `importance` descending, then skill name.

### Score Blending (`combine_levels`)
Quiz percentages map to levels (`>=90%` → 5, `>=75%` → 4, `>=55%` → 3, `>=35%` → 2, `<35%` → 1). Available assessment signals are blended as:
- **Without mock interview**: `40%` self-rating + `60%` quiz score
- **With mock interview**: `20%` self-rating + `45%` quiz score + `35%` mock interview score (normalized across whichever scores are present, rounded and clamped to `1–5`).

---

## Database Schema & Seed Data

[schema.sql](file:///c:/Users/xhasi/OneDrive/Desktop/Skill_Gap_Filler/project/database/schema.sql) defines **17 tables**:
- **Users & Careers**: `users`, `student_profiles`, `careers`, `skills`, `career_skills`, `user_skills`
- **Assessments**: `assessment_questions`, `assessment_options`, `assessment_attempts`, `assessment_answers`
- **Mock Interviews**: `mock_interviews`, `mock_interview_turns`
- **Recommendations & Roadmaps**: `learning_resources`, `ai_recommendations`, `learning_roadmaps`, `roadmap_tasks`, `learning_progress`

Pre-loaded sample data includes:
- **25 careers** across software, web, mobile, AI/ML, data, cloud/DevOps, security, product, and design
- **40 skills** with **192 career-skill requirements**
- **120 quiz questions** (Easy/Beginner, Medium/Intermediate, and Hard/Expert tiers with answer explanations) and **480 options**
- **80 verified learning resources**

---

## Routes & API Endpoints

| Area | Routes | Access |
| :--- | :--- | :--- |
| **Public & Auth** | `GET /`, `GET /health`, `GET/POST /register`, `GET/POST /login`, `POST /demo-login`, `GET/POST /admin/login`, `POST /logout`, `GET/POST /forgot-password`, `GET/POST /reset-password/<token>` | Public (CSRF-protected POSTs) |
| **Student Pages** | `GET /dashboard`, `GET/POST /profile`, `GET /careers`, `POST /select-career`, `GET /assessment`, `POST /submit-assessment`, `GET /mock-interview`, `POST /mock-interview/start`, `GET /analyze-skills`, `GET/POST /ai-recommendations`, `GET /roadmap`, `POST /roadmap/regenerate`, `GET /resources`, `GET /progress` | `student_required` |
| **Student JSON & Export APIs** | `POST /assessment/adaptive/start`, `POST /assessment/adaptive/answer`, `POST /assessment/adaptive/finish`, `POST /mock-interview/<id>/answer`, `GET /api/mock-interviews`, `GET /api/analysis`, `GET /api/next-actions`, `POST /roadmap/task/<id>/toggle`, `GET /api/dashboard-data`, `GET /api/progress-data`, `GET /api/report`, `GET /api/report/export` | `student_required` |
| **Admin Panel** | `GET /admin`, `POST /admin/students/<id>/toggle\|delete`, `POST /admin/careers/save\|<id>/delete`, `POST /admin/skills/save\|<id>/delete`, `POST /admin/requirements/save\|delete`, `POST /admin/questions/save\|<id>/delete`, `POST /admin/resources/save\|<id>/verify\|<id>/delete` | `admin_required` |

---

## Environment Variables

Configure these in `project/.env` (copy from [project/.env.example](file:///c:/Users/xhasi/OneDrive/Desktop/Skill_Gap_Filler/project/.env.example)):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | `development` or `production` (`DEBUG` is enabled when `development`) |
| `SECRET_KEY` | *(required in prod)* | Flask session signing key (`python -c "import secrets; print(secrets.token_hex(32))"`) |
| `SESSION_COOKIE_SECURE` | `false` | Set `true` behind HTTPS in production |
| `DB_PATH` | `database/skill_gap_filler.db` | Path to the SQLite `.db` file (relative paths resolve under `project/`) |
| `AI_PROVIDER` | `anthropic` | `anthropic` or `openai` |
| `AI_API_KEY` | *(empty)* | Server-side API key; leave blank to use built-in rule-based & rubric engines |
| `AI_MODEL` | *(empty)* | Optional model override (`claude-sonnet-5-5` / `gpt-4o-mini` defaults) |
| `AI_TIMEOUT_SECONDS` | `60` | HTTP timeout for AI requests |
| `ADMIN_NAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` | `Administrator` / — | Initial admin account created automatically on startup |
| `DEMO_NAME`, `DEMO_EMAIL`, `DEMO_PASSWORD` | `Demo Student` / `demo@example.com` / `DemoUser123` | One-click demo student account shown below the student login form |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | *(empty)* | Optional SMTP settings for password-reset emails (in dev without SMTP, reset links display on the page and console) |

---

## Local Setup & Running

### 1. Create & Activate a Virtual Environment
From the `project/` directory:

**Windows (PowerShell):**
```powershell
cd project
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux (`bash`):**
```bash
cd project
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `.env`
Copy `project/.env.example` to `project/.env` and set `SECRET_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` (and optionally `AI_API_KEY`).

### 3. Initialize or Reset the `.db` Database *(Optional)*
`app.py` automatically creates and seeds `project/database/skill_gap_filler.db` on startup if it does not exist. To initialize or reset the database manually from `project/`:
```powershell
python database/init_db.py
```
> **Warning:** `init_db.py` drops and recreates all tables. Do not run it on a `.db` file containing data you want to keep.

### 4. Start the Application
From `project/`:
```powershell
python app.py
```
Open **http://127.0.0.1:5000** in your browser:
- Register as a student at `/register`, or
- Sign in as admin at `/admin/login` using the credentials configured in `project/.env`.

---

## Testing

Install test dependencies from `project/`:
```powershell
pip install -r requirements-dev.txt
```

- **Unit tests** (pure logic: gap classification, level blending, validators, JSON extraction, AI schema checks, adaptive question picker, rubric evaluator — no database required):
  ```powershell
  python -m pytest tests -v
  ```
- **End-to-end smoke test** (exercises public/private routes, CSRF, registration/login, standard & adaptive quizzes, tampered option rejection, AI mock & fallback paths, roadmap task toggling, mock interviews, profile updates, admin CRUD, and cleanup against the `.db` database):
  ```powershell
  python tests/e2e_smoke.py
  ```

---

## Security & Production Notes

- **Password Security**: Salted hashing via Werkzeug (`generate_password_hash` / `check_password_hash`) and `session.clear()` on login to prevent session fixation.
- **CSRF & Headers**: `Flask-WTF` `CSRFProtect` enforced on all POST forms and `fetch` calls (`X-CSRFToken`), paired with `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, and `Cache-Control: no-store` on dynamic responses.
- **SQL Safety**: All queries use parameterized `?` placeholders; correct quiz answers (`is_correct`) are never sent to the client before grading.
- **Production Deployment**:
  - Set `APP_ENV=production`, `SESSION_COOKIE_SECURE=true`, and a strong random `SECRET_KEY`.
  - Serve behind HTTPS with a WSGI server such as `gunicorn` or `waitress`.
