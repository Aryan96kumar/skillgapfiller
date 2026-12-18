"""Dashboard and progress tracking (all numbers come from SQLite)."""
from datetime import date, timedelta

from flask import Blueprint, Response, jsonify, render_template

from config import Config
from database.db_connection import query
from models import roadmap as roadmap_model
from services.report_service import build_readiness_report, render_report_csv
from services.skill_analyzer import analyze_skill_gap
from utils import current_user, student_required

bp = Blueprint("progress", __name__)


def _weekly_activity(user_id, weeks=8):
    """Tasks completed and assessments per week for the last `weeks` weeks (Monday-based)."""
    monday = date.today() - timedelta(days=date.today().weekday())
    start_date = (monday - timedelta(weeks=weeks - 1)).isoformat()
    rows = query(
        "SELECT event_type, created_at FROM learning_progress "
        "WHERE user_id=? AND event_type IN ('task_completed', 'assessment') AND date(created_at) >= ?",
        (user_id, start_date),
    )
    by_week = {}
    for r in rows:
        dt = r["created_at"]
        d = dt.date() if hasattr(dt, "date") else date.fromisoformat(str(dt)[:10])
        wk = d - timedelta(days=d.weekday())
        bucket = by_week.setdefault(wk, {"tasks": 0, "assessments": 0})
        if r["event_type"] == "task_completed":
            bucket["tasks"] += 1
        elif r["event_type"] == "assessment":
            bucket["assessments"] += 1
    labels, tasks, assessments = [], [], []
    for i in range(weeks - 1, -1, -1):
        d = monday - timedelta(weeks=i)
        labels.append(d.strftime("%d %b"))
        tasks.append(by_week.get(d, {}).get("tasks", 0))
        assessments.append(by_week.get(d, {}).get("assessments", 0))
    return {"labels": labels, "tasks": tasks, "assessments": assessments}


def _next_steps(user, analysis, counts, has_rec):
    steps = []
    s = analysis["summary"]
    if not user["selected_career_id"]:
        return [{"text": "Choose your target career", "url": "/careers", "icon": "bi-bullseye"}]
    if s["assessed"] == 0:
        steps.append({"text": "Take your first skill assessment", "url": "/assessment", "icon": "bi-ui-checks"})
    elif s["not_assessed"]:
        steps.append({"text": f"Assess the remaining {s['not_assessed']} required skills", "url": "/assessment",
                      "icon": "bi-ui-checks"})
    for g in analysis["learning_order"][:2]:
        steps.append({"text": f"Improve {g['name']} ({g['current_name']} → {g['required_name']})",
                      "url": "/resources", "icon": "bi-mortarboard"})
    if s["assessed"] and not has_rec and analysis["learning_order"]:
        steps.append({"text": "Generate your personalised recommendations", "url": "/ai-recommendations",
                      "icon": "bi-stars"})
    if counts and counts["pending"]:
        nxt = query("SELECT t.title FROM roadmap_tasks t JOIN learning_roadmaps r ON r.id=t.roadmap_id "
                    "WHERE r.user_id=? AND r.career_id=? AND r.status='active' AND t.is_completed=0 "
                    "ORDER BY t.week_number, t.sort_order LIMIT 1",
                    (user["id"], user["selected_career_id"]), one=True)
        if nxt:
            steps.append({"text": f"Next roadmap task: {nxt['title']}", "url": "/roadmap", "icon": "bi-map"})
    return steps[:5]


@bp.route("/dashboard")
@student_required
def dashboard():
    user = current_user()
    analysis = analyze_skill_gap(user["id"])
    rm = roadmap_model.active_roadmap(user["id"], career_id=user["selected_career_id"])
    counts = roadmap_model.progress_counts(rm["id"]) if rm else None
    has_rec = bool(query("SELECT id FROM ai_recommendations WHERE user_id=? AND career_id=? LIMIT 1",
                         (user["id"], user["selected_career_id"] or 0), one=True))
    activity = query("SELECT event_type, description, created_at FROM learning_progress WHERE user_id=? "
                     "ORDER BY id DESC LIMIT 8", (user["id"],))
    return render_template("dashboard.html", analysis=analysis, counts=counts, activity=activity,
                           steps=_next_steps(user, analysis, counts, has_rec))


