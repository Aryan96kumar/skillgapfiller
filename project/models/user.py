"""User and profile data access."""
from database.db_connection import execute, query, transaction


def get_by_email(email):
    return query("SELECT * FROM users WHERE email=?", (email,), one=True)


def get_by_id(user_id):
    return query("SELECT * FROM users WHERE id=?", (user_id,), one=True)


def create_user(full_name, email, password_hash, role="student"):
    with transaction() as cur:
        cur.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES (?,?,?,?)",
                    (full_name, email, password_hash, role))
        uid = cur.lastrowid
        if role == "student":
            cur.execute("INSERT INTO student_profiles (user_id) VALUES (?)", (uid,))
    return uid


def touch_login(user_id):
    execute("UPDATE users SET last_login=datetime('now','localtime') WHERE id=?", (user_id,))


def update_password(user_id, password_hash):
    execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, user_id))


def get_profile(user_id):
    return query("SELECT * FROM student_profiles WHERE user_id=?", (user_id,), one=True) or {}


def save_profile(user_id, full_name, data):
    with transaction() as cur:
        cur.execute("UPDATE users SET full_name=? WHERE id=?", (full_name, user_id))
        cur.execute("INSERT OR IGNORE INTO student_profiles (user_id) VALUES (?)", (user_id,))
        cur.execute(
            "UPDATE student_profiles SET education=?, college_name=?, course=?, graduation_year=?, "
            "experience_level=?, technical_interests=?, updated_at=datetime('now','localtime') WHERE user_id=?",
            (data["education"], data["college_name"], data["course"], data["graduation_year"],
             data["experience_level"], data["technical_interests"], user_id))


def set_profile_image(user_id, filename):
    execute("UPDATE student_profiles SET profile_image=?, updated_at=datetime('now','localtime') WHERE user_id=?",
            (filename, user_id))


def get_selected_career_id(user_id):
    row = query("SELECT selected_career_id FROM users WHERE id=?", (user_id,), one=True)
    return row["selected_career_id"] if row else None


def set_selected_career(user_id, career_id):
    execute("UPDATE users SET selected_career_id=? WHERE id=?", (career_id, user_id))
