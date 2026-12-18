"""AI Mock Interview & Skill Verification Chat routes."""
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from database.db_connection import query
from models import skill as skill_model
from services import ai_recommender, mock_interviewer
from utils import current_user, student_required, to_int

bp = Blueprint("interview", __name__)


@bp.route("/mock-interview")
@student_required
def mock_interview():
    user = current_user()
    career_id = user["selected_career_id"]
    career_skills = skill_model.career_requirements(career_id) if career_id else []
    other_skills = query("SELECT id AS skill_id, name, category FROM skills ORDER BY category, name")
    levels = skill_model.user_levels(user["id"])

    selected_id = to_int(request.args.get("id"))
    active = None
    if selected_id:
        active = mock_interviewer.get_interview(user["id"], selected_id)
    if not active:
        latest_open = query(
            "SELECT id FROM mock_interviews WHERE user_id=? AND status='in_progress' ORDER BY id DESC LIMIT 1",
            (user["id"],),
            one=True,
        )
        if latest_open:
            active = mock_interviewer.get_interview(user["id"], latest_open["id"])

    history = query(
        "SELECT m.*, s.name AS skill_name FROM mock_interviews m JOIN skills s ON s.id=m.skill_id "
        "WHERE m.user_id=? ORDER BY m.id DESC LIMIT 10",
        (user["id"],),
    )
    return render_template(
        "mock_interview.html",
        career_skills=career_skills,
        other_skills=other_skills,
        levels=levels,
        active=active,
        history=history,
        ai_enabled=ai_recommender.ai_configured(),
        preselect_skill=to_int(request.args.get("skill")),
    )


@bp.route("/mock-interview/start", methods=["POST"])
@student_required
def start():
    user = current_user()
    skill_id = to_int(request.form.get("skill_id"))
    if not skill_id:
        flash("Please choose a skill for the mock interview.", "warning")
        return redirect(url_for("interview.mock_interview"))
    try:
        interview_id = mock_interviewer.start_interview(user["id"], skill_id, user["selected_career_id"])
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("interview.mock_interview"))
    return redirect(url_for("interview.mock_interview", id=interview_id))


@bp.route("/mock-interview/<int:interview_id>/answer", methods=["POST"])
@student_required
def submit_answer(interview_id):
    body = request.get_json(silent=True) or {}
    answer = body.get("answer") if request.is_json else request.form.get("answer")
    try:
        res = mock_interviewer.submit_turn_answer(current_user()["id"], interview_id, answer)
    except LookupError as exc:
        return jsonify(error=str(exc)), 404
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(res)


@bp.route("/api/mock-interviews")
@student_required
def api_mock_interviews():
    rows = query(
        "SELECT m.id, m.skill_id, s.name AS skill_name, m.career_id, c.title AS career_title, "
        "m.source, m.status, m.total_questions, m.avg_score, m.awarded_level, m.overall_summary, "
        "m.created_at, m.completed_at "
        "FROM mock_interviews m JOIN skills s ON s.id=m.skill_id "
        "LEFT JOIN careers c ON c.id=m.career_id "
        "WHERE m.user_id=? ORDER BY m.id DESC LIMIT 20",
        (current_user()["id"],),
    )
    for r in rows:
        for k in ("created_at", "completed_at"):
            if hasattr(r.get(k), "isoformat"):
                r[k] = r[k].isoformat(sep=" ", timespec="seconds")
    return jsonify(interviews=rows)
