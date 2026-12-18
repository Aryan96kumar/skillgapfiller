"""Skill assessment: self-rating + adaptive/classic multiple-choice quiz with automatic scoring."""
import random
import time

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from config import Config
from database.db_connection import log_progress, query, transaction
from models import skill as skill_model
from services.skill_analyzer import (
    combine_levels,
    next_difficulty,
    pick_next_question,
    quiz_percent_to_level,
)
from utils import current_user, student_required, to_int

bp = Blueprint("assessment", __name__)


def _persist_assessment(user_id, career_id, reqs, existing, self_levels, graded, mode="standard"):
    """Save attempt, answers, blended user_skills and activity logs in one transaction."""
    per_skill = {}
    for _, sid, _, ok in graded:
        p = per_skill.setdefault(sid, [0, 0])
        p[0] += ok
        p[1] += 1
    total, correct = len(graded), sum(g[3] for g in graded)
    score = round(correct * 100 / total, 2) if total else 0

    with transaction() as cur:
        cur.execute(
            "INSERT INTO assessment_attempts (user_id, career_id, total_questions, correct_answers, "
            "score_percent, mode) VALUES (?,?,?,?,?,?)",
            (user_id, career_id, total, correct, score, mode),
        )
        attempt_id = cur.lastrowid
        for qid, _, oid, ok in graded:
            cur.execute(
                "INSERT INTO assessment_answers (attempt_id, question_id, option_id, is_correct) "
                "VALUES (?,?,?,?)",
                (attempt_id, qid, oid, ok),
            )
        for sid in set(self_levels) | set(per_skill):
            old = existing.get(sid) or {}
            self_lvl = self_levels.get(sid, old.get("self_level"))
            quiz_lvl = old.get("quiz_level")
            interview_lvl = old.get("interview_level")
            if sid in per_skill:
                c, n = per_skill[sid]
                quiz_lvl = quiz_percent_to_level(c * 100 / n)
            level = combine_levels(self_lvl, quiz_lvl, interview_lvl)
            cur.execute(
                "INSERT INTO user_skills (user_id, skill_id, level, self_level, quiz_level, interview_level, assessed_at) "
                "VALUES (?,?,?,?,?,?,datetime('now','localtime')) "
                "ON CONFLICT(user_id, skill_id) DO UPDATE SET level=excluded.level, self_level=excluded.self_level, "
                "quiz_level=excluded.quiz_level, interview_level=excluded.interview_level, "
                "assessed_at=datetime('now','localtime')",
                (user_id, sid, level, self_lvl, quiz_lvl, interview_lvl),
            )
            log_progress(
                user_id,
                "assessment",
                f"Assessed {reqs[sid]['name']}: {Config.LEVELS[level]}",
                skill_id=sid,
                level=level,
                cur=cur,
            )
    return attempt_id


