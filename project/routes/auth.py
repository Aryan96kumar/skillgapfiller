"""Registration, login, logout, password reset."""
import smtplib
import time
from email.message import EmailMessage

from flask import (Blueprint, current_app, flash, redirect, render_template, request, session, url_for)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from models import career as career_model
from models import user as user_model
from utils import clean_text, current_user, password_problems, valid_email

bp = Blueprint("auth", __name__)

_failed = {}  # (email, ip) -> [timestamps]; simple brute-force protection
MAX_FAILS, WINDOW = 5, 600


def _locked(key):
    now = time.time()
    _failed[key] = [t for t in _failed.get(key, []) if now - t < WINDOW]
    return len(_failed[key]) >= MAX_FAILS


def _safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


@bp.route("/")
def index():
    return render_template("index.html", careers=career_model.all_with_skills())


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("progress.dashboard"))
    form = {}
    if request.method == "POST":
        name = clean_text(request.form.get("full_name"), 100)
        email = (request.form.get("email") or "").strip().lower()
        pw, confirm = request.form.get("password", ""), request.form.get("confirm_password", "")
        form = {"full_name": name, "email": email}
        errors = []
        if len(name) < 2:
            errors.append("Please enter your full name (at least 2 characters).")
        if not valid_email(email):
            errors.append("Please enter a valid email address.")
        problems = password_problems(pw)
        if problems:
            errors.append("Password needs " + ", ".join(problems) + ".")
        if pw != confirm:
            errors.append("Passwords do not match.")
        if not errors and user_model.get_by_email(email):
            errors.append("An account with this email already exists.")
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            user_model.create_user(name, email, generate_password_hash(pw))
            flash("Account created! Please log in.", "success")
            return redirect(url_for("auth.login"))
    return render_template("register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
@bp.route("/admin/login", methods=["GET", "POST"], endpoint="admin_login")
def login():
    is_admin_page = request.path == "/admin/login"
    if current_user():
        return redirect(url_for("admin.dashboard" if current_user()["role"] == "admin" else "progress.dashboard"))
    email = ""
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password", "")
        key = (email, request.remote_addr)
        if _locked(key):
            flash("Too many failed attempts. Please wait 10 minutes and try again.", "danger")
        else:
            user = user_model.get_by_email(email) if valid_email(email) else None
            if user and user["is_active"] and check_password_hash(user["password_hash"], password) \
                    and (not is_admin_page or user["role"] == "admin"):
                _failed.pop(key, None)
                session.clear()  # new session on login prevents session fixation
                session["user_id"] = user["id"]
                session.permanent = bool(request.form.get("remember"))
                user_model.touch_login(user["id"])
                if user["role"] == "admin":
                    return redirect(url_for("admin.dashboard"))
                return redirect(_safe_next(request.args.get("next")) or url_for("progress.dashboard"))
            _failed.setdefault(key, []).append(time.time())
            if user and not user["is_active"]:
                flash("This account has been disabled. Contact an administrator.", "danger")
            else:  # same message for unknown email / wrong password
                flash("Invalid email or password.", "danger")
    return render_template("login.html", email=email, is_admin_page=is_admin_page,
                           demo_email=Config.DEMO_EMAIL.strip().lower())


@bp.route("/demo-login", methods=["POST"])
def demo_login():
    if current_user():
        return redirect(url_for("admin.dashboard" if current_user()["role"] == "admin" else "progress.dashboard"))
    from app import ensure_demo_user
    user = ensure_demo_user()
    if not user or not user["is_active"]:
        flash("Demo account is currently unavailable.", "danger")
        return redirect(url_for("auth.login"))
    session.clear()
    session["user_id"] = user["id"]
    user_model.touch_login(user["id"])
    flash(f"Signed in as {user['full_name']} ({user['email']}). Explore any feature!", "success")
    return redirect(_safe_next(request.args.get("next")) or url_for("progress.dashboard"))


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


# ---------------------------------------------------------------- password reset
def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="password-reset")


def _send_reset_email(to, link):
    msg = EmailMessage()
    msg["Subject"] = "Reset your Skill Gap Filler password"
    msg["From"], msg["To"] = Config.SMTP_FROM or Config.SMTP_USER, to
    msg.set_content(f"Use this link within 1 hour to choose a new password:\n\n{link}\n\n"
                    "If you did not request this, ignore this email.")
    with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=15) as s:
        s.starttls()
        s.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
        s.send_message(msg)


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    dev_link = None
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        user = user_model.get_by_email(email) if valid_email(email) else None
        if user and user["is_active"]:
            # token is tied to the current password hash, so it stops working once used
            token = _serializer().dumps({"id": user["id"], "h": user["password_hash"][-12:]})
            link = url_for("auth.reset_password", token=token, _external=True)
            if Config.SMTP_HOST:
                try:
                    _send_reset_email(email, link)
                except Exception as exc:  # noqa: BLE001
                    current_app.logger.error("Reset email failed: %s", exc)
            elif Config.DEBUG:
                dev_link = link
                current_app.logger.info("Password reset link for %s: %s", email, link)
        flash("If that email is registered, a reset link has been sent.", "info")
    return render_template("forgot_password.html", dev_link=dev_link)


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    try:
        data = _serializer().loads(token, max_age=3600)
    except (BadSignature, SignatureExpired):
        flash("This reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))
    user = user_model.get_by_id(data["id"])
    if not user or user["password_hash"][-12:] != data["h"]:
        flash("This reset link is invalid or has already been used.", "danger")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        pw, confirm = request.form.get("password", ""), request.form.get("confirm_password", "")
        problems = password_problems(pw)
        if problems:
            flash("Password needs " + ", ".join(problems) + ".", "danger")
        elif pw != confirm:
            flash("Passwords do not match.", "danger")
        else:
            user_model.update_password(user["id"], generate_password_hash(pw))
            flash("Password updated. You can log in now.", "success")
            return redirect(url_for("auth.login"))
    return render_template("reset_password.html")
