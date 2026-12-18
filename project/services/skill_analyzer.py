"""Skill gap analysis.

    Gap = Required Level - Current Level

    gap <= 0 -> requirement met
    gap == 1 -> low priority       (weak skill)
    gap == 2 -> medium priority    (weak skill)
    gap >= 3 -> high priority      (missing skill)

Skills the student has NOT assessed are never treated as zero. They are reported
separately with status "not_assessed" and are left out of every gap calculation.
"""
from config import Config
from models import career as career_model
from models import skill as skill_model
from models import user as user_model

LEVELS = Config.LEVELS
PRIORITY_RANK = {"high": 3, "medium": 2, "low": 1}
DIFFICULTIES = ("easy", "medium", "hard")


def next_difficulty(current, is_correct):
    """Adapt quiz difficulty up on a correct answer and down on an incorrect one."""
    idx = DIFFICULTIES.index(current) if current in DIFFICULTIES else 1
    idx = min(len(DIFFICULTIES) - 1, idx + 1) if is_correct else max(0, idx - 1)
    return DIFFICULTIES[idx]


def pick_next_question(questions, asked_ids, target_difficulty="medium", preferred_skill_ids=None, strict_difficulty=False):
    """Pick the next unasked question matching target_difficulty (or closest difficulty)."""
    asked = set(asked_ids or ())
    remaining = [q for q in questions if q["id"] not in asked]
    if not remaining:
        return None
    if strict_difficulty and target_difficulty in DIFFICULTIES:
        exact = [q for q in remaining if q.get("difficulty") == target_difficulty]
        if exact:
            remaining = exact
    idx = DIFFICULTIES.index(target_difficulty) if target_difficulty in DIFFICULTIES else 1
    pref = set(preferred_skill_ids or ())
    # Prefer matching difficulty first, then nearest difficulty; within same tier prefer unassessed/priority skills
    remaining.sort(key=lambda q: (
        abs((DIFFICULTIES.index(q.get("difficulty", "medium")) if q.get("difficulty") in DIFFICULTIES else 1) - idx),
        0 if (not pref or q["skill_id"] in pref) else 1,
        q["id"],
    ))
    return remaining[0]


def classify_gap(gap):
    """Return (status, priority) for an integer gap."""
    if gap <= 0:
        return "met", None
    if gap == 1:
        return "weak", "low"
    if gap == 2:
        return "weak", "medium"
    return "missing", "high"


def quiz_percent_to_level(percent):
    """Convert a quiz score (0-100) into a proficiency level 1-5."""
    if percent >= 90:
        return 5
    if percent >= 75:
        return 4
    if percent >= 55:
        return 3
    if percent >= 35:
        return 2
    return 1


def combine_levels(self_level, quiz_level, interview_level=None):
    """Blend self-rating (20-40%), quiz (45-60%), and mock interview (35%) over available scores."""
    parts = []
    if self_level:
        parts.append((self_level, 0.40 if not interview_level else 0.20))
    if quiz_level:
        parts.append((quiz_level, 0.60 if not interview_level else 0.45))
    if interview_level:
        parts.append((interview_level, 0.35))
    if not parts:
        return None
    total_w = sum(w for _, w in parts)
    score = sum(val * w for val, w in parts) / total_w
    return max(1, min(5, round(score)))