def _load_result(attempt_id, user_id):
    attempt = query(
        "SELECT * FROM assessment_attempts WHERE id=? AND user_id=?",
        (attempt_id, user_id),
        one=True,
    )
    if not attempt:
        return None
    breakdown = query(
        "SELECT s.id AS skill_id, s.name, COUNT(*) AS answered, SUM(a.is_correct) AS correct "
        "FROM assessment_answers a JOIN assessment_questions q ON q.id=a.question_id "
        "JOIN skills s ON s.id=q.skill_id WHERE a.attempt_id=? GROUP BY s.id, s.name ORDER BY s.name",
        (attempt_id,),
    )
    for b in breakdown:
        b["correct"] = int(b["correct"] or 0)
        b["percent"] = round(b["correct"] * 100 / b["answered"])
        b["level"] = quiz_percent_to_level(b["percent"])
        b["level_name"] = Config.LEVELS[b["level"]]

    diff_rows = query(
        "SELECT q.difficulty, COUNT(*) AS answered, SUM(a.is_correct) AS correct "
        "FROM assessment_answers a JOIN assessment_questions q ON q.id=a.question_id "
        "WHERE a.attempt_id=? GROUP BY q.difficulty",
        (attempt_id,),
    )
    diff_map = {
        r["difficulty"]: {"answered": int(r["answered"]), "correct": int(r["correct"] or 0)}
        for r in diff_rows
    }

    review = query(
        "SELECT q.id AS question_id, q.question_text, q.difficulty, q.explanation, s.name AS skill_name, "
        "a.is_correct, chosen.option_text AS chosen_text, corr.option_text AS correct_text "
        "FROM assessment_answers a "
        "JOIN assessment_questions q ON q.id=a.question_id "
        "JOIN skills s ON s.id=q.skill_id "
        "LEFT JOIN assessment_options chosen ON chosen.id=a.option_id "
        "LEFT JOIN assessment_options corr ON corr.question_id=q.id AND corr.is_correct=1 "
        "WHERE a.attempt_id=? ORDER BY a.id",
        (attempt_id,),
    )
    judgment = None
    if attempt["total_questions"]:
        pct = float(attempt["score_percent"])
        hard_stats = diff_map.get("hard")
        med_stats = diff_map.get("medium")
        hard_pct = (hard_stats["correct"] * 100 / hard_stats["answered"]) if hard_stats and hard_stats["answered"] else None
        med_pct = (med_stats["correct"] * 100 / med_stats["answered"]) if med_stats and med_stats["answered"] else None
        if pct >= 80 and ((hard_pct is not None and hard_pct >= 70) or (med_pct is not None and med_pct >= 80)):
            judgment = {
                "tier": "Expert Ready" if (hard_pct is not None and hard_pct >= 70) else "Intermediate Ready",
                "badge": "pill-met",
                "message": "Strong mastery! Challenge yourself with Expert-level questions or a Mock Interview.",
            }
        elif pct >= 55:
            judgment = {
                "tier": "Intermediate Level",
                "badge": "pill-medium",
                "message": "Good core understanding. Review missed explanations and step up to Intermediate/Expert.",
            }
        else:
            judgment = {
                "tier": "Beginner Level",
                "badge": "pill-high",
                "message": "Foundations need practice. Start with Beginner questions and study the linked resources.",
            }
    return {"attempt": attempt, "breakdown": breakdown, "difficulty": diff_map, "review": review, "judgment": judgment}


@bp.route("/assessment")
@student_required
def assessment():
    user = current_user()
    if not user["selected_career_id"]:
        flash("Choose a target career before taking the assessment.", "warning")
        return redirect(url_for("career.careers"))
    reqs = skill_model.career_requirements(user["selected_career_id"])
    levels = skill_model.user_levels(user["id"])
    questions = skill_model.questions_for_skills([r["skill_id"] for r in reqs])
    by_skill = {}
    diff_counts = {"easy": 0, "medium": 0, "hard": 0}
    for q in questions:
        random.shuffle(q["options"])  # option order is random on every visit
        by_skill.setdefault(q["skill_id"], []).append(q)
        d = q.get("difficulty", "medium")
        if d in diff_counts:
            diff_counts[d] += 1
    for r in reqs:
        r["current"] = levels.get(r["skill_id"])
        r["questions"] = by_skill.get(r["skill_id"], [])

    attempt_id = to_int(request.args.get("result"))
    result = _load_result(attempt_id, user["id"]) if attempt_id else None
    history = query(
        "SELECT a.*, c.title AS career_title FROM assessment_attempts a "
        "LEFT JOIN careers c ON c.id=a.career_id WHERE a.user_id=? ORDER BY a.id DESC LIMIT 8",
        (user["id"],),
    )
    return render_template(
        "assessment.html",
        skills=reqs,
        result=result,
        history=history,
        career=query("SELECT * FROM careers WHERE id=?", (user["selected_career_id"],), one=True),
        total_questions=len(questions),
        diff_counts=diff_counts,
    )


