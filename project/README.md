# AI-Based Career Skill Gap Filler

Flask + SQLite (`.db`) + Bootstrap 5 + Chart.js. Students pick a career, assess their skills, see the gap
(`Gap = Required Level - Current Level`), get AI recommendations (rule-based fallback when no API) and a weekly roadmap.

## 1. Install (Visual Studio Code)
1. Install Python 3.10+. Open the `Skill_Gap_Filler` folder in VS Code.
2. Terminal (Ctrl+`):
   ```
   python -m venv venv
   venv\Scripts\activate          # Windows      (macOS/Linux: source venv/bin/activate)
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` (same folder as `app.py`) and edit:
   - `SECRET_KEY` -> `python -c "import secrets; print(secrets.token_hex(32))"`
   - `DB_PATH` -> path to the SQLite `.db` file (defaults to `database/skill_gap_filler.db`)
   - `ADMIN_EMAIL`, `ADMIN_PASSWORD` -> your admin login (8+ chars). Created automatically on first start.
   - `AI_API_KEY` (optional) with `AI_PROVIDER=anthropic` or `openai`. Leave empty to use the rule-based recommender.

## 2. Database
Run `python database/init_db.py` (or simply start `python app.py`, which initializes `database/skill_gap_filler.db` automatically if missing).
This creates `database/skill_gap_filler.db` with 17 tables and sample data: 5 careers, 28 skills with required levels,
84 quiz questions, 60 verified learning resources.
**Warning:** `init_db.py` drops and recreates tables - do not re-run it on data you want to keep.

## 3. Run
```
python app.py
```
Open http://127.0.0.1:5000 . Register as a student, or log in with the admin from `.env` (redirects to `/admin`).

## 4. Testing
```
pip install -r requirements-dev.txt
python -m pytest tests -q          # unit tests (gap logic, AI-output validation) - no DB needed
python tests/e2e_smoke.py          # end-to-end against your SQLite .db: registers a temp student, walks every page,
                                   # assessment, recommendations (incl. mocked AI/failure), roadmap, admin CRUD, access control
```
Manual checklist: register -> login -> pick career -> assessment -> skill gap -> generate recommendations -> tick roadmap tasks -> progress -> reassess -> regenerate roadmap.

## Project layout
`app.py` factory, `config.py`, `utils.py` (decorators/validation) · `database/` (schema.sql, db_connection.py, init_db.py) ·
`models/` queries · `routes/` one blueprint per area · `services/` (skill_analyzer, ai_recommender, roadmap_generator) ·
`templates/` 13 pages + base/macros/error/password reset · `static/` css, js, vendored Bootstrap/Chart.js (works offline) · `tests/`.

## How it works
- Levels: Beginner 1 ... Expert 5. Gap 0 met, 1 low, 2 medium, >=3 high priority.
- **Weak** = assessed, gap 1-2. **Missing** = assessed, gap >= 3. **Not assessed** = no result yet; shown separately and never counted as 0.
- Learning order = gap x career-skill importance.
- Assessment level = 60% quiz + 40% self-rating when both exist.
- AI receives only skill names/levels (no name or email) and may only reference resources by id from the verified list.
  Output is strictly validated (known skills, duration/hour limits, HTML stripped, invented ids dropped); on any failure the rule-based fallback is used and the reason is stored.
- Security: hashed passwords, sessions, CSRF on every POST, parameterised SQL, role checks on admin routes, per-student data checks, upload validation, keys only in `.env`.

## Notes
- Forgot password: with no SMTP configured, the reset link is printed in the server console in development mode.
- Resource links were seeded from well-known official sites but not link-checked automatically; admin > Resources lets you verify/unverify. Only verified links are shown.
- Production: set `APP_ENV=production`, `SESSION_COOKIE_SECURE=true`, serve via gunicorn/waitress behind HTTPS.
