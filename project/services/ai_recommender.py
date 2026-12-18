"""AI recommendation engine.

Pipeline
  1. fetch selected career           6. send validated data to the AI API
  2. fetch required skills           7. generate recommendations + weekly roadmap
  3. fetch current skill levels      8. validate the returned JSON (strictly)
  4. analyse gaps                    9. save to SQLite (.db)
  5. pick high-priority gaps        10. (dashboard / pages read the saved rows)

If no API key is set, the API fails, or the response does not validate, a
rule-based fallback produces the recommendations instead. The API key is read
from the environment on the server and is never sent to the browser.
"""
import json
import re

import requests

from config import Config
from database.db_connection import execute, log_progress
from models import skill as skill_model
from services import roadmap_generator
from services.skill_analyzer import PRIORITY_RANK, analyze_skill_gap
from services.skill_playbook import GENERIC, PLAYBOOK

MAX_SKILLS = 6
DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "openai": "gpt-4o-mini"}


class RecommendationError(Exception):
    """User-facing problem (no career selected, nothing assessed, ...)."""


class ValidationError(Exception):
    """AI output did not match the expected structure."""


# ------------------------------------------------------------------ data prep
def _prepare(user_id):
    analysis = analyze_skill_gap(user_id)
    if not analysis["career"]:
        raise RecommendationError("Select a target career first.")
    s = analysis["summary"]
    if s["assessed"] == 0:
        raise RecommendationError("Complete the skill assessment first - recommendations are built from your real results.")
    gaps = analysis["learning_order"][:MAX_SKILLS]
    if not gaps:
        if s["not_assessed"]:
            raise RecommendationError(f"No gaps found in the {s['assessed']} skills you assessed. "
                                      f"Assess the remaining {s['not_assessed']} skills to get a full picture.")
        raise RecommendationError("You meet every requirement for this career. Great work!")
    resources = skill_model.verified_resources([g["skill_id"] for g in gaps])
    by_skill = {}
    for r in resources:
        by_skill.setdefault(r["skill_id"], []).append(r)
    return analysis, gaps, by_skill


# ------------------------------------------------------------------ AI call
def ai_configured():
    return bool(Config.AI_API_KEY)


def _build_prompt(analysis, gaps, by_skill):
    data = {
        "career": analysis["career"]["title"],
        "levels": "1=Beginner 2=Basic 3=Intermediate 4=Advanced 5=Expert",
        "skills_to_improve": [
            {"skill": g["name"], "current_level": g["current"], "required_level": g["required"],
             "gap": g["gap"], "importance_1_to_5": g["importance"], "priority": g["priority"],
             "candidate_resources": [{"id": r["id"], "title": r["title"], "type": r["resource_type"]}
                                     for r in by_skill.get(g["skill_id"], [])]}
            for g in gaps],
        "not_yet_assessed_skills": [s["name"] for s in analysis["not_assessed"]],
    }
    system = ("You are a career mentor. Respond with ONE JSON object and nothing else (no markdown). "
              "Only use skills listed in skills_to_improve. Only reference resources by the ids given in "
              "candidate_resources - never invent URLs or ids. Be specific and realistic for a student.")
    schema = {
        "summary": "2-3 sentence personalised overview",
        "recommendations": [{
            "skill": "exact skill name", "priority": "high|medium|low",
            "reason": "why this skill, referencing the student's levels",
            "topics": ["3-6 topics in learning order"], "resource_ids": [1],
            "assignments": ["1-3 practical projects/exercises"], "duration_weeks": 2}],
        "weekly_roadmap": [{
            "week": 1, "title": "short title", "objective": "learning objective",
            "tasks": [{"title": "task", "description": "what to do", "skill": "exact skill name",
                       "topics": ["topic"], "estimated_hours": 3, "resource_id": 1}]}],
    }
    user = (f"Student data:\n{json.dumps(data)}\n\nReturn JSON in exactly this shape:\n{json.dumps(schema)}\n\n"
            "Rules: recommendations ordered by what to learn first; at most 12 weeks in weekly_roadmap; "
            "2-4 tasks per week; weekly estimated_hours total between 4 and 15; "
            "weekly_roadmap must cover the recommended skills in the same order.")
    return system, user