def analyze_skill_gap(user_id, career_id=None):
    """Full analysis for the student's selected career using real database data."""
    career_id = career_id or user_model.get_selected_career_id(user_id)
    if not career_id:
        return {"career": None, "skills": [], "summary": empty_summary(), "learning_order": [],
                "not_assessed": []}
    career = career_model.get(career_id)
    reqs = skill_model.career_requirements(career_id)
    levels = skill_model.user_levels(user_id)

    skills = []
    for r in reqs:
        row = levels.get(r["skill_id"])
        item = {"skill_id": r["skill_id"], "name": r["name"], "category": r["category"],
                "required": r["required_level"], "required_name": LEVELS[r["required_level"]],
                "importance": r["importance"], "current": None, "current_name": "Not assessed",
                "gap": None, "status": "not_assessed", "priority": None, "priority_score": 0,
                "self_level": None, "quiz_level": None, "interview_level": None}
        if row:
            cur = row["level"]
            gap = r["required_level"] - cur
            status, priority = classify_gap(gap)
            item.update(current=cur, current_name=LEVELS[cur], gap=max(gap, 0), raw_gap=gap, status=status,
                        priority=priority, self_level=row["self_level"], quiz_level=row["quiz_level"],
                        interview_level=row.get("interview_level"),
                        priority_score=max(gap, 0) * r["importance"])
        skills.append(item)

    assessed = [s for s in skills if s["status"] != "not_assessed"]
    needs = [s for s in assessed if s["gap"] > 0]
    # learning order: biggest (gap x importance) first, then higher importance, then name
    learning_order = sorted(needs, key=lambda s: (-s["priority_score"], -s["importance"], s["name"]))

    required_total = sum(s["required"] for s in assessed)
    achieved = sum(min(s["current"], s["required"]) for s in assessed)
    summary = {
        "total_required": len(skills),
        "assessed": len(assessed),
        "not_assessed": len(skills) - len(assessed),
        "met": sum(1 for s in assessed if s["status"] == "met"),
        "weak": sum(1 for s in assessed if s["status"] == "weak"),
        "missing": sum(1 for s in assessed if s["status"] == "missing"),
        "high": sum(1 for s in needs if s["priority"] == "high"),
        "medium": sum(1 for s in needs if s["priority"] == "medium"),
        "low": sum(1 for s in needs if s["priority"] == "low"),
        # readiness only looks at assessed skills, so it is "readiness so far"
        "readiness_percent": round(achieved * 100 / required_total) if required_total else None,
    }
    return {"career": career, "skills": skills, "summary": summary, "learning_order": learning_order,
            "not_assessed": [s for s in skills if s["status"] == "not_assessed"]}


def empty_summary():
    return {"total_required": 0, "assessed": 0, "not_assessed": 0, "met": 0, "weak": 0, "missing": 0,
            "high": 0, "medium": 0, "low": 0, "readiness_percent": None}


def estimate_skill_hours(gap, importance=3):
    """Estimate realistic self-study hours needed to close a skill gap."""
    if not gap or gap <= 0:
        return 0.0
    return round(float(gap) * (3.0 + int(importance or 3) * 0.5), 1)


def recommend_next_focus(analysis):
    """Derive actionable study focus, estimated effort, and verification targets from gap analysis."""
    skills = analysis.get("skills") or []
    learning_order = analysis.get("learning_order") or []
    assessed = [s for s in skills if s.get("status") != "not_assessed"]
    not_assessed = sorted(
        [s for s in skills if s.get("status") == "not_assessed"],
        key=lambda s: (-int(s.get("importance") or 0), -int(s.get("required") or 0), s.get("name", "")),
    )

    top_gaps = [
        {
            "skill_id": g["skill_id"],
            "name": g["name"],
            "gap": g["gap"],
            "priority": g["priority"],
            "importance": g["importance"],
            "estimated_hours": estimate_skill_hours(g["gap"], g["importance"]),
        }
        for g in learning_order[:3]
    ]
    total_hours = round(sum(estimate_skill_hours(g["gap"], g["importance"]) for g in learning_order), 1)

    interview_candidates = [
        {"skill_id": s["skill_id"], "name": s["name"], "current": s["current"], "required": s["required"]}
        for s in sorted(assessed, key=lambda x: (-int(x.get("importance") or 0), -(x.get("gap") or 0), x.get("name", "")))
        if not s.get("interview_level")
    ][:3]

    avg_lvl = (sum(s["current"] for s in assessed) / len(assessed)) if assessed else 0
    if not assessed or avg_lvl < 2.2:
        quiz_diff = "easy"
    elif avg_lvl < 3.6:
        quiz_diff = "medium"
    else:
        quiz_diff = "hard"

    return {
        "estimated_total_hours": total_hours,
        "recommended_quiz_difficulty": quiz_diff,
        "top_gap_skills": top_gaps,
        "unassessed_priority_skills": [
            {"skill_id": s["skill_id"], "name": s["name"], "importance": s["importance"], "required": s["required"]}
            for s in not_assessed[:5]
        ],
        "interview_candidates": interview_candidates,
    }
