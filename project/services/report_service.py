"""Career readiness report builder and CSV exporter."""
import csv
import io
from datetime import datetime

from database.db_connection import query
from models import roadmap as roadmap_model
from services.skill_analyzer import analyze_skill_gap, estimate_skill_hours, recommend_next_focus

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value):
    """Neutralize spreadsheet formula injection while preserving plain text values."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def _iso(val):
    if hasattr(val, "isoformat"):
        return val.isoformat(sep=" ", timespec="seconds")
    return str(val) if val is not None else None


def build_readiness_report(user):
    """Compile a full JSON-serializable readiness report for a student."""
    uid = user["id"]
    career_id = user.get("selected_career_id")
    analysis = analyze_skill_gap(uid, career_id=career_id)
    focus = recommend_next_focus(analysis)

    rm = roadmap_model.active_roadmap(uid, career_id=career_id) if career_id else None
    rm_summary = None
    if rm:
        counts = roadmap_model.progress_counts(rm["id"])
        rm_summary = {
            "id": rm["id"],
            "title": rm["title"],
            "total_weeks": rm["total_weeks"],
            "created_at": _iso(rm["created_at"]),
            **counts,
        }

    interviews = query(
        "SELECT m.id, s.name AS skill_name, m.source, m.status, m.avg_score, m.awarded_level, m.created_at "
        "FROM mock_interviews m JOIN skills s ON s.id=m.skill_id "
        "WHERE m.user_id=? ORDER BY m.id DESC LIMIT 5",
        (uid,),
    )
    for iv in interviews:
        iv["created_at"] = _iso(iv["created_at"])

    attempts = query(
        "SELECT id, total_questions, correct_answers, score_percent, mode, created_at "
        "FROM assessment_attempts WHERE user_id=? ORDER BY id DESC LIMIT 5",
        (uid,),
    )
    for a in attempts:
        a["score_percent"] = float(a["score_percent"])
        a["created_at"] = _iso(a["created_at"])

    skills_matrix = [
        {
            "skill_id": s["skill_id"],
            "name": s["name"],
            "category": s["category"],
            "importance": s["importance"],
            "required_level": s["required"],
            "required_name": s["required_name"],
            "current_level": s["current"],
            "current_name": s["current_name"],
            "self_level": s["self_level"],
            "quiz_level": s["quiz_level"],
            "interview_level": s["interview_level"],
            "gap": s["gap"],
            "status": s["status"],
            "priority": s["priority"],
            "estimated_hours": estimate_skill_hours(s["gap"], s["importance"]) if s["gap"] else 0.0,
        }
        for s in analysis["skills"]
    ]

    return {
        "generated_at": datetime.now().isoformat(sep=" ", timespec="seconds"),
        "student": {"id": uid, "full_name": user["full_name"]},
        "career": (
            {"id": analysis["career"]["id"], "title": analysis["career"]["title"]}
            if analysis["career"]
            else None
        ),
        "summary": analysis["summary"],
        "focus": focus,
        "skills": skills_matrix,
        "active_roadmap": rm_summary,
        "recent_attempts": attempts,
        "recent_interviews": interviews,
    }


def render_report_csv(report):
    """Render a student's readiness report as an Excel-safe CSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    career_title = report["career"]["title"] if report["career"] else "No career selected"
    s = report["summary"]
    writer.writerow(["Career Skill Gap Report"])
    writer.writerow(["Student", csv_safe(report["student"]["full_name"])])
    writer.writerow(["Target Career", csv_safe(career_title)])
    writer.writerow(["Generated At", csv_safe(report["generated_at"])])
    writer.writerow(["Readiness %", s["readiness_percent"] if s["readiness_percent"] is not None else "N/A"])
    writer.writerow(["Estimated Study Hours Remaining", report["focus"]["estimated_total_hours"]])
    writer.writerow([])

    writer.writerow([
        "Skill",
        "Category",
        "Importance (1-5)",
        "Required Level",
        "Current Level",
        "Self Rating",
        "Quiz Level",
        "Interview Level",
        "Gap",
        "Status",
        "Priority",
        "Estimated Hours",
    ])
    for sk in report["skills"]:
        writer.writerow([
            csv_safe(sk["name"]),
            csv_safe(sk["category"]),
            sk["importance"],
            f"{sk['required_level']} ({sk['required_name']})",
            f"{sk['current_level']} ({sk['current_name']})" if sk["current_level"] is not None else "Not assessed",
            sk["self_level"] if sk["self_level"] is not None else "",
            sk["quiz_level"] if sk["quiz_level"] is not None else "",
            sk["interview_level"] if sk["interview_level"] is not None else "",
            sk["gap"] if sk["gap"] is not None else "",
            csv_safe(sk["status"]),
            csv_safe(sk["priority"] or ""),
            sk["estimated_hours"],
        ])
    return buf.getvalue()
