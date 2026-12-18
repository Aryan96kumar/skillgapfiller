"""Career data access."""
from database.db_connection import query


def all_active():
    return query("SELECT * FROM careers WHERE is_active=1 ORDER BY id")


def get(career_id):
    return query("SELECT * FROM careers WHERE id=?", (career_id,), one=True)


def all_with_skills(active_only=True):
    """Careers, each with a 'skills' list (name, required_level, importance)."""
    where = "WHERE is_active=1" if active_only else ""
    careers = query(f"SELECT * FROM careers {where} ORDER BY id")  # fixed string, no user input
    rows = query("SELECT cs.career_id, s.id AS skill_id, s.name, cs.required_level, cs.importance "
                 "FROM career_skills cs JOIN skills s ON s.id=cs.skill_id "
                 "ORDER BY cs.importance DESC, s.name")
    by_career = {}
    for r in rows:
        by_career.setdefault(r["career_id"], []).append(r)
    for c in careers:
        c["skills"] = by_career.get(c["id"], [])
    return careers
