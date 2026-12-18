"""Application configuration. All secrets come from environment variables (.env)."""
import os
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    # --- Flask ---
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    APP_ENV = os.getenv("APP_ENV", "development")
    DEBUG = APP_ENV == "development"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_ME_DAYS = 30
    PERMANENT_SESSION_LIFETIME = timedelta(days=REMEMBER_ME_DAYS)
    WTF_CSRF_TIME_LIMIT = None  # token valid for the whole session

    # --- Uploads ---
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024  # 2 MB
    ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp"}

    # --- SQLite (.db file) ---
    _RAW_DB_PATH = os.getenv("DB_PATH", os.path.join("database", "skill_gap_filler.db"))
    DB_PATH = _RAW_DB_PATH if os.path.isabs(_RAW_DB_PATH) else os.path.join(BASE_DIR, _RAW_DB_PATH)

    # --- AI (server side only - never sent to the browser) ---
    AI_PROVIDER = os.getenv("AI_PROVIDER", "anthropic").lower()  # anthropic | openai
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    AI_MODEL = os.getenv("AI_MODEL", "")
    AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "60"))

    # --- First admin account (created on first start if missing) ---
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
    ADMIN_NAME = os.getenv("ADMIN_NAME", "Administrator")

    # --- One-click demo student account ---
    DEMO_EMAIL = os.getenv("DEMO_EMAIL", "demo@example.com")
    DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "DemoUser123")
    DEMO_NAME = os.getenv("DEMO_NAME", "Demo Student")

    # --- Optional SMTP for password-reset emails ---
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM = os.getenv("SMTP_FROM", "")

    # --- Domain constants ---
    LEVELS = {1: "Beginner", 2: "Basic", 3: "Intermediate", 4: "Advanced", 5: "Expert"}
