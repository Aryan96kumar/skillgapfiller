"""AI recommendations, roadmap and learning resources."""
import json

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from database.db_connection import query
from models import roadmap as roadmap_model
from models import skill as skill_model
from services import ai_recommender
from services.ai_recommender import RecommendationError
from services.skill_analyzer import analyze_skill_gap
from utils import current_user, student_required, to_int

bp = Blueprint("recommendation", __name__)


def _latest_recommendation(user_id, career_id):
    row = query("SELECT * FROM ai_recommendations WHERE user_id=? AND career_id=? ORDER BY id DESC LIMIT 1",
                (user_id, career_id), one=True)
    if row:
        row["payload"] = json.loads(row["payload"]) if isinstance(row["payload"], (str, bytes)) else row["payload"]
    return row


def _run_generation(redirect_to):
    try:
        res = ai_recommender.generate_for_user(current_user()["id"])
    except RecommendationError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("assessment.assessment"))
    except Exception:  # noqa: BLE001  (never show stack traces / SQL to users)
        from flask import current_app
        current_app.logger.exception("Recommendation generation failed")
        flash("Something went wrong while generating recommendations. Please try again.", "danger")
        return redirect(url_for(redirect_to))
    if res["source"] == "ai":
        flash("Fresh AI recommendations and a new roadmap are ready.", "success")
    else:
        flash(f"Recommendations generated. {res['note']}", "info")
    return redirect(url_for(redirect_to))


@bp.route("/ai-recommendations", methods=["GET", "POST"])
@student_required
def ai_recommendations():
    user = current_user()
    if request.method == "POST":
        return _run_generation("recommendation.ai_recommendations")
    if not user["selected_career_id"]:
        flash("Choose a target career first.", "warning")
        return redirect(url_for("career.careers"))
    analysis = analyze_skill_gap(user["id"])
    rec = _latest_recommendation(user["id"], user["selected_career_id"])
    history = query("SELECT id, source, created_at FROM ai_recommendations WHERE user_id=? "
                    "ORDER BY id DESC LIMIT 5", (user["id"],))
    stale = False
    if rec:
        newest = query("SELECT MAX(assessed_at) AS m FROM user_skills WHERE user_id=?", (user["id"],), one=True)["m"]
        stale = bool(newest and newest > rec["created_at"])
    return render_template("recommendations.html", analysis=analysis, rec=rec, history=history, stale=stale)


@bp.route("/roadmap")
@student_required
def roadmap():
    user = current_user()
    rm = roadmap_model.active_roadmap(user["id"], career_id=user["selected_career_id"])
    weeks, counts, stale = [], None, False
    if rm:
        tasks = roadmap_model.tasks_for(rm["id"])
        weeks = roadmap_model.weeks_grouped(tasks)
        counts = roadmap_model.progress_counts(rm["id"])
        newest = query("SELECT MAX(assessed_at) AS m FROM user_skills WHERE user_id=?", (user["id"],), one=True)["m"]
        stale = bool(newest and newest > rm["created_at"])
    return render_template("roadmap.html", roadmap=rm, weeks=weeks, counts=counts, stale=stale)


@bp.route("/roadmap/regenerate", methods=["POST"])
@student_required
def regenerate_roadmap():
    return _run_generation("recommendation.roadmap")


@bp.route("/roadmap/task/<int:task_id>/toggle", methods=["POST"])
@student_required
def toggle_task(task_id):
    done = request.get_json(silent=True, force=True) or {}
    task = roadmap_model.toggle_task(current_user()["id"], task_id, bool(done.get("completed")))
    if not task:
        return jsonify(error="Task not found."), 404  # also returned for other students' tasks
    rm = roadmap_model.active_roadmap(current_user()["id"], career_id=current_user()["selected_career_id"])
    return jsonify(ok=True, counts=roadmap_model.progress_counts(rm["id"]) if rm else None)


@bp.route("/resources")
@student_required
def resources():
    all_res = skill_model.verified_resources()  # only verified links are ever shown
    types = sorted({r["resource_type"] for r in all_res})
    cats = sorted({r["category"] for r in all_res})
    return render_template("resources.html", resources=all_res, types=types, categories=cats,
                           selected_skill=to_int(request.args.get("skill")))
