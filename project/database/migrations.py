"""Idempotent schema initialization and migrations for the SQLite database."""
import logging
import os

from database.db_connection import execute, get_connection, query


def _has_table(table):
    row = query(
        "SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
        one=True,
    )
    return bool(row and row["n"])


def _has_column(table, column):
    cols = query(f"PRAGMA table_info({table})")
    return any(c["name"] == column for c in cols)


def _init_from_schema():
    schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    with open(schema_path, encoding="utf-8") as f:
        script = f.read()
    conn = get_connection()
    try:
        conn.executescript(script)
        conn.commit()
    finally:
        conn.close()


def _seed_question_enhancements():
    """Apply difficulty/explanation metadata and hard questions (ids 57..84) from schema.sql if missing."""
    needs_meta = query("SELECT COUNT(*) AS n FROM assessment_questions WHERE id=1 AND explanation IS NULL", one=True)
    has_hard = query("SELECT COUNT(*) AS n FROM assessment_questions WHERE id=57", one=True)
    if not ((needs_meta and needs_meta["n"]) or (has_hard and not has_hard["n"])):
        return

    schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    with open(schema_path, encoding="utf-8") as f:
        script = f.read()

    for raw in script.split(";\n"):
        stmt = "\n".join(ln for ln in raw.splitlines() if not ln.strip().startswith("--")).strip()
        if not stmt:
            continue
        if stmt.startswith("UPDATE assessment_questions") and (needs_meta and needs_meta["n"]):
            execute(stmt)
        elif (has_hard and not has_hard["n"]) and (
            stmt.startswith("INSERT INTO assessment_questions (id, skill_id, question_text, difficulty, explanation)")
            or (stmt.startswith("INSERT INTO assessment_options") and "(57," in stmt)
        ):
            execute(stmt)


def ensure_schema_updates():
    """Initialize the .db schema if empty and safely add any newer columns/tables."""
    if not _has_table("users"):
        _init_from_schema()
        return

    if not _has_column("user_skills", "interview_level"):
        execute("ALTER TABLE user_skills ADD COLUMN interview_level INTEGER NULL")

    if not _has_column("assessment_questions", "difficulty"):
        execute(
            "ALTER TABLE assessment_questions "
            "ADD COLUMN difficulty TEXT NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy','medium','hard'))"
        )
    if not _has_column("assessment_questions", "explanation"):
        execute("ALTER TABLE assessment_questions ADD COLUMN explanation VARCHAR(500) NULL")

    if not _has_column("assessment_attempts", "mode"):
        execute(
            "ALTER TABLE assessment_attempts "
            "ADD COLUMN mode TEXT NOT NULL DEFAULT 'standard' CHECK (mode IN ('standard','adaptive'))"
        )

    execute(
        "CREATE TABLE IF NOT EXISTS mock_interviews ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "user_id INTEGER NOT NULL,"
        "career_id INTEGER NULL,"
        "skill_id INTEGER NOT NULL,"
        "source TEXT NOT NULL DEFAULT 'fallback' CHECK (source IN ('ai','fallback')),"
        "status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress','completed')),"
        "total_questions INTEGER NOT NULL DEFAULT 3,"
        "avg_score REAL NULL,"
        "awarded_level INTEGER NULL,"
        "overall_summary VARCHAR(800) NULL,"
        "created_at TIMESTAMP NOT NULL DEFAULT (datetime('now','localtime')),"
        "completed_at TIMESTAMP NULL,"
        "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,"
        "FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE SET NULL,"
        "FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE"
        ")"
    )
    execute("CREATE INDEX IF NOT EXISTS idx_mi_user ON mock_interviews (user_id, created_at)")
    execute(
        "CREATE TABLE IF NOT EXISTS mock_interview_turns ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "interview_id INTEGER NOT NULL,"
        "turn_number INTEGER NOT NULL,"
        "difficulty TEXT NOT NULL DEFAULT 'medium' CHECK (difficulty IN ('easy','medium','hard')),"
        "question_text VARCHAR(700) NOT NULL,"
        "expected_concepts VARCHAR(500) NULL,"
        "user_answer TEXT NULL,"
        "score INTEGER NULL,"
        "feedback VARCHAR(800) NULL,"
        "strengths VARCHAR(400) NULL,"
        "missing_points VARCHAR(400) NULL,"
        "answered_at TIMESTAMP NULL,"
        "FOREIGN KEY (interview_id) REFERENCES mock_interviews(id) ON DELETE CASCADE"
        ")"
    )
    execute("CREATE INDEX IF NOT EXISTS idx_mit_interview ON mock_interview_turns (interview_id, turn_number)")

    try:
        _seed_question_enhancements()
    except Exception as exc:  # noqa: BLE001
        logging.warning("Could not seed question enhancements: %s", exc)

    try:
        _seed_expanded_catalog()
    except Exception as exc:  # noqa: BLE001
        logging.warning("Could not seed expanded careers/skills: %s", exc)


def _seed_expanded_catalog():
    """Apply the 20 additional careers, 12 skills, 36 questions, and resources if missing."""
    has_expanded = query("SELECT COUNT(*) AS n FROM skills WHERE id=29", one=True)
    if has_expanded and has_expanded["n"]:
        return

    schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    with open(schema_path, encoding="utf-8") as f:
        content = f.read()

    marker = "-- === EXPANSION SEED"
    idx = content.find(marker)
    if idx == -1:
        return
    conn = get_connection()
    try:
        conn.executescript(content[idx:])
        conn.commit()
    finally:
        conn.close()