@bp.route("/submit-assessment", methods=["POST"])
@student_required
def submit_assessment():
    user = current_user()
    career_id = user["selected_career_id"]
    if not career_id:
        flash("Choose a target career first.", "warning")
        return redirect(url_for("career.careers"))

    reqs = {r["skill_id"]: r for r in skill_model.career_requirements(career_id)}
    existing = skill_model.user_levels(user["id"])

    # 1. self-assessment (blank = skip). Only skills of the selected career are accepted.
    self_levels = {}
    for sid in reqs:
        raw = request.form.get(f"self_{sid}", "")
        if raw != "":
            lvl = to_int(raw, None, 1, 5)
            if lvl is None:
                flash("Invalid proficiency level submitted.", "danger")
                return redirect(url_for("assessment.assessment"))
            self_levels[sid] = lvl

    # 2. quiz answers: verify every question/option against the database
    answers = {}
    for key, val in request.form.items():
        if key.startswith("q_"):
            qid, oid = to_int(key[2:]), to_int(val)
            if qid and oid:
                answers[qid] = oid
    graded = []  # (question_id, skill_id, option_id, is_correct)
    if answers:
        marks = ",".join(["?"] * len(answers))
        rows = query(
            f"SELECT q.id AS qid, q.skill_id, o.id AS oid, o.is_correct FROM assessment_questions q "
            f"JOIN assessment_options o ON o.question_id=q.id WHERE q.is_active=1 AND q.id IN ({marks})",
            tuple(answers),
        )
        valid = {(r["qid"], r["oid"]): r for r in rows}
        for qid, oid in answers.items():
            r = valid.get((qid, oid))
            if r and r["skill_id"] in reqs:
                graded.append((qid, r["skill_id"], oid, int(r["is_correct"])))

    if not self_levels and not graded:
        flash("Rate at least one skill or answer at least one quiz question before submitting.", "warning")
        return redirect(url_for("assessment.assessment"))

    attempt_id = _persist_assessment(user["id"], career_id, reqs, existing, self_levels, graded, mode="standard")
    flash("Assessment saved. Your skill levels have been updated.", "success")
    return redirect(url_for("assessment.assessment", result=attempt_id))


# ------------------------------------------------------------------ adaptive timed quiz
def _format_question(q):
    opts = list(q["options"])
    random.shuffle(opts)
    return {
        "id": q["id"],
        "skill_id": q["skill_id"],
        "skill_name": q["skill_name"],
        "difficulty": q.get("difficulty", "medium"),
        "question_text": q["question_text"],
        "options": [{"id": o["id"], "option_text": o["option_text"]} for o in opts],
    }


@bp.route("/assessment/adaptive/start", methods=["POST"])
@student_required
def adaptive_start():
    user = current_user()
    career_id = user["selected_career_id"]
    if not career_id:
        return jsonify(error="Choose a target career first."), 400

    body = request.get_json(silent=True) or {}
    skill_id = to_int(body.get("skill_id"))
    reqs = skill_model.career_requirements(career_id)
    req_ids = [r["skill_id"] for r in reqs]
    if skill_id:
        if skill_id not in req_ids:
            return jsonify(error="Skill does not belong to your selected career."), 400
        target_skills = [skill_id]
    else:
        target_skills = req_ids

    pool = skill_model.questions_for_skills(target_skills)
    if not pool:
        return jsonify(error="No quiz questions are available for this selection yet."), 400

    requested_count = to_int(body.get("count"), 10, 1, 30)
    total = min(requested_count, len(pool))
    level_map = {
        "beginner": ("easy", 60),
        "easy": ("easy", 60),
        "intermediate": ("medium", 45),
        "medium": ("medium", 45),
        "expert": ("hard", 30),
        "hard": ("hard", 30),
    }
    raw_level = str(body.get("level") or body.get("difficulty") or "intermediate").strip().lower()
    start_diff, sec_per_q = level_map.get(raw_level, ("medium", 45))
    strict_mode = str(body.get("quiz_style") or "adaptive").strip().lower() == "fixed"

    if strict_mode:
        tier_pool = [q for q in pool if q.get("difficulty") == start_diff]
        if tier_pool:
            total = min(requested_count, len(tier_pool))

    existing = skill_model.user_levels(user["id"])
    unassessed_ids = [sid for sid in target_skills if sid not in existing]
    first_q = pick_next_question(
        pool,
        [],
        start_diff,
        preferred_skill_ids=unassessed_ids or target_skills,
        strict_difficulty=strict_mode,
    )
    time_limit_sec = total * sec_per_q

    session["adaptive_quiz"] = {
        "career_id": career_id,
        "skill_ids": target_skills,
        "preferred_skills": unassessed_ids or target_skills,
        "total": total,
        "time_limit_sec": time_limit_sec,
        "started_at": time.time(),
        "difficulty": start_diff,
        "strict": strict_mode,
        "streak": 0,
        "asked": [first_q["id"]],
        "answers": [],
        "current_qid": first_q["id"],
    }
    session.modified = True
    return jsonify(
        question=_format_question(first_q),
        progress={"answered": 0, "total": total, "difficulty": first_q.get("difficulty", start_diff), "streak": 0},
        time_limit_sec=time_limit_sec,
    )


