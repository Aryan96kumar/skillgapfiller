"""Skill, requirement, assessment and resource data access."""
from database.db_connection import query


def career_requirements(career_id):
    return query(
        "SELECT s.id AS skill_id, s.name, s.category, cs.required_level, cs.importance "
        "FROM career_skills cs JOIN skills s ON s.id = cs.skill_id "
        "WHERE cs.career_id=? ORDER BY cs.importance DESC, s.name", (career_id,))


def user_levels(user_id):
    """{skill_id: row} for skills the student HAS assessed. Unassessed skills have no row."""
    rows = query(
        "SELECT skill_id, level, self_level, quiz_level, interview_level, assessed_at "
        "FROM user_skills WHERE user_id=?",
        (user_id,),
    )
    return {r["skill_id"]: r for r in rows}


def questions_for_skills(skill_ids):
    if not skill_ids:
        return []
    marks = ",".join(["?"] * len(skill_ids))  # placeholders only - values are bound separately
    qs = query(
        f"SELECT q.id, q.skill_id, q.question_text, q.difficulty, s.name AS skill_name "
        f"FROM assessment_questions q JOIN skills s ON s.id=q.skill_id "
        f"WHERE q.is_active=1 AND q.skill_id IN ({marks}) ORDER BY q.skill_id, q.id",
        tuple(skill_ids),
    )
    if not qs:
        return []
    qmarks = ",".join(["?"] * len(qs))
    opts = query(f"SELECT id, question_id, option_text FROM assessment_options "
                 f"WHERE question_id IN ({qmarks}) ORDER BY id", tuple(q["id"] for q in qs))
    by_q = {}
    for o in opts:  # is_correct is deliberately NOT sent to the browser
        by_q.setdefault(o["question_id"], []).append(o)
    for q in qs:
        q["options"] = by_q.get(q["id"], [])
    return qs


def verified_resources(skill_ids=None):
    sql = ("SELECT r.id, r.title, r.url, r.resource_type, r.category, r.description, r.skill_id, "
           "s.name AS skill_name FROM learning_resources r LEFT JOIN skills s ON s.id=r.skill_id "
           "WHERE r.is_verified=1")
    params = ()
    if skill_ids:
        sql += " AND r.skill_id IN (" + ",".join(["?"] * len(skill_ids)) + ")"
        params = tuple(skill_ids)
    return query(sql + " ORDER BY r.resource_type, r.title", params)


def level_to_name(level):
    from config import Config
    return Config.LEVELS.get(level, "Not assessed")