def _call_api(system, user):
    provider = Config.AI_PROVIDER
    model = Config.AI_MODEL or DEFAULT_MODELS.get(provider, "")
    if provider == "anthropic":
        resp = requests.post("https://api.anthropic.com/v1/messages", timeout=Config.AI_TIMEOUT_SECONDS,
                             headers={"x-api-key": Config.AI_API_KEY, "anthropic-version": "2023-06-01",
                                      "content-type": "application/json"},
                             json={"model": model, "max_tokens": 4096, "system": system,
                                   "messages": [{"role": "user", "content": user}]})
        resp.raise_for_status()
        return "".join(b.get("text", "") for b in resp.json().get("content", []))
    if provider == "openai":
        resp = requests.post("https://api.openai.com/v1/chat/completions", timeout=Config.AI_TIMEOUT_SECONDS,
                             headers={"Authorization": f"Bearer {Config.AI_API_KEY}"},
                             json={"model": model, "response_format": {"type": "json_object"},
                                   "messages": [{"role": "system", "content": system},
                                                {"role": "user", "content": user}]})
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    raise RuntimeError(f"Unknown AI_PROVIDER '{provider}'")


# ------------------------------------------------------------------ validation
def _text(value, name, max_len, min_len=1):
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be text")
    value = re.sub(r"<[^>]*>", "", value).strip()
    if len(value) < min_len:
        raise ValidationError(f"{name} is too short")
    return value[:max_len]


def _text_list(value, name, max_items, max_len, min_items=1):
    if not isinstance(value, list) or len(value) < min_items:
        raise ValidationError(f"{name} must be a list with at least {min_items} item(s)")
    items = [_text(v, name, max_len) for v in value[:max_items] if isinstance(v, str) and v.strip()]
    if not items:
        raise ValidationError(f"{name} is empty")
    return items


