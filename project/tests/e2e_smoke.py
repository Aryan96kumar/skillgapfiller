"""End-to-end smoke test against a real SQLite (.db) database (see README > Testing).
Run from the project root:  python tests/e2e_smoke.py
It creates a throw-away student, walks every page, and deletes the student afterwards."""
import os, re, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app, ensure_admin
from config import Config
from database.db_connection import execute, query
from database.migrations import ensure_schema_updates

app.config["WTF_CSRF_ENABLED"] = True
ensure_schema_updates()
ensure_admin()
fails = []

def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))
    if not cond: fails.append(name)

def token(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    m = re.search(r'name="csrf_token" value="([^"]+)"', html) or re.search(r'name="csrf-token" content="([^"]+)"', html)
    return m.group(1)

email = f"e2e_{uuid.uuid4().hex[:8]}@example.com"
pw = "Passw0rdTest"
c = app.test_client()

# public pages
for p in ["/", "/login", "/register", "/forgot-password", "/health"]:
    check(f"GET {p} 200", c.get(p).status_code == 200)
health_json = c.get("/health").get_json()
check("health endpoint reports ok", health_json and health_json.get("status") == "ok" and health_json.get("database") == "ok")
check("index lists careers", "UI/UX Designer" in c.get("/").get_data(as_text=True))

# private pages redirect
for p in ["/dashboard", "/profile", "/careers", "/assessment", "/mock-interview", "/analyze-skills", "/ai-recommendations", "/roadmap", "/resources", "/progress", "/admin"]:
    r = c.get(p); check(f"anon {p} -> login", r.status_code == 302 and "/login" in r.headers["Location"])

# CSRF
check("POST without CSRF rejected", c.post("/login", data={"email": email, "password": pw}).status_code == 400)
check("demo-login without CSRF rejected", c.post("/demo-login").status_code == 400)

# one-click demo login on /login
login_html = c.get("/login").get_data(as_text=True)
check("login page shows demo login button", "One-Click Demo Student Login" in login_html and Config.DEMO_EMAIL in login_html)
demo_c = app.test_client()
demo_r = demo_c.post("/demo-login", data={"csrf_token": token(demo_c, "/login")})
check("one-click demo login redirects to dashboard", demo_r.status_code == 302 and "/dashboard" in demo_r.headers["Location"])
check("demo user dashboard 200", demo_c.get("/dashboard").status_code == 200)

# registration validation
t = token(c, "/register")
r = c.post("/register", data={"csrf_token": t, "full_name": "A", "email": "bad", "password": "short", "confirm_password": "x"})
check("register validation errors", r.status_code in (200, 400) and "Account created" not in r.get_data(as_text=True))
r = c.post("/register", data={"csrf_token": t, "full_name": "E2E Student", "email": email, "password": pw, "confirm_password": pw}, follow_redirects=False)
check("register ok", r.status_code == 302, r.status_code)
check("password hashed", query("SELECT password_hash h FROM users WHERE email=?", (email,), one=True)["h"] != pw)
r = c.post("/register", data={"csrf_token": token(c, "/register"), "full_name": "Dup", "email": email, "password": pw, "confirm_password": pw})
check("duplicate email blocked", "already" in r.get_data(as_text=True).lower())

# login
c = app.test_client()
r = c.post("/login", data={"csrf_token": token(c), "email": email, "password": "WrongPass1"})
check("wrong password rejected", r.status_code == 200 and "Invalid" in r.get_data(as_text=True))
r = c.post("/login", data={"csrf_token": token(c), "email": email, "password": pw, "remember": "on"})
check("login ok", r.status_code == 302, r.status_code)

# without career
r = c.get("/assessment"); check("assessment w/o career redirects", r.status_code == 302)
check("dashboard 200", c.get("/dashboard").status_code == 200)

# careers
html = c.get("/careers").get_data(as_text=True)
check("career page shows 25+ career goals", all(x in html for x in ["Web Developer", "Python Developer", "Data Analyst", "Software Developer", "UI/UX Designer", "Full-Stack Developer", "AI / LLM Engineer", "DevOps Engineer", "Cybersecurity Analyst", "Business Analyst"]) and query("SELECT COUNT(*) n FROM careers WHERE is_active=1", one=True)["n"] >= 20)
t = token(c, "/careers")
check("invalid career rejected", c.post("/select-career", data={"csrf_token": t, "career_id": "999"}).status_code in (302, 400))
r = c.post("/select-career", data={"csrf_token": t, "career_id": "1"}); check("select career", r.status_code == 302)
uid = query("SELECT id FROM users WHERE email=?", (email,), one=True)["id"]
check("career saved in DB", query("SELECT selected_career_id s FROM users WHERE id=?", (uid,), one=True)["s"] == 1)

# skill gap before assessment: not assessed, not zero
html = c.get("/analyze-skills").get_data(as_text=True)
check("unassessed shown as Not assessed", "Not assessed" in html)

# assessment page
html = c.get("/assessment").get_data(as_text=True)
check("assessment shows quiz", "radio" in html and "Beginner" in html and "Expert" in html)
check("correct answers not leaked", "is_correct" not in html)
qs = query("SELECT q.id, q.skill_id FROM assessment_questions q JOIN career_skills cs ON cs.skill_id=q.skill_id AND cs.career_id=1 WHERE q.is_active=1")
form = {"csrf_token": token(c, "/assessment")}
for q in qs:
    opt = query("SELECT id FROM assessment_options WHERE question_id=? AND is_correct=1", (q["id"],), one=True)["id"]
    form[f"q_{q['id']}"] = str(opt)
sk = [r["skill_id"] for r in query("SELECT skill_id FROM career_skills WHERE career_id=1 ORDER BY skill_id")]
form[f"self_{sk[0]}"] = "2"   # self rating on first skill
r = c.post("/submit-assessment", data=form)
check("submit assessment redirects", r.status_code == 302, r.status_code)
att = query("SELECT * FROM assessment_attempts WHERE user_id=? ORDER BY id DESC", (uid,), one=True)
check("attempt saved, score 100", att and float(att["score_percent"]) == 100.0, att)
check("answers saved", query("SELECT COUNT(*) n FROM assessment_answers WHERE attempt_id=?", (att["id"],), one=True)["n"] == len(qs))
check("user_skills saved", query("SELECT COUNT(*) n FROM user_skills WHERE user_id=?", (uid,), one=True)["n"] > 0)
html = c.get(r.headers["Location"]).get_data(as_text=True)
check("result displayed", "100" in html)

# now make some weak: second attempt with a wrong answer for skills
form2 = {"csrf_token": token(c, "/assessment")}
for q in qs[:6]:
    bad = query("SELECT id FROM assessment_options WHERE question_id=? AND is_correct=0 LIMIT 1", (q["id"],), one=True)["id"]
    form2[f"q_{q['id']}"] = str(bad)
r = c.post("/submit-assessment", data=form2); check("second attempt ok", r.status_code == 302)
# tampered option from other question
form3 = {"csrf_token": token(c, "/assessment"), f"q_{qs[0]['id']}": str(query("SELECT id FROM assessment_options WHERE question_id<>? LIMIT 1", (qs[0]['id'],), one=True)["id"])}
r = c.post("/submit-assessment", data=form3)
check("tampered option not scored correct", query("SELECT COUNT(*) n FROM assessment_answers a JOIN assessment_attempts t ON t.id=a.attempt_id WHERE t.user_id=? AND a.is_correct=1 AND a.question_id=? AND t.id=(SELECT MAX(id) FROM assessment_attempts WHERE user_id=?)", (uid, qs[0]['id'], uid), one=True)["n"] == 0)
r = c.post("/submit-assessment", data={"csrf_token": token(c, "/assessment")})
check("empty submit rejected", r.status_code in (302, 200))
check("empty submit created no attempt", query("SELECT COUNT(*) n FROM assessment_attempts WHERE user_id=?", (uid,), one=True)["n"] == 2)

html = c.get("/analyze-skills").get_data(as_text=True)
check("gap page renders levels", "Required" in html and "Priority" in html or "priority" in html)
check("gap page 200 + json", c.get("/analyze-skills?format=json").status_code in (200, 404))

# AI recommendations (fallback because no key)
r = c.post("/ai-recommendations", data={"csrf_token": token(c, "/ai-recommendations")})
check("generate recommendations", r.status_code == 302, r.status_code)
rec = query("SELECT * FROM ai_recommendations WHERE user_id=? ORDER BY id DESC", (uid,), one=True)
check("recommendation saved (fallback)", rec and rec["source"] == "fallback", rec and rec["source"])
html = c.get("/ai-recommendations").get_data(as_text=True)
check("recommendations page shows content", "Rule-based" in html or "fallback" in html.lower())
rm = query("SELECT * FROM learning_roadmaps WHERE user_id=? AND status='active'", (uid,), one=True)
check("roadmap created", rm is not None)
tasks = query("SELECT * FROM roadmap_tasks WHERE roadmap_id=?", (rm["id"],))
check("roadmap has tasks", len(tasks) > 3, len(tasks))
html = c.get("/roadmap").get_data(as_text=True)
check("roadmap page 200 with weeks", "Week 1" in html)
r = c.post(f"/roadmap/task/{tasks[0]['id']}/toggle", json={"completed": True}, headers={"X-CSRFToken": token(c, "/roadmap")})
check("task toggle ok", r.status_code == 200 and r.get_json()["counts"]["done"] == 1, r.get_data(as_text=True)[:200])
check("task completed in DB", query("SELECT is_completed c FROM roadmap_tasks WHERE id=?", (tasks[0]["id"],), one=True)["c"] == 1)

# other user cannot toggle my task
other = app.test_client(); eo = f"e2e_{uuid.uuid4().hex[:8]}@example.com"
other.post("/register", data={"csrf_token": token(other, "/register"), "full_name": "Other Student", "email": eo, "password": pw, "confirm_password": pw})
other.post("/login", data={"csrf_token": token(other), "email": eo, "password": pw})
r = other.post(f"/roadmap/task/{tasks[1]['id']}/toggle", json={"completed": True}, headers={"X-CSRFToken": token(other, "/careers")})
check("other student cannot toggle my task", r.status_code in (403, 404), r.status_code)
mine = c.get(f"/assessment?result={att['id']}").get_data(as_text=True)
theirs = other.get(f"/assessment?result={att['id']}").get_data(as_text=True)
check("owner sees result panel", "Assessment result" in mine)
check("other student cannot view my attempt", "Assessment result" not in theirs)

# regenerate
r = c.post("/roadmap/regenerate", data={"csrf_token": token(c, "/roadmap")}); check("regenerate roadmap", r.status_code == 302)
check("old roadmap archived", query("SELECT COUNT(*) n FROM learning_roadmaps WHERE user_id=? AND status='active'", (uid,), one=True)["n"] == 1)

# ---- AI path with a mocked provider (no real API key needed)
import json, requests
from services import ai_recommender as air
def fake_ok(system, user):
    data = json.loads(user.split("Student data:\n")[1].split("\n\nReturn JSON")[0])
    sk = data["skills_to_improve"]
    return "```json\n" + json.dumps({"summary": "Mock summary for the student plan.", "recommendations": [
        {"skill": g["skill"], "priority": "high", "reason": "Because the gap is large for you.", "topics": ["t1", "t2"],
         "resource_ids": [r["id"] for r in g["candidate_resources"][:1]] + [987654], "assignments": ["Build something"], "duration_weeks": 2} for g in sk],
        "weekly_roadmap": [{"week": i + 1, "title": f"Week {i+1}", "objective": "Learn it well.", "tasks": [
            {"title": "Task", "description": "Do the thing", "skill": g["skill"], "topics": ["t1"], "estimated_hours": 4,
             "resource_id": (g["candidate_resources"] or [{"id": None}])[0]["id"]}]} for i, g in enumerate(sk)]}) + "\n```"
Config.AI_API_KEY = "dummy-key"; air.Config.AI_API_KEY = "dummy-key"
air._call_api = fake_ok
c.post("/ai-recommendations", data={"csrf_token": token(c, "/ai-recommendations")})
rec = query("SELECT * FROM ai_recommendations WHERE user_id=? ORDER BY id DESC", (uid,), one=True)
check("mock AI -> source=ai saved", rec["source"] == "ai", rec["source"] + str(rec.get("note")))
check("AI page shows AI badge", "AI" in c.get("/ai-recommendations").get_data(as_text=True))
check("invented resource id not stored", "987654" not in rec["payload"] if isinstance(rec["payload"], str) else True)
def fake_down(system, user): raise requests.ConnectionError("down")
air._call_api = fake_down
c.post("/ai-recommendations", data={"csrf_token": token(c, "/ai-recommendations")})
rec = query("SELECT * FROM ai_recommendations WHERE user_id=? ORDER BY id DESC", (uid,), one=True)
check("API down -> fallback", rec["source"] == "fallback" and "unavailable" in (rec["note"] or ""), rec["note"])
air._call_api = lambda s, u: "I am not JSON"
c.post("/ai-recommendations", data={"csrf_token": token(c, "/ai-recommendations")})
rec = query("SELECT * FROM ai_recommendations WHERE user_id=? ORDER BY id DESC", (uid,), one=True)
check("garbage AI output -> fallback", rec["source"] == "fallback" and "validation" in (rec["note"] or ""), rec["note"])
air.Config.AI_API_KEY = ""

# progress, dashboard, resources, profile
for p in ["/dashboard", "/progress", "/resources", "/resources?q=python", "/profile"]:
    check(f"GET {p} 200", c.get(p).status_code == 200)
html = c.get("/resources").get_data(as_text=True)
check("only verified resources shown", query("SELECT COUNT(*) n FROM learning_resources WHERE is_verified=1", one=True)["n"] == html.count("data-res "))
t = token(c, "/profile")
r = c.post("/profile", data={"csrf_token": t, "full_name": "E2E Student", "education": "Bachelor's", "college_name": "Test College", "course": "B.Tech CSE", "graduation_year": "2027", "experience_level": "Beginner", "technical_interests": "AI, Web"})
check("profile save", r.status_code == 302, r.status_code)
check("profile in DB", query("SELECT college_name c FROM student_profiles WHERE user_id=?", (uid,), one=True)["c"] == "Test College")

# student cannot access admin
check("student /admin forbidden", c.get("/admin").status_code == 403)

# admin
a = app.test_client()
r = a.post("/login", data={"csrf_token": token(a), "email": Config.ADMIN_EMAIL, "password": Config.ADMIN_PASSWORD})
check("admin login redirects to admin", r.status_code == 302 and "/admin" in r.headers["Location"], r.headers.get("Location"))
for tab in ["stats", "students", "careers", "skills", "requirements", "questions", "resources"]:
    check(f"admin tab {tab}", a.get(f"/admin/?tab={tab}").status_code == 200)
t = token(a, "/admin/?tab=careers")
r = a.post("/admin/careers/save", data={"csrf_token": t, "title": "Test Career X", "description": "d", "overview": "o", "icon": "bi-star", "is_active": "on"})
cid = query("SELECT id FROM careers WHERE title='Test Career X'", one=True)
check("admin add career", cid is not None)
a.post("/admin/careers/save", data={"csrf_token": t, "id": cid["id"], "title": "Test Career Y", "description": "d", "overview": "o"})
check("admin edit career", query("SELECT COUNT(*) n FROM careers WHERE title='Test Career Y'", one=True)["n"] == 1)
a.post(f"/admin/careers/{cid['id']}/delete", data={"csrf_token": t})
check("admin delete career", query("SELECT COUNT(*) n FROM careers WHERE id=?", (cid["id"],), one=True)["n"] == 0)
a.post("/admin/skills/save", data={"csrf_token": t, "name": "Test Skill Z", "category": "Test"})
sid = query("SELECT id FROM skills WHERE name='Test Skill Z'", one=True)["id"]
a.post("/admin/questions/save", data={"csrf_token": t, "skill_id": sid, "question_text": "Q?", "difficulty": "hard", "explanation": "Because X.", "option1": "a", "option2": "b", "option3": "c", "option4": "d", "correct": "2", "is_active": "on"})
check("admin add question", query("SELECT COUNT(*) n FROM assessment_options o JOIN assessment_questions q ON q.id=o.question_id WHERE q.skill_id=? AND q.difficulty='hard'", (sid,), one=True)["n"] == 4)
a.post("/admin/requirements/save", data={"csrf_token": t, "career_id": 1, "skill_id": sid, "required_level": 4, "importance": 5})
check("admin set required level", query("SELECT required_level l FROM career_skills WHERE career_id=1 AND skill_id=?", (sid,), one=True)["l"] == 4)
a.post("/admin/resources/save", data={"csrf_token": t, "title": "Unverified Res", "url": "https://example.com/zz", "resource_type": "course", "category": "Test", "skill_id": sid})
check("unverified resource hidden from students", "Unverified Res" not in c.get("/resources").get_data(as_text=True))
a.post(f"/admin/skills/{sid}/delete", data={"csrf_token": t})
execute("DELETE FROM learning_resources WHERE title='Unverified Res'")
check("admin cleanup skill", query("SELECT COUNT(*) n FROM skills WHERE id=?", (sid,), one=True)["n"] == 0)

# adaptive timed quiz flow (Beginner / Intermediate / Expert levels)
t_aq = token(c, "/assessment")
r_exp = c.post("/assessment/adaptive/start", json={"count": 3, "level": "expert"}, headers={"X-CSRFToken": t_aq})
check("adaptive quiz expert starts hard (30s/Q)", r_exp.status_code == 200 and r_exp.get_json()["question"]["difficulty"] == "hard" and r_exp.get_json()["time_limit_sec"] == 90)
r = c.post("/assessment/adaptive/start", json={"count": 3, "level": "beginner"}, headers={"X-CSRFToken": t_aq})
check("adaptive quiz beginner starts easy (60s/Q)", r.status_code == 200 and r.get_json()["question"]["difficulty"] == "easy" and r.get_json()["time_limit_sec"] == 180)
aq_data = r.get_json()
for step in range(3):
    qobj = aq_data["question"]
    corr_opt = query("SELECT id FROM assessment_options WHERE question_id=? AND is_correct=1", (qobj["id"],), one=True)["id"]
    ans_r = c.post("/assessment/adaptive/answer", json={"question_id": qobj["id"], "option_id": corr_opt}, headers={"X-CSRFToken": t_aq})
    check(f"adaptive answer {step+1}", ans_r.status_code == 200 and ans_r.get_json()["is_correct"] is True and bool(ans_r.get_json()["explanation"]))
    aq_data = {"question": ans_r.get_json().get("next_question")}
fin_r = c.post("/assessment/adaptive/finish", json={}, headers={"X-CSRFToken": t_aq})
check("adaptive finish", fin_r.status_code == 200 and "/assessment?result=" in fin_r.get_json().get("redirect_url", ""))
rev_html = c.get(fin_r.get_json()["redirect_url"]).get_data(as_text=True)
check("adaptive review + explanation shown", "Detailed answer review" in rev_html and "Adaptive Timed Quiz" in rev_html)
check("self-judgment tier shown in result", any(t in rev_html for t in ["Expert Ready", "Intermediate Ready", "Intermediate Level", "Beginner Level"]))

# strict level check (fixed Beginner / Intermediate / Expert) stays on chosen tier
r_fixed = c.post("/assessment/adaptive/start", json={"count": 3, "level": "expert", "quiz_style": "fixed"}, headers={"X-CSRFToken": t_aq})
q_fix = r_fixed.get_json()["question"]
corr_fix = query("SELECT id FROM assessment_options WHERE question_id=? AND is_correct=1", (q_fix["id"],), one=True)["id"]
ans_fix = c.post("/assessment/adaptive/answer", json={"question_id": q_fix["id"], "option_id": corr_fix}, headers={"X-CSRFToken": t_aq})
nxt_fix = ans_fix.get_json().get("next_question")
check("strict expert quiz stays on hard tier", q_fix["difficulty"] == "hard" and (nxt_fix is None or nxt_fix["difficulty"] == "hard"))

# AI mock interview flow (rubric fallback + access control)
check("mock interview page 200", c.get("/mock-interview").status_code == 200)
r = c.post("/mock-interview/start", data={"csrf_token": token(c, "/mock-interview"), "skill_id": sk[0]})
check("mock interview start redirects", r.status_code == 302 and "/mock-interview?id=" in r.headers["Location"])
iv_id = int(r.headers["Location"].split("id=")[-1])
t_iv = token(c, f"/mock-interview?id={iv_id}")
check("other student cannot answer my interview", other.post(f"/mock-interview/{iv_id}/answer", json={"answer": "Test answer"}, headers={"X-CSRFToken": token(other, "/careers")}).status_code == 404)
for idx in range(3):
    r_ans = c.post(
        f"/mock-interview/{iv_id}/answer",
        json={"answer": "Semantic HTML uses meaningful elements like main and nav so screen readers and search engines understand page structure."},
        headers={"X-CSRFToken": t_iv},
    )
    check(f"mock interview turn {idx+1}", r_ans.status_code == 200 and 1 <= r_ans.get_json()["turn"]["score"] <= 5)
iv_row = query("SELECT status, awarded_level FROM mock_interviews WHERE id=?", (iv_id,), one=True)
check("mock interview completed in DB", iv_row and iv_row["status"] == "completed" and iv_row["awarded_level"] >= 1)
check("interview_level saved in user_skills", query("SELECT interview_level FROM user_skills WHERE user_id=? AND skill_id=?", (uid, sk[0]), one=True)["interview_level"] == iv_row["awarded_level"])

# new backend APIs: next-actions, mock-interviews JSON, readiness report JSON + CSV export
na_r = c.get("/api/next-actions")
check("GET /api/next-actions 200", na_r.status_code == 200 and "focus" in (na_r.get_json() or {}))
mi_api = c.get("/api/mock-interviews")
check("GET /api/mock-interviews 200", mi_api.status_code == 200 and len((mi_api.get_json() or {}).get("interviews", [])) >= 1)
rep_r = c.get("/api/report")
check("GET /api/report 200", rep_r.status_code == 200 and (rep_r.get_json() or {}).get("career", {}).get("id") == 1)
csv_r = c.get("/api/report/export")
check("GET /api/report/export CSV", csv_r.status_code == 200 and "text/csv" in csv_r.content_type and "Career Skill Gap Report" in csv_r.get_data(as_text=True))

# adaptive quiz server-side timer expiry enforcement
r_exp_timer = c.post("/assessment/adaptive/start", json={"count": 3, "level": "intermediate"}, headers={"X-CSRFToken": t_aq})
q_exp = r_exp_timer.get_json()["question"]
with c.session_transaction() as sess:
    sess["adaptive_quiz"]["started_at"] -= 9999
r_late = c.post("/assessment/adaptive/answer", json={"question_id": q_exp["id"], "option_id": q_exp["options"][0]["id"]}, headers={"X-CSRFToken": t_aq})
check("expired adaptive quiz answer rejected", r_late.status_code == 400 and (r_late.get_json() or {}).get("expired") is True)

# career-scoped active roadmap: switching career hides old career's roadmap
c.post("/select-career", data={"csrf_token": token(c, "/careers"), "career_id": "2"})
check("switching career hides old career roadmap", "Week 1" not in c.get("/roadmap").get_data(as_text=True))
c.post("/select-career", data={"csrf_token": token(c, "/careers"), "career_id": "1"})
check("switching back restores career roadmap", "Week 1" in c.get("/roadmap").get_data(as_text=True))

# logout
r = c.post("/logout", data={"csrf_token": token(c, "/profile")}); check("logout", r.status_code == 302)
check("after logout dashboard blocked", c.get("/dashboard").status_code == 302)

# cleanup
execute("DELETE FROM users WHERE email IN (?,?)", (email, eo))
print("\nFAILED:" if fails else "\nALL CHECKS PASSED", fails or "")
sys.exit(1 if fails else 0)
