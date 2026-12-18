"""Create the SQLite .db database and load sample data.

Usage (from the project root):   python database/init_db.py
WARNING: schema.sql drops and recreates all tables.
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import Config  # noqa: E402


def main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    with open(path, encoding="utf-8") as f:
        script = f.read()

    db_dir = os.path.dirname(os.path.abspath(Config.DB_PATH))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    conn = sqlite3.connect(Config.DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(script)
    conn.commit()
    conn.close()
    print(f"SQLite database ready at '{Config.DB_PATH}'.")


if __name__ == "__main__":
    main()
