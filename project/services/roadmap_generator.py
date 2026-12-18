"""Weekly roadmap generation (rule-based) and persistence helper.

The AI recommender can return its own weekly roadmap; if it is missing or invalid,
build_fallback_weeks() creates one from the (validated) per-skill recommendations.
"""
import math

from models import roadmap as roadmap_model

MAX_WEEKS = 12


def fit_to_weeks(recs, max_weeks=MAX_WEEKS):
    """Keep the highest-priority recommendations that fit into max_weeks in total."""
    kept, used = [], 0
    for r in recs:
        d = max(1, min(int(r["duration_weeks"]), max_weeks))
        if used + d > max_weeks:
            if not kept:  # always keep at least the top priority skill
                r = dict(r, duration_weeks=max_weeks)
                kept.append(r)
            break
        kept.append(r)
        used += d
    return kept


def build_fallback_weeks(recs):
    """recs: validated recommendation dicts (must contain skill_id, skill, topics, resources, assignments)."""
    weeks, wk = [], 0
    for r in fit_to_weeks(recs):
        d = r["duration_weeks"]
        topics = r["topics"] or ["Core concepts"]
        size = max(1, math.ceil(len(topics) / d))
        chunks = [topics[i * size:(i + 1) * size] for i in range(d)]
        # if there are fewer chunks of content than weeks, reuse the last chunk for practice
        chunks = [c if c else topics[-size:] for c in chunks]
        res_ids = [x["id"] for x in r.get("resources", [])]
        for i, chunk in enumerate(chunks, 1):
            wk += 1
            label = r["skill"] if d == 1 else f"{r['skill']} (part {i} of {d})"
            tasks = [
                {"title": f"Study: {', '.join(chunk)}"[:200],
                 "description": f"Work through tutorials or documentation on {', '.join(chunk)}. Take short notes in your own words.",
                 "topics": ", ".join(chunk), "estimated_hours": 3.0,
                 "skill_id": r["skill_id"], "resource_id": res_ids[0] if res_ids else None},
                {"title": f"Practice: {chunk[0]}"[:200],
                 "description": f"Complete 5 practice exercises on {chunk[0]} without copying solutions, then review your mistakes.",
                 "topics": chunk[0], "estimated_hours": 2.0, "skill_id": r["skill_id"],
                 "resource_id": res_ids[1] if len(res_ids) > 1 else (res_ids[0] if res_ids else None)},
            ]
            if i == d:
                tasks.append({"title": f"Project: {r['assignments'][0]}"[:200],
                              "description": f"Apply what you learned: {r['assignments'][0]}. Save it to GitHub.",
                              "topics": "", "estimated_hours": 4.0, "skill_id": r["skill_id"],
                              "resource_id": res_ids[-1] if res_ids else None})
            weeks.append({"week": wk, "title": label[:200],
                          "objective": f"Raise {r['skill']} from {r['current_name']} towards {r['required_name']}.",
                          "tasks": tasks})
    return weeks


def create_roadmap(user_id, career, rec_id, weeks):
    title = f"{len(weeks)}-week roadmap for {career['title']}"
    return roadmap_model.save_roadmap(user_id, career["id"], rec_id, title, weeks)
