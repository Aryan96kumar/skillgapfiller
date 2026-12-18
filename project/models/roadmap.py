"""Roadmap and task data access."""
from database.db_connection import execute, log_progress, query, transaction


def active_roadmap(user_id, career_id=None):
    if career_id is not None:
        return query("SELECT * FROM learning_roadmaps WHERE user_id=? AND career_id=? AND status='active' "
                     "ORDER BY id DESC LIMIT 1", (user_id, career_id), one=True)
    return query("SELECT * FROM learning_roadmaps WHERE user_id=? AND status='active' "
                 "ORDER BY id DESC LIMIT 1", (user_id,), one=True)


def tasks_for(roadmap_id):
    return query(
        "SELECT t.*, s.name AS skill_name, r.title AS resource_title, r.url AS resource_url "
        "FROM roadmap_tasks t LEFT JOIN skills s ON s.id=t.skill_id "
        "LEFT JOIN learning_resources r ON r.id=t.resource_id AND r.is_verified=1 "
        "WHERE t.roadmap_id=? ORDER BY t.week_number, t.sort_order, t.id", (roadmap_id,))


def weeks_grouped(tasks):
    weeks = {}
    for t in tasks:
        w = weeks.setdefault(t["week_number"], {"week": t["week_number"], "title": t["week_title"],
                                                "objective": t["objective"], "tasks": [],
                                                "hours": 0.0, "done": 0})
        w["tasks"].append(t)
        w["hours"] += float(t["estimated_hours"])
        w["done"] += 1 if t["is_completed"] else 0
    return [weeks[k] for k in sorted(weeks)]


def save_roadmap(user_id, career_id, rec_id, title, weeks):
    """Archive the previous active roadmap and store a new one. Returns roadmap id."""
    with transaction() as cur:
        cur.execute("UPDATE learning_roadmaps SET status='archived' WHERE user_id=? AND status='active'",
                    (user_id,))
        cur.execute("INSERT INTO learning_roadmaps (user_id, career_id, recommendation_id, title, total_weeks) "
                    "VALUES (?,?,?,?,?)", (user_id, career_id, rec_id, title[:200], len(weeks)))
        rid = cur.lastrowid
        order = 0
        for w in weeks:
            for t in w["tasks"]:
                order += 1
                cur.execute(
                    "INSERT INTO roadmap_tasks (roadmap_id, week_number, week_title, objective, skill_id, title, "
                    "description, topics, resource_id, estimated_hours, sort_order) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (rid, w["week"], w["title"][:200], w["objective"][:500], t.get("skill_id"), t["title"][:200],
                     t["description"][:700], t.get("topics", "")[:500], t.get("resource_id"),
                     t["estimated_hours"], order))
        log_progress(user_id, "roadmap_generated", f"New {len(weeks)}-week roadmap generated", cur=cur)
    return rid


def toggle_task(user_id, task_id, completed):
    """Mark a task done/undone. Only the owner of the roadmap may change it."""
    task = query("SELECT t.id, t.title, t.skill_id FROM roadmap_tasks t "
                 "JOIN learning_roadmaps r ON r.id=t.roadmap_id WHERE t.id=? AND r.user_id=?",
                 (task_id, user_id), one=True)
    if not task:
        return None
    with transaction() as cur:
        cur.execute("UPDATE roadmap_tasks SET is_completed=?, "
                    "completed_at=CASE WHEN ?=1 THEN datetime('now','localtime') ELSE NULL END WHERE id=?",
                    (1 if completed else 0, 1 if completed else 0, task_id))
        log_progress(user_id, "task_completed" if completed else "task_reopened",
                     ("Completed: " if completed else "Reopened: ") + task["title"],
                     skill_id=task["skill_id"], task_id=task_id, cur=cur)
    return task


def progress_counts(roadmap_id):
    row = query("SELECT COUNT(*) AS total, COALESCE(SUM(is_completed),0) AS done, "
                "COALESCE(SUM(estimated_hours),0) AS hours, "
                "COALESCE(SUM(CASE WHEN is_completed=1 THEN estimated_hours ELSE 0 END),0) AS hours_done "
                "FROM roadmap_tasks WHERE roadmap_id=?", (roadmap_id,), one=True)
    total, done = int(row["total"]), int(row["done"])
    return {"total": total, "done": done, "pending": total - done,
            "percent": round(done * 100 / total) if total else 0,
            "hours": float(row["hours"]), "hours_done": float(row["hours_done"])}
