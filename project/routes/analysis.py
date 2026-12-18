"""Skill gap analysis page + JSON for charts."""
from flask import Blueprint, flash, jsonify, redirect, render_template, url_for

from services.skill_analyzer import analyze_skill_gap, recommend_next_focus
from utils import current_user, student_required

bp = Blueprint("analysis", __name__)


@bp.route("/analyze-skills")
@student_required
def analyze_skills():
    user = current_user()
    if not user["selected_career_id"]:
        flash("Choose a target career to see your skill gap.", "warning")
        return redirect(url_for("career.careers"))
    return render_template("skill_gap.html", analysis=analyze_skill_gap(user["id"]))


@bp.route("/api/analysis")
@student_required
def api_analysis():
    a = analyze_skill_gap(current_user()["id"])
    return jsonify(career=a["career"]["title"] if a["career"] else None, summary=a["summary"],
                   skills=[{k: s[k] for k in ("name", "required", "current", "gap", "status", "priority", "importance")}
                           for s in a["skills"]])


@bp.route("/api/next-actions")
@student_required
def api_next_actions():
    a = analyze_skill_gap(current_user()["id"])
    return jsonify(
        career=a["career"]["title"] if a["career"] else None,
        summary=a["summary"],
        focus=recommend_next_focus(a),
    )