@bp.route("/api/dashboard-data")
@student_required
def dashboard_data():
    user = current_user()
    a = analyze_skill_gap(user["id"])
    s = a["summary"]
    return jsonify(
        skills={"labels": [x["name"] for x in a["skills"]], "required": [x["required"] for x in a["skills"]],
                "current": [x["current"] for x in a["skills"]]},
        status={"labels": ["Requirement met", "Weak", "Missing", "Not assessed"],
                "values": [s["met"], s["weak"], s["missing"], s["not_assessed"]]},
        weekly=_weekly_activity(user["id"]))


@bp.route("/progress")
@student_required
def progress():
    user = current_user()
    analysis = analyze_skill_gap(user["id"])
    rm = roadmap_model.active_roadmap(user["id"], career_id=user["selected_career_id"])
    counts, pending, weeks = None, [], []
    if rm:
        counts = roadmap_model.progress_counts(rm["id"])
        tasks = roadmap_model.tasks_for(rm["id"])
        weeks = roadmap_model.weeks_grouped(tasks)
        pending = [t for t in tasks if not t["is_completed"]][:8]
    attempts = query("SELECT a.*, c.title AS career_title FROM assessment_attempts a "
                     "LEFT JOIN careers c ON c.id=a.career_id WHERE a.user_id=? ORDER BY a.id DESC LIMIT 10",
                     (user["id"],))
    total_done = query("SELECT COUNT(*) AS n FROM learning_progress WHERE user_id=? AND event_type='task_completed'",
                       (user["id"],), one=True)["n"]
    return render_template("progress.html", analysis=analysis, counts=counts, pending=pending, weeks=weeks,
                           attempts=attempts, total_done=total_done, roadmap=rm)


@bp.route("/api/progress-data")
@student_required
def progress_data():
    user = current_user()
    uid = user["id"]
    # first vs latest assessed level per skill (from the assessment history log)
    rows = query("SELECT lp.skill_id, s.name, lp.level_snapshot, lp.created_at FROM learning_progress lp "
                 "JOIN skills s ON s.id=lp.skill_id WHERE lp.user_id=? AND lp.event_type='assessment' "
                 "ORDER BY lp.id", (uid,))
    skills = {}
    for r in rows:
        e = skills.setdefault(r["skill_id"], {"name": r["name"], "first": r["level_snapshot"], "latest": None})
        e["latest"] = r["level_snapshot"]
    attempts = query("SELECT score_percent, created_at FROM assessment_attempts WHERE user_id=? "
                     "AND total_questions>0 ORDER BY id", (uid,))
    rm = roadmap_model.active_roadmap(uid, career_id=user["selected_career_id"])
    week_rows = roadmap_model.weeks_grouped(roadmap_model.tasks_for(rm["id"])) if rm else []
    return jsonify(
        improvement={"labels": [v["name"] for v in skills.values()], "first": [v["first"] for v in skills.values()],
                     "latest": [v["latest"] for v in skills.values()]},
        weekly=_weekly_activity(uid),
        scores={"labels": [a["created_at"].strftime("%d %b %H:%M") for a in attempts],
                "values": [float(a["score_percent"]) for a in attempts]},
        roadmap={"labels": [f"Week {w['week']}" for w in week_rows],
                 "done": [w["done"] for w in week_rows],
                 "pending": [len(w["tasks"]) - w["done"] for w in week_rows]},
        levels=Config.LEVELS)


@bp.route("/api/report")
@student_required
def api_report():
    return jsonify(build_readiness_report(current_user()))


@bp.route("/api/report/export")
@student_required
def export_report_csv():
    report = build_readiness_report(current_user())
    csv_body = render_report_csv(report)
    return Response(
        csv_body,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=skill_gap_report.csv"},
    )