@bp.route("/assessment/adaptive/answer", methods=["POST"])
@student_required
def adaptive_answer():
    user = current_user()
    state = session.get("adaptive_quiz")
    if not state or state.get("career_id") != user["selected_career_id"]:
        return jsonify(error="No active adaptive quiz session. Please start a new quiz."), 400

    started_at = state.get("started_at")
    limit_sec = state.get("time_limit_sec")
    if started_at and limit_sec and (time.time() - started_at) > (limit_sec + 5):
        return jsonify(error="Quiz time expired. Please finish and save your submitted answers.", expired=True), 400

    body = request.get_json(silent=True) or {}
    qid = to_int(body.get("question_id"))
    oid = to_int(body.get("option_id"))
    if not qid or qid != state.get("current_qid") or not oid:
        return jsonify(error="Invalid question or option submitted."), 400

    rows = query(
        "SELECT q.id AS qid, q.skill_id, q.explanation, o.id AS oid, o.option_text, o.is_correct "
        "FROM assessment_questions q JOIN assessment_options o ON o.question_id=q.id "
        "WHERE q.is_active=1 AND q.id=?",
        (qid,),
    )
    chosen = next((r for r in rows if r["oid"] == oid), None)
    correct_row = next((r for r in rows if r["is_correct"] == 1), None)
    if not chosen:
        return jsonify(error="Selected option is invalid."), 400

    is_ok = int(chosen["is_correct"])
    state["answers"].append([qid, chosen["skill_id"], oid, is_ok])
    state["streak"] = (state["streak"] + 1) if is_ok else 0
    if not state.get("strict"):
        state["difficulty"] = next_difficulty(state.get("difficulty", "medium"), bool(is_ok))

    next_q = None
    if len(state["answers"]) < state["total"]:
        pool = skill_model.questions_for_skills(state["skill_ids"])
        picked = pick_next_question(
            pool,
            state["asked"],
            state["difficulty"],
            preferred_skill_ids=state.get("preferred_skills"),
            strict_difficulty=bool(state.get("strict")),
        )
        if picked:
            state["asked"].append(picked["id"])
            state["current_qid"] = picked["id"]
            next_q = _format_question(picked)
        else:
            state["current_qid"] = None
    else:
        state["current_qid"] = None

    session["adaptive_quiz"] = state
    session.modified = True

    return jsonify(
        is_correct=bool(is_ok),
        correct_option_id=correct_row["oid"] if correct_row else None,
        correct_option_text=correct_row["option_text"] if correct_row else "",
        explanation=chosen.get("explanation") or "Review the core concept behind this question.",
        next_question=next_q,
        progress={
            "answered": len(state["answers"]),
            "total": state["total"],
            "difficulty": state["difficulty"],
            "streak": state["streak"],
        },
    )


@bp.route("/assessment/adaptive/finish", methods=["POST"])
@student_required
def adaptive_finish():
    user = current_user()
    state = session.get("adaptive_quiz")
    if not state:
        return jsonify(error="No active adaptive quiz session."), 400
    graded = [tuple(a) for a in state.get("answers", [])]
    if not graded:
        session.pop("adaptive_quiz", None)
        return jsonify(error="Answer at least one question before finishing."), 400

    career_id = state["career_id"]
    reqs = {r["skill_id"]: r for r in skill_model.career_requirements(career_id)}
    existing = skill_model.user_levels(user["id"])
    filtered = [g for g in graded if g[1] in reqs]
    attempt_id = _persist_assessment(user["id"], career_id, reqs, existing, {}, filtered, mode="adaptive")
    session.pop("adaptive_quiz", None)
    session.modified = True
    return jsonify(attempt_id=attempt_id, redirect_url=url_for("assessment.assessment", result=attempt_id))
