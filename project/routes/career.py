"""Career selection."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from database.db_connection import log_progress
from models import career as career_model
from models import user as user_model
from utils import current_user, student_required, to_int

bp = Blueprint("career", __name__)


@bp.route("/careers")
@student_required
def careers():
    return render_template("career.html", careers=career_model.all_with_skills(),
                           selected_id=current_user()["selected_career_id"])


@bp.route("/select-career", methods=["POST"])
@student_required
def select_career():
    career = career_model.get(to_int(request.form.get("career_id"), -1))
    if not career or not career["is_active"]:
        flash("Please choose a valid career.", "danger")
        return redirect(url_for("career.careers"))
    user = current_user()
    if user["selected_career_id"] != career["id"]:
        user_model.set_selected_career(user["id"], career["id"])
        log_progress(user["id"], "career_selected", f"Selected career: {career['title']}")
    flash(f"Your target career is now {career['title']}. Next, assess your skills.", "success")
    return redirect(url_for("assessment.assessment"))