def extract_json(raw):
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        raise ValidationError("response contains no JSON object")
    try:
        return json.loads(raw[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ValidationError(f"invalid JSON: {exc.msg}")


def validate_ai_output(data, gaps, by_skill):
    """Return a clean, trusted payload or raise ValidationError."""
    if not isinstance(data, dict):
        raise ValidationError("top level must be an object")
    gap_by_name = {g["name"].lower(): g for g in gaps}
    all_res = {r["id"]: r for lst in by_skill.values() for r in lst}

    summary = _text(data.get("summary"), "summary", 600, 10)
    raw_recs = data.get("recommendations")
    if not isinstance(raw_recs, list) or not raw_recs:
        raise ValidationError("recommendations missing")

    recs, seen = [], set()
    for item in raw_recs:
        if not isinstance(item, dict):
            continue
        g = gap_by_name.get(str(item.get("skill", "")).strip().lower())
        if not g or g["skill_id"] in seen:  # unknown / duplicate skills are discarded
            continue
        seen.add(g["skill_id"])
        duration = item.get("duration_weeks")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not 1 <= duration <= 12:
            raise ValidationError(f"duration_weeks invalid for {g['name']}")
        allowed = {r["id"] for r in by_skill.get(g["skill_id"], [])}
        ids = [i for i in item.get("resource_ids", []) if isinstance(i, int) and i in allowed] \
            if isinstance(item.get("resource_ids", []), list) else []
        ids = ids or [r["id"] for r in by_skill.get(g["skill_id"], [])][:3]
        recs.append({
            "skill_id": g["skill_id"], "skill": g["name"],
            "priority": g["priority"],  # ground truth from our own gap calculation
            "reason": _text(item.get("reason"), "reason", 500, 10),
            "topics": _text_list(item.get("topics"), "topics", 8, 100),
            "assignments": _text_list(item.get("assignments"), "assignments", 4, 200),
            "duration_weeks": int(round(duration)),
            "resources": [{"id": i, "title": all_res[i]["title"], "url": all_res[i]["url"],
                           "type": all_res[i]["resource_type"]} for i in ids],
            "current_name": g["current_name"], "required_name": g["required_name"], "gap": g["gap"],
        })
    if not recs:
        raise ValidationError("no recommendation matched the student's skill gaps")
    order = {g["name"]: i for i, g in enumerate(gaps)}
    recs.sort(key=lambda r: (-PRIORITY_RANK[r["priority"]], order[r["skill"]]))

    gap_ids = {g["name"].lower(): g["skill_id"] for g in gaps}
    try:
        weeks = _validate_weeks(data.get("weekly_roadmap"), gap_ids, all_res)
    except ValidationError:
        # valid recommendations but unusable roadmap: build the roadmap ourselves from them
        weeks = roadmap_generator.build_fallback_weeks(recs)
    return {"summary": summary, "recommendations": recs, "weekly_roadmap": weeks}


def _validate_weeks(raw_weeks, gap_ids, all_res):
    weeks = []
    if not isinstance(raw_weeks, list) or not raw_weeks or len(raw_weeks) > 12:
        raise ValidationError("weekly_roadmap must have 1-12 weeks")
    for n, w in enumerate(raw_weeks, 1):
        if not isinstance(w, dict) or not isinstance(w.get("tasks"), list) or not 1 <= len(w["tasks"]) <= 6:
            raise ValidationError(f"week {n} must contain 1-6 tasks")
        tasks, hours = [], 0.0
        for t in w["tasks"]:
            if not isinstance(t, dict):
                raise ValidationError(f"week {n} has an invalid task")
            hrs = t.get("estimated_hours")
            if isinstance(hrs, bool) or not isinstance(hrs, (int, float)) or not 0.5 <= hrs <= 20:
                raise ValidationError(f"week {n} task hours invalid")
            hours += hrs
            rid = t.get("resource_id")
            topics = t.get("topics", [])
            tasks.append({
                "title": _text(t.get("title"), "task title", 150),
                "description": _text(t.get("description"), "task description", 500, 5),
                "topics": ", ".join(_text(x, "topic", 80) for x in topics[:6] if isinstance(x, str)) if isinstance(topics, list) else "",
                "estimated_hours": round(float(hrs), 1),
                "skill_id": gap_ids.get(str(t.get("skill", "")).strip().lower()),
                "resource_id": rid if isinstance(rid, int) and rid in all_res else None})
        if hours > 40:
            raise ValidationError(f"week {n} is over 40 hours")
        weeks.append({"week": n, "title": _text(w.get("title"), "week title", 150),
                      "objective": _text(w.get("objective"), "week objective", 300, 5), "tasks": tasks})
    return weeks


# ------------------------------------------------------------------ fallback
def rule_based(analysis, gaps, by_skill):
    recs = []
    for g in gaps:
        topics, project = PLAYBOOK.get(g["name"], GENERIC)
        start = min(max(g["current"] - 1, 0), 2)
        topics = topics[start:] or topics
        duration = min(g["gap"], 3)
        res = by_skill.get(g["skill_id"], [])[:3]
        recs.append({
            "skill_id": g["skill_id"], "skill": g["name"], "priority": g["priority"],
            "reason": (f"You are at {g['current_name']} level but {analysis['career']['title']} needs "
                       f"{g['required_name']} (gap {g['gap']}, importance {g['importance']}/5)."),
            "topics": topics[:5],
            "assignments": [project, f"Solve 10 practice exercises on {topics[0]}"],
            "duration_weeks": duration,
            "resources": [{"id": r["id"], "title": r["title"], "url": r["url"], "type": r["resource_type"]} for r in res],
            "current_name": g["current_name"], "required_name": g["required_name"], "gap": g["gap"]})
    recs = roadmap_generator.fit_to_weeks(recs)
    s = analysis["summary"]
    first = recs[0]["skill"]
    summary = (f"For {analysis['career']['title']} you have {s['high']} high, {s['medium']} medium and {s['low']} low "
               f"priority gaps among the {s['assessed']} skills you assessed. Start with {first}, then follow the "
               f"order below.")
    if s["not_assessed"]:
        summary += f" {s['not_assessed']} required skills are not assessed yet."
    return {"summary": summary, "recommendations": recs, "weekly_roadmap": roadmap_generator.build_fallback_weeks(recs)}


# ------------------------------------------------------------------ entry point
def generate_for_user(user_id):
    """Run the whole pipeline. Returns {'recommendation_id', 'roadmap_id', 'source', 'note'}."""
    analysis, gaps, by_skill = _prepare(user_id)
    payload, source, note = None, "fallback", None

    if not ai_configured():
        note = "No AI_API_KEY configured - used the rule-based recommender."
    else:
        try:
            system, user = _build_prompt(analysis, gaps, by_skill)
            payload = validate_ai_output(extract_json(_call_api(system, user)), gaps, by_skill)
            source = "ai"
        except ValidationError as exc:
            note = f"AI response failed validation ({exc}) - used the rule-based recommender."
        except (requests.RequestException, RuntimeError, KeyError, ValueError) as exc:
            note = f"AI service unavailable ({type(exc).__name__}) - used the rule-based recommender."
    if payload is None:
        payload = rule_based(analysis, gaps, by_skill)

    career = analysis["career"]
    rec_id = execute("INSERT INTO ai_recommendations (user_id, career_id, source, summary, payload, note) "
                     "VALUES (?,?,?,?,?,?)",
                     (user_id, career["id"], source, payload["summary"][:1000], json.dumps(payload), note))
    weeks = payload["weekly_roadmap"]
    # keep task->resource links only for rows that exist (rule-based weeks already carry ids)
    roadmap_id = roadmap_generator.create_roadmap(user_id, career, rec_id, weeks)
    log_progress(user_id, "recommendation",
                 f"{'AI' if source == 'ai' else 'Rule-based'} recommendations generated for {career['title']}")
    return {"recommendation_id": rec_id, "roadmap_id": roadmap_id, "source": source, "note": note}
