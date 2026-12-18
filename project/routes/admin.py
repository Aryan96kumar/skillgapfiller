"""Admin dashboard. Every route requires role = admin (admin_required)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlite3 import IntegrityError

from database.db_connection import execute, query, transaction
from utils import admin_required, clean_text, current_user, to_int

bp = Blueprint("admin", __name__, url_prefix="/admin")

RESOURCE_TYPES = ["youtube", "course", "documentation", "practice", "challenge"]
TABS = ["stats", "students", "careers", "skills", "requirements", "questions", "resources"]


def _back(tab, **kw):
    return redirect(url_for("admin.dashboard", tab=tab, **kw))


@bp.route("/")
@bp.route("")
@admin_required
def dashboard():
    tab = request.args.get("tab") if request.args.get("tab") in TABS else "stats"
    one = lambda sql: query(sql, one=True)  # noqa: E731  (constant SQL only)
    stats = {
        "students": one("SELECT COUNT(*) n FROM users WHERE role='student'")["n"],
        "active": one("SELECT COUNT(*) n FROM users WHERE role='student' AND is_active=1")["n"],
        "careers": one("SELECT COUNT(*) n FROM careers")["n"],
        "skills": one("SELECT COUNT(*) n FROM skills")["n"],
        "questions": one("SELECT COUNT(*) n FROM assessment_questions")["n"],
        "resources": one("SELECT COUNT(*) n FROM learning_resources")["n"],
        "verified": one("SELECT COUNT(*) n FROM learning_resources WHERE is_verified=1")["n"],
        "attempts": one("SELECT COUNT(*) n FROM assessment_attempts")["n"],
        "avg_score": one("SELECT ROUND(AVG(score_percent),1) n FROM assessment_attempts WHERE total_questions>0")["n"],
        "tasks_done": one("SELECT COUNT(*) n FROM roadmap_tasks WHERE is_completed=1")["n"],
        "rec_ai": one("SELECT COUNT(*) n FROM ai_recommendations WHERE source='ai'")["n"],
        "rec_fallback": one("SELECT COUNT(*) n FROM ai_recommendations WHERE source='fallback'")["n"],
    }
    per_career = query("SELECT c.title, COUNT(u.id) AS students FROM careers c "
                       "LEFT JOIN users u ON u.selected_career_id=c.id AND u.role='student' "
                       "GROUP BY c.id, c.title ORDER BY c.id")
    students = query(
        "SELECT u.id, u.full_name, u.email, u.is_active, u.created_at, u.last_login, c.title AS career, "
        "(SELECT COUNT(*) FROM user_skills us WHERE us.user_id=u.id) AS skills_assessed, "
        "(SELECT COUNT(*) FROM roadmap_tasks t JOIN learning_roadmaps r ON r.id=t.roadmap_id "
        " WHERE r.user_id=u.id AND t.is_completed=1) AS tasks_done "
        "FROM users u LEFT JOIN careers c ON c.id=u.selected_career_id WHERE u.role='student' ORDER BY u.id DESC")
    careers = query("SELECT c.*, (SELECT COUNT(*) FROM career_skills cs WHERE cs.career_id=c.id) AS skill_count "
                    "FROM careers c ORDER BY c.id")
    skills = query("SELECT s.*, (SELECT COUNT(*) FROM assessment_questions q WHERE q.skill_id=s.id) AS question_count "
                   "FROM skills s ORDER BY s.category, s.name")
    req_career = to_int(request.args.get("career_id"), careers[0]["id"] if careers else None)
    requirements = query("SELECT cs.skill_id, s.name, s.category, cs.required_level, cs.importance "
                         "FROM career_skills cs JOIN skills s ON s.id=cs.skill_id WHERE cs.career_id=? "
                         "ORDER BY cs.importance DESC, s.name", (req_career,)) if req_career else []
    q_skill = to_int(request.args.get("skill_id"))
    questions = query("SELECT q.id, q.skill_id, q.question_text, q.difficulty, q.explanation, q.is_active, "
                      "s.name AS skill_name "
                      "FROM assessment_questions q JOIN skills s ON s.id=q.skill_id "
                      "WHERE (? IS NULL OR q.skill_id=?) ORDER BY s.name, q.id", (q_skill, q_skill))
    if questions:
        marks = ",".join(["?"] * len(questions))
        opts = query(f"SELECT id, question_id, option_text, is_correct FROM assessment_options "
                     f"WHERE question_id IN ({marks}) ORDER BY id", tuple(q["id"] for q in questions))
        for q in questions:
            q["options"] = [o for o in opts if o["question_id"] == q["id"]]
    resources = query("SELECT r.*, s.name AS skill_name FROM learning_resources r "
                      "LEFT JOIN skills s ON s.id=r.skill_id ORDER BY r.is_verified, r.resource_type, r.title")
    return render_template("admin.html", tab=tab, stats=stats, per_career=per_career, students=students,
                           careers=careers, skills=skills, requirements=requirements, req_career=req_career,
                           questions=questions, q_skill=q_skill, resources=resources,
                           resource_types=RESOURCE_TYPES, categories=sorted({s["category"] for s in skills}))


# ---------------------------------------------------------------- students
@bp.route("/students/<int:uid>/toggle", methods=["POST"])
@admin_required
def toggle_student(uid):
    row = query("SELECT id, is_active FROM users WHERE id=? AND role='student'", (uid,), one=True)
    if row:
        execute("UPDATE users SET is_active=? WHERE id=?", (0 if row["is_active"] else 1, uid))
        flash("Student account " + ("disabled." if row["is_active"] else "enabled."), "success")
    return _back("students")


@bp.route("/students/<int:uid>/delete", methods=["POST"])
@admin_required
def delete_student(uid):
    if uid != current_user()["id"]:
        execute("DELETE FROM users WHERE id=? AND role='student'", (uid,))
        flash("Student and all their data deleted.", "success")
    return _back("students")


# ---------------------------------------------------------------- careers
@bp.route("/careers/save", methods=["POST"])
@admin_required
def save_career():
    cid = to_int(request.form.get("id"))
    title = clean_text(request.form.get("title"), 100)
    desc = clean_text(request.form.get("description"), 500)
    overview = clean_text(request.form.get("overview"), 3000)
    icon = clean_text(request.form.get("icon"), 40) or "bi-briefcase"
    if not icon.startswith("bi-") or not icon.replace("-", "").isalnum():
        icon = "bi-briefcase"
    active = 1 if request.form.get("is_active") else 0
    if not title or not desc or not overview:
        flash("Title, description and overview are required.", "danger")
        return _back("careers")
    try:
        if cid:
            execute("UPDATE careers SET title=?, description=?, overview=?, icon=?, is_active=? WHERE id=?",
                    (title, desc, overview, icon, active, cid))
        else:
            execute("INSERT INTO careers (title, description, overview, icon, is_active) VALUES (?,?,?,?,?)",
                    (title, desc, overview, icon, active))
        flash("Career saved.", "success")
    except IntegrityError:
        flash("A career with that title already exists.", "danger")
    return _back("careers")


@bp.route("/careers/<int:cid>/delete", methods=["POST"])
@admin_required
def delete_career(cid):
    execute("DELETE FROM careers WHERE id=?", (cid,))
    flash("Career deleted. Students who selected it must choose a new career.", "success")
    return _back("careers")


# ---------------------------------------------------------------- skills
@bp.route("/skills/save", methods=["POST"])
@admin_required
def save_skill():
    sid = to_int(request.form.get("id"))
    name = clean_text(request.form.get("name"), 100)
    cat = clean_text(request.form.get("category"), 60)
    desc = clean_text(request.form.get("description"), 300) or None
    if not name or not cat:
        flash("Skill name and category are required.", "danger")
        return _back("skills")
    try:
        if sid:
            execute("UPDATE skills SET name=?, category=?, description=? WHERE id=?", (name, cat, desc, sid))
        else:
            execute("INSERT INTO skills (name, category, description) VALUES (?,?,?)", (name, cat, desc))
        flash("Skill saved.", "success")
    except IntegrityError:
        flash("A skill with that name already exists.", "danger")
    return _back("skills")


@bp.route("/skills/<int:sid>/delete", methods=["POST"])
@admin_required
def delete_skill(sid):
    execute("DELETE FROM skills WHERE id=?", (sid,))
    flash("Skill deleted (its requirements, questions and student levels were removed too).", "success")
    return _back("skills")


# ---------------------------------------------------------------- required levels
@bp.route("/requirements/save", methods=["POST"])
@admin_required
def save_requirement():
    cid, sid = to_int(request.form.get("career_id")), to_int(request.form.get("skill_id"))
    level, imp = to_int(request.form.get("required_level"), None, 1, 5), to_int(request.form.get("importance"), None, 1, 5)
    if not (cid and sid and level and imp):
        flash("Choose a skill, a level (1-5) and an importance (1-5).", "danger")
    else:
        try:
            execute("INSERT INTO career_skills (career_id, skill_id, required_level, importance) VALUES (?,?,?,?) "
                    "ON CONFLICT(career_id, skill_id) DO UPDATE SET "
                    "required_level=excluded.required_level, importance=excluded.importance",
                    (cid, sid, level, imp))
            flash("Requirement saved.", "success")
        except IntegrityError:
            flash("Invalid career or skill.", "danger")
    return _back("requirements", career_id=cid)


@bp.route("/requirements/delete", methods=["POST"])
@admin_required
def delete_requirement():
    cid, sid = to_int(request.form.get("career_id")), to_int(request.form.get("skill_id"))
    execute("DELETE FROM career_skills WHERE career_id=? AND skill_id=?", (cid, sid))
    flash("Requirement removed.", "success")
    return _back("requirements", career_id=cid)


# ---------------------------------------------------------------- questions
@bp.route("/questions/save", methods=["POST"])
@admin_required
def save_question():
    qid, sid = to_int(request.form.get("id")), to_int(request.form.get("skill_id"))
    text = clean_text(request.form.get("question_text"), 500)
    diff = request.form.get("difficulty") if request.form.get("difficulty") in ("easy", "medium", "hard") else "medium"
    explanation = clean_text(request.form.get("explanation"), 500) or None
    opts = [clean_text(request.form.get(f"option{i}"), 300) for i in range(1, 5)]
    correct = to_int(request.form.get("correct"), None, 1, 4)
    active = 1 if request.form.get("is_active") else 0
    if not (sid and text and correct) or any(not o for o in opts) or len(set(o.lower() for o in opts)) < 4:
        flash("A question needs a skill, text, four different options and one correct answer.", "danger")
        return _back("questions", skill_id=sid)
    try:
        with transaction() as cur:
            if qid:
                cur.execute(
                    "UPDATE assessment_questions SET skill_id=?, question_text=?, difficulty=?, "
                    "explanation=?, is_active=? WHERE id=?",
                    (sid, text, diff, explanation, active, qid),
                )
                cur.execute("DELETE FROM assessment_options WHERE question_id=?", (qid,))
            else:
                cur.execute(
                    "INSERT INTO assessment_questions (skill_id, question_text, difficulty, explanation, is_active) "
                    "VALUES (?,?,?,?,?)",
                    (sid, text, diff, explanation, active),
                )
                qid = cur.lastrowid
            for i, o in enumerate(opts, 1):
                cur.execute("INSERT INTO assessment_options (question_id, option_text, is_correct) VALUES (?,?,?)",
                            (qid, o, 1 if i == correct else 0))
        flash("Question saved.", "success")
    except IntegrityError:
        flash("Invalid skill.", "danger")
    return _back("questions", skill_id=sid)


@bp.route("/questions/<int:qid>/delete", methods=["POST"])
@admin_required
def delete_question(qid):
    execute("DELETE FROM assessment_questions WHERE id=?", (qid,))
    flash("Question deleted.", "success")
    return _back("questions")


# ---------------------------------------------------------------- resources
@bp.route("/resources/save", methods=["POST"])
@admin_required
def save_resource():
    rid, sid = to_int(request.form.get("id")), to_int(request.form.get("skill_id"))
    title = clean_text(request.form.get("title"), 200)
    url = (request.form.get("url") or "").strip()
    rtype = request.form.get("resource_type")
    category = clean_text(request.form.get("category"), 60)
    desc = clean_text(request.form.get("description"), 300) or None
    verified = 1 if request.form.get("is_verified") else 0
    if not title or not category or rtype not in RESOURCE_TYPES or not url.lower().startswith(("http://", "https://")) \
            or len(url) > 500 or " " in url:
        flash("Title, category, type and a valid http(s) URL are required.", "danger")
        return _back("resources")
    try:
        if rid:
            execute("UPDATE learning_resources SET title=?, url=?, resource_type=?, category=?, skill_id=?, "
                    "description=?, is_verified=? WHERE id=?", (title, url, rtype, category, sid, desc, verified, rid))
        else:
            execute("INSERT INTO learning_resources (title, url, resource_type, category, skill_id, description, "
                    "is_verified) VALUES (?,?,?,?,?,?,?)", (title, url, rtype, category, sid, desc, verified))
        flash("Resource saved." + ("" if verified else " It stays hidden from students until verified."), "success")
    except IntegrityError:
        flash("That URL already exists in the resource list.", "danger")
    return _back("resources")


@bp.route("/resources/<int:rid>/verify", methods=["POST"])
@admin_required
def toggle_verified(rid):
    execute("UPDATE learning_resources SET is_verified=1-is_verified WHERE id=?", (rid,))
    return _back("resources")


@bp.route("/resources/<int:rid>/delete", methods=["POST"])
@admin_required
def delete_resource(rid):
    execute("DELETE FROM learning_resources WHERE id=?", (rid,))
    flash("Resource deleted.", "success")
    return _back("resources")
