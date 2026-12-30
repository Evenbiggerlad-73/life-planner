"""Saves and loads your data. Everything lives in one file: data/tracker.db

The ? marks in the SQL are filled in by SQLite itself, so whatever you type
is always treated as plain text and never as a command.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

STATUSES = ("Not started", "In progress", "Done")

TABLES = """
CREATE TABLE IF NOT EXISTS transfer_courses (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Not started'
);
CREATE TABLE IF NOT EXISTS deadlines (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    due TEXT NOT NULL,              -- year-month-day, so sorting works
    done INTEGER NOT NULL DEFAULT 0 -- 0 = no, 1 = yes
);
"""


class Storage:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        """Open the file, save changes if all went well, and always close it."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            db.executescript(TABLES)
            with db:
                yield db
        finally:
            db.close()

    def _all(self, sql, *values):
        with self.connect() as db:
            return [dict(row) for row in db.execute(sql, values)]

    def _one(self, sql, *values):
        rows = self._all(sql, *values)
        return rows[0] if rows else None

    def _change(self, sql, *values):
        with self.connect() as db:
            db.execute(sql, values)

    # Transfer courses
    def courses(self):
        return self._all("SELECT * FROM transfer_courses ORDER BY id")

    def course(self, id):
        return self._one("SELECT * FROM transfer_courses WHERE id = ?", id)

    def add_course(self, name, note, status):
        self._change(
            "INSERT INTO transfer_courses (name, note, status) VALUES (?, ?, ?)",
            name, note, status,
        )

    def update_course(self, id, name, note, status):
        self._change(
            "UPDATE transfer_courses SET name = ?, note = ?, status = ? WHERE id = ?",
            name, note, status, id,
        )

    def delete_course(self, id):
        self._change("DELETE FROM transfer_courses WHERE id = ?", id)

    # Deadlines
    def deadlines(self):
        return self._all("SELECT * FROM deadlines ORDER BY done, due, id")

    def deadline(self, id):
        return self._one("SELECT * FROM deadlines WHERE id = ?", id)

    def add_deadline(self, name, due):
        self._change("INSERT INTO deadlines (name, due) VALUES (?, ?)", name, due)

    def update_deadline(self, id, name, due, done):
        self._change(
            "UPDATE deadlines SET name = ?, due = ?, done = ? WHERE id = ?",
            name, due, int(done), id,
        )

    def delete_deadline(self, id):
        self._change("DELETE FROM deadlines WHERE id = ?", id)
