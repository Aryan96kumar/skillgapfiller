"""Shared helpers: auth decorators, validation, sanitising."""
import re
from functools import wraps

from flask import abort, flash, g, jsonify, redirect, request, session, url_for

from database.db_connection import query

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
TAG_RE = re.compile(r"<[^>]*>")


def clean_text(value, max_len=500):
    """Strip HTML tags / control chars and trim. Jinja also auto-escapes on output."""
    if value is None:
        return ""
    value = TAG_RE.sub("", str(value))
    value = "".join(ch for ch in value if ch >= " " or ch in "\n\t")
    return value.strip()[:max_len]


def valid_email(email):
    return bool(EMAIL_RE.match(email or "")) and len(email) <= 150


def password_problems(pw):
    problems = []
    if len(pw) < 8:
        problems.append("at least 8 characters")
    if not re.search(r"[A-Za-z]", pw):
        problems.append("a letter")
    if not re.search(r"\d", pw):
        problems.append("a number")
    return problems


def to_int(value, default=None, lo=None, hi=None):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        return default
    return n


def wants_json():
    return request.is_json or request.path.startswith("/api/") or \
        request.headers.get("X-Requested-With") == "fetch"


def current_user():
    """Load the logged-in user once per request (None if not logged in / disabled)."""
    if "user" not in g:
        g.user = None
        uid = session.get("user_id")
        if uid:
            g.user = query("SELECT id, full_name, email, role, is_active, selected_career_id "
                           "FROM users WHERE id=?", (uid,), one=True)
            if not g.user or not g.user["is_active"]:
                session.clear()
                g.user = None
    return g.user


def login_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        if not current_user():
            if wants_json():
                return jsonify(error="Please log in."), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*a, **kw)
    return wrapper


def student_required(view):
    """Student pages. Admins are sent to the admin dashboard instead."""
    @wraps(view)
    @login_required
    def wrapper(*a, **kw):
        if current_user()["role"] == "admin":
            return redirect(url_for("admin.dashboard"))
        return view(*a, **kw)
    return wrapper


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*a, **kw):
        if current_user()["role"] != "admin":
            abort(403)
        return view(*a, **kw)
    return wrapper
