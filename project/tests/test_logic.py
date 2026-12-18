"""Unit tests for pure logic (no database needed).  Run:  python -m pytest tests -q"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SECRET_KEY", "test")
import pytest
from services.skill_analyzer import (
    classify_gap,
    combine_levels,
    estimate_skill_hours,
    next_difficulty,
    pick_next_question,
    quiz_percent_to_level,
    recommend_next_focus,
)
from services.ai_recommender import ValidationError, extract_json, validate_ai_output
from services.mock_interviewer import _validate_ai_eval, evaluate_with_rubric
from services.report_service import csv_safe, render_report_csv
from utils import clean_text, password_problems, valid_email


@pytest.mark.parametrize("gap,expected", [(-2, ("met", None)), (0, ("met", None)), (1, ("weak", "low")),
                                          (2, ("weak", "medium")), (3, ("missing", "high")), (4, ("missing", "high"))])
def test_classify_gap(gap, expected):
    assert classify_gap(gap) == expected


def test_quiz_percent_to_level_bounds():
    assert [quiz_percent_to_level(p) for p in (0, 34, 35, 55, 75, 90, 100)] == [1, 1, 2, 3, 4, 5, 5]


def test_combine_levels():
    assert combine_levels(None, None) is None
    assert combine_levels(3, None) == 3 and combine_levels(None, 4) == 4
    assert combine_levels(5, 1) == 3          # quiz weighs more than self rating
    assert 1 <= combine_levels(1, 1) <= 5


def test_validators():
    assert valid_email("a@b.co") and not valid_email("nope") and not valid_email("a@b")
    assert password_problems("abc") and not password_problems("Abcdefg1")
    assert "<" not in clean_text("<script>alert(1)</script>hi")


GAPS = [{"skill_id": 1, "name": "SQL", "priority": "high", "current": 1, "current_name": "Beginner",
         "required": 4, "required_name": "Advanced", "gap": 3, "importance": 5},
        {"skill_id": 2, "name": "Python", "priority": "low", "current": 3, "current_name": "Intermediate",
         "required": 4, "required_name": "Advanced", "gap": 1, "importance": 3}]
RES = {1: [{"id": 10, "title": "SQLBolt", "url": "https://sqlbolt.com/", "resource_type": "practice", "skill_id": 1}], 2: []}


def good():
    return {"summary": "Focus on SQL first, then Python.",
            "recommendations": [{"skill": "SQL", "priority": "low", "reason": "Large gap in a key skill.",
                                 "topics": ["SELECT", "JOIN"], "resource_ids": [10, 999], "assignments": ["Build a DB"],
                                 "duration_weeks": 3}],
            "weekly_roadmap": [{"week": 1, "title": "SQL basics", "objective": "Write queries.",
                                "tasks": [{"title": "Learn SELECT", "description": "Do lessons", "skill": "SQL",
                                           "topics": ["SELECT"], "estimated_hours": 3, "resource_id": 10}]}]}


def test_valid_ai_output_is_normalised():
    out = validate_ai_output(good(), GAPS, RES)
    rec = out["recommendations"][0]
    assert rec["priority"] == "high"                        # AI cannot override our computed priority
    assert [r["id"] for r in rec["resources"]] == [10]      # invented resource id 999 is dropped
    assert out["weekly_roadmap"][0]["tasks"][0]["resource_id"] == 10


def test_unknown_skill_discarded_and_empty_rejected():
    d = good(); d["recommendations"][0]["skill"] = "Underwater Basket Weaving"
    with pytest.raises(ValidationError):
        validate_ai_output(d, GAPS, RES)


@pytest.mark.parametrize("mutate", [
    lambda d: d.pop("summary"),
    lambda d: d["recommendations"][0].update(duration_weeks=99),
    lambda d: d["recommendations"][0].update(topics="not a list"),
    lambda d: d.update(recommendations=[]),
])
def test_invalid_ai_output_rejected(mutate):
    d = good(); mutate(d)
    with pytest.raises(ValidationError):
        validate_ai_output(d, GAPS, RES)


def test_bad_roadmap_replaced_by_generated_one():
    d = good(); d["weekly_roadmap"][0]["tasks"][0]["estimated_hours"] = 500
    out = validate_ai_output(d, GAPS, RES)
    assert out["weekly_roadmap"] and out["weekly_roadmap"][0]["tasks"]


def test_extract_json_handles_markdown_fences_and_garbage():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(ValidationError):
        extract_json("no json here")
    with pytest.raises(ValidationError):
        extract_json("{broken")


def test_html_stripped_from_ai_text():
    d = good(); d["summary"] = "<b>Hello</b> <script>x</script>learner, start with SQL"
    assert "<" not in validate_ai_output(d, GAPS, RES)["summary"]


def test_adaptive_difficulty_and_question_picker():
    assert next_difficulty("easy", True) == "medium"
    assert next_difficulty("medium", True) == "hard"
    assert next_difficulty("hard", True) == "hard"
    assert next_difficulty("hard", False) == "medium"
    assert next_difficulty("easy", False) == "easy"

    pool = [
        {"id": 1, "skill_id": 10, "difficulty": "easy"},
        {"id": 2, "skill_id": 10, "difficulty": "medium"},
        {"id": 3, "skill_id": 10, "difficulty": "hard"},
        {"id": 4, "skill_id": 20, "difficulty": "hard"},
    ]
    q = pick_next_question(pool, asked_ids=[2], target_difficulty="hard", preferred_skill_ids=[20])
    assert q["id"] == 4
    q2 = pick_next_question(pool, asked_ids=[2, 3, 4], target_difficulty="hard")
    assert q2["id"] == 1
    q_strict = pick_next_question(pool, asked_ids=[2], target_difficulty="easy", preferred_skill_ids=[20], strict_difficulty=True)
    assert q_strict["id"] == 1


def test_combine_levels_with_interview():
    assert combine_levels(None, None, 4) == 4
    assert 1 <= combine_levels(2, 4, 5) <= 5


def test_mock_interview_rubric_and_ai_validation():
    low = evaluate_with_rubric("idk", ["scope", "hoisting"], "medium")
    assert low["score"] == 1
    high = evaluate_with_rubric(
        "let and const are block scoped, whereas var is function scoped and hoisted; for example const prevents reassignment.",
        ["scope", "block", "hoisting", "const", "let", "var"],
        "easy",
    )
    assert high["score"] >= 4

    ok = _validate_ai_eval({
        "score": 4,
        "feedback": "Clear explanation of block scoping.",
        "strengths": ["scope", "const"],
        "missing_points": "temporal dead zone",
        "next_difficulty": "hard",
        "next_question": "Explain closures and lexical scope in JavaScript.",
        "next_expected_concepts": ["closure", "lexical"],
    }, need_next=True)
    assert ok["score"] == 4 and ok["next_difficulty"] == "hard"
    with pytest.raises(ValidationError):
        _validate_ai_eval({"score": 9, "feedback": "Bad score"}, need_next=False)


def test_estimate_hours_and_recommend_next_focus():
    assert estimate_skill_hours(0, 5) == 0.0
    assert estimate_skill_hours(2, 4) == 10.0
    analysis = {
        "skills": [
            {"skill_id": 1, "name": "SQL", "required": 4, "current": 1, "gap": 3, "status": "missing",
             "priority": "high", "importance": 5, "interview_level": None},
            {"skill_id": 2, "name": "HTML", "required": 3, "current": 3, "gap": 0, "status": "met",
             "priority": None, "importance": 4, "interview_level": 4},
            {"skill_id": 3, "name": "React", "required": 3, "current": None, "gap": None, "status": "not_assessed",
             "priority": None, "importance": 5, "interview_level": None},
        ],
        "learning_order": [
            {"skill_id": 1, "name": "SQL", "required": 4, "current": 1, "gap": 3, "status": "missing",
             "priority": "high", "importance": 5},
        ],
    }
    focus = recommend_next_focus(analysis)
    assert focus["estimated_total_hours"] == 16.5
    assert focus["recommended_quiz_difficulty"] == "easy"
    assert focus["top_gap_skills"][0]["name"] == "SQL"
    assert focus["unassessed_priority_skills"][0]["name"] == "React"
    assert [c["name"] for c in focus["interview_candidates"]] == ["SQL"]


def test_csv_safe_and_render_report_csv():
    assert csv_safe("=CMD()") == "'=CMD()"
    assert csv_safe("+1+1") == "'+1+1"
    assert csv_safe("-2") == "'-2"
    assert csv_safe("@SUM(A1)") == "'@SUM(A1)"
    assert csv_safe("Python") == "Python"

    report = {
        "generated_at": "2026-12-08 22:00:00",
        "student": {"id": 1, "full_name": "=EvilUser"},
        "career": {"id": 1, "title": "Web Developer"},
        "summary": {"readiness_percent": 65},
        "focus": {"estimated_total_hours": 11.0},
        "skills": [
            {
                "name": "SQL", "category": "Databases", "importance": 5,
                "required_level": 4, "required_name": "Advanced",
                "current_level": 2, "current_name": "Basic",
                "self_level": 2, "quiz_level": 2, "interview_level": None,
                "gap": 2, "status": "weak", "priority": "medium", "estimated_hours": 11.0,
            }
        ],
    }
    csv_out = render_report_csv(report)
    assert "'=EvilUser" in csv_out
    assert "Web Developer" in csv_out
    assert "SQL,Databases,5,4 (Advanced),2 (Basic),2,2,,2,weak,medium,11.0" in csv_out
