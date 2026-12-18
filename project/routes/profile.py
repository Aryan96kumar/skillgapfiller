"""Student profile (view / edit / image upload)."""
import os
import uuid
from datetime import date

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.utils import secure_filename

from config import Config
from database.db_connection import log_progress
from models import user as user_model
from utils import clean_text, current_user, student_required, to_int

bp = Blueprint("profile", __name__)
EXPERIENCE = ["Beginner", "Intermediate", "Advanced"]
EDUCATION = ["High School", "Diploma", "Bachelor's (pursuing)", "Bachelor's (completed)",
             "Master's (pursuing)", "Master's (completed)", "Other"]
IMAGE_MAGIC = {b"\x89PNG": "png", b"\xff\xd8\xff": "jpg", b"GIF8": "gif", b"RIFF": "webp"}


def _image_ok(stream):
    head = stream.read(12)
    stream.seek(0)
    return any(head.startswith(m) for m in IMAGE_MAGIC) and (not head.startswith(b"RIFF") or head[8:12] == b"WEBP")


@bp.route("/profile", methods=["GET", "POST"])
@student_required
def profile():
    user = current_user()
    if request.method == "POST":
        name = clean_text(request.form.get("full_name"), 100)
        year = to_int(request.form.get("graduation_year"), None, 1990, date.today().year + 10)
        experience = request.form.get("experience_level")
        errors = []
        if len(name) < 2:
            errors.append("Name must be at least 2 characters.")
        if request.form.get("graduation_year") and year is None:
            errors.append("Enter a valid graduation year.")
        if experience not in EXPERIENCE:
            errors.append("Choose a valid experience level.")
        image = request.files.get("profile_image")
        new_image = None
        if image and image.filename:
            ext = secure_filename(image.filename).rsplit(".", 1)[-1].lower()
            if ext not in Config.ALLOWED_IMAGE_EXT or not _image_ok(image.stream):
                errors.append("Profile image must be a PNG, JPG, GIF or WEBP file.")
            else:
                new_image = f"{uuid.uuid4().hex}.{ext}"
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            user_model.save_profile(user["id"], name, {
                "education": clean_text(request.form.get("education"), 100) or None,
                "college_name": clean_text(request.form.get("college_name"), 150) or None,
                "course": clean_text(request.form.get("course"), 100) or None,
                "graduation_year": year, "experience_level": experience,
                "technical_interests": clean_text(request.form.get("technical_interests"), 500) or None})
            if new_image:
                old = user_model.get_profile(user["id"]).get("profile_image")
                image.save(os.path.join(current_app.config["UPLOAD_FOLDER"], new_image))
                user_model.set_profile_image(user["id"], new_image)
                if old:
                    try:
                        os.remove(os.path.join(current_app.config["UPLOAD_FOLDER"], os.path.basename(old)))
                    except OSError:
                        pass
            log_progress(user["id"], "profile_updated", "Profile updated")
            flash("Profile saved.", "success")
            return redirect(url_for("profile.profile"))
    return render_template("profile.html", profile=user_model.get_profile(user["id"]),
                           experience_levels=EXPERIENCE, education_levels=EDUCATION,
                           this_year=date.today().year)
