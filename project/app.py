"""Application factory and entry point.  Run with:  python app.py"""
import logging
import os
import secrets
from datetime import date

from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.security import generate_password_hash

from config import Config
from database.db_connection import query
from models import user as user_model
from utils import current_user, valid_email, wants_json

csrf = CSRFProtect()


def ensure_admin():
    """Create the first admin from ADMIN_EMAIL / ADMIN_PASSWORD (.env) if it does not exist."""
    email, pw = Config.ADMIN_EMAIL.strip().lower(), Config.ADMIN_PASSWORD
    if not email or not pw:
        return
    if not valid_email(email) or len(pw) < 8:
        logging.warning("ADMIN_EMAIL / ADMIN_PASSWORD invalid (password needs 8+ chars) - admin not created.")
        return
    if not user_model.get_by_email(email):
        user_model.create_user(Config.ADMIN_NAME, email, generate_password_hash(pw), role="admin")
        logging.info("Admin account created for %s", email)


def ensure_demo_user():
    """Create the one-click demo student account if it does not exist yet."""
    email = Config.DEMO_EMAIL.strip().lower()
    if not email or not valid_email(email):
        return None
    existing = user_model.get_by_email(email)
    if existing:
        return existing
    uid = user_model.create_user(Config.DEMO_NAME, email, generate_password_hash(Config.DEMO_PASSWORD), role="student")
    user_model.save_profile(uid, Config.DEMO_NAME, {
        "education": "Bachelor's (pursuing)",
        "college_name": "Demo Institute of Technology",
        "course": "B.Tech Computer Science",
        "graduation_year": date.today().year + 1,
        "experience_level": "Intermediate",
        "technical_interests": "Web Development, Python, SQL, AI",
    })
    first_career = query("SELECT id FROM careers WHERE is_active=1 ORDER BY id LIMIT 1", one=True)
    if first_career:
        user_model.set_selected_career(uid, first_career["id"])
    logging.info("Demo student account created for %s", email)
    return user_model.get_by_id(uid)


def build_notifications(user):
    """Notifications are derived from real data - nothing is hardcoded."""
    if user["role"] == "admin":
        return []
    uid, items = user["id"], []
    if not user["selected_career_id"]:
        return [{"text": "Choose your target career", "url": "/careers", "icon": "bi-bullseye"}]
    assessed = query("SELECT COUNT(*) n, MAX(assessed_at) m FROM user_skills WHERE user_id=?", (uid,), one=True)
    if not assessed["n"]:
        items.append({"text": "Take your skill assessment", "url": "/assessment", "icon": "bi-ui-checks"})
    else:
        rm = query("SELECT id, created_at FROM learning_roadmaps WHERE user_id=? AND career_id=? AND status='active' "
                   "ORDER BY id DESC LIMIT 1", (uid, user["selected_career_id"]), one=True)
        if not rm:
            items.append({"text": "Generate your recommendations and roadmap", "url": "/ai-recommendations",
                          "icon": "bi-stars"})
        else:
            if assessed["m"] and assessed["m"] > rm["created_at"]:
                items.append({"text": "Skill levels changed - regenerate your roadmap", "url": "/roadmap",
                              "icon": "bi-arrow-repeat"})
            pending = query("SELECT COUNT(*) n FROM roadmap_tasks WHERE roadmap_id=? AND is_completed=0",
                            (rm["id"],), one=True)["n"]
            if pending:
                items.append({"text": f"{pending} roadmap task{'s' if pending != 1 else ''} pending",
                              "url": "/roadmap", "icon": "bi-list-check"})
    return items


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    if not app.config["SECRET_KEY"]:
        if Config.APP_ENV == "production":
            raise RuntimeError("SECRET_KEY must be set in .env for production.")
        app.config["SECRET_KEY"] = secrets.token_hex(32)  # dev only: sessions reset on restart
        logging.warning("SECRET_KEY not set - using a temporary key. Set it in .env.")
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    logging.basicConfig(level=logging.INFO)
    csrf.init_app(app)

    try:
        from database.migrations import ensure_schema_updates
        ensure_schema_updates()
        ensure_admin()
        ensure_demo_user()
    except Exception as exc:  # noqa: BLE001
        logging.error("Could not initialize the SQLite database: %s", exc)

    from routes import admin, analysis, assessment, auth, career, interview, profile, progress, recommendation
    for module in (auth, profile, career, assessment, interview, analysis, recommendation, progress, admin):
        app.register_blueprint(module.bp)

    @app.context_processor
    def inject_globals():
        user = current_user()
        data = {"user": user, "levels": Config.LEVELS, "notifications": [], "avatar": None,
                "now_year": date.today().year}
        if user:
            data["notifications"] = build_notifications(user)
            if user["role"] == "student":
                prof = user_model.get_profile(user["id"])
                data["avatar"] = prof.get("profile_image")
        return data

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def error(code, title, message):
        if wants_json():
            return jsonify(error=message), code
        return render_template("error.html", code=code, title=title, message=message), code

    @app.route("/health")
    def health():
        try:
            row = query("SELECT 1 AS ok", one=True)
            if not row or row.get("ok") != 1:
                raise RuntimeError("Unexpected DB probe result")
        except Exception:  # noqa: BLE001
            return jsonify(status="error", database="unavailable"), 503
        return jsonify(status="ok", database="ok", ai_configured=bool(Config.AI_API_KEY))

    @app.errorhandler(403)
    def forbidden(_):
        return error(403, "Access denied", "You do not have permission to view this page.")

    @app.errorhandler(404)
    def not_found(_):
        return error(404, "Page not found", "The page you are looking for does not exist.")

    @app.errorhandler(413)
    def too_large(_):
        return error(413, "File too large", "Uploads are limited to 2 MB.")

    @app.errorhandler(CSRFError)
    def csrf_error(_):
        return error(400, "Session expired", "Your form session expired. Go back, refresh the page and try again.")

    @app.errorhandler(500)
    def server_error(_):
        return error(500, "Something went wrong", "An unexpected error occurred. Please try again.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=Config.DEBUG, port=int(os.getenv("PORT", "5000")))
