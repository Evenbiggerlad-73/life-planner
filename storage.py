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
CREATE TABLE IF NOT EXISTS savings_goals (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    target INTEGER NOT NULL,   -- all amounts are in cents
    starting INTEGER NOT NULL,
    target_date TEXT NOT NULL, -- empty if there isn't one
    started TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS savings_entries (
    id INTEGER PRIMARY KEY,
    goal_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    amount INTEGER NOT NULL,   -- negative when money is taken out
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS deposits (
    id INTEGER PRIMARY KEY,    -- one amount split across several goals
    day TEXT NOT NULL,
    amount INTEGER NOT NULL,
    unassigned INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    due TEXT NOT NULL,
    estimate INTEGER NOT NULL,        -- minutes
    spent INTEGER NOT NULL DEFAULT 0, -- minutes
    done INTEGER NOT NULL DEFAULT 0,
    finished TEXT NOT NULL DEFAULT '' -- the day it was marked done
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    day TEXT NOT NULL,
    start TEXT NOT NULL,              -- like 18:30, or empty for no set time
    finish TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    credits TEXT NOT NULL,            -- numbers kept as text stay exact
    target TEXT NOT NULL DEFAULT '',  -- empty if there isn't one
    cutoffs TEXT NOT NULL DEFAULT ''  -- one "letter percent" per line
);
CREATE TABLE IF NOT EXISTS course_items (
    id INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    weight TEXT NOT NULL,
    mark TEXT NOT NULL DEFAULT ''     -- empty until it's marked
);
CREATE TABLE IF NOT EXISTS calendar_events (
    name TEXT NOT NULL,               -- copied from Google and replaced
    day TEXT NOT NULL,                -- on every refresh
    start TEXT NOT NULL,
    finish TEXT NOT NULL,
    busy INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


# Columns added after the first version: (table, column, what it holds).
# They're added to files made earlier, which keeps everything already saved.
NEW_COLUMNS = (
    ("savings_goals", "share", "TEXT NOT NULL DEFAULT '0'"),  # percent of new money
    ("savings_entries", "deposit_id", "INTEGER"),  # empty unless part of a split
)


def add_new_columns(db):
    for table, column, kind in NEW_COLUMNS:
        existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")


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
            add_new_columns(db)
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

    # Savings goals
    def goals(self):
        return self._all("SELECT * FROM savings_goals ORDER BY id")

    def goal(self, id):
        return self._one("SELECT * FROM savings_goals WHERE id = ?", id)

    def add_goal(self, name, target, starting, target_date, started, share="0"):
        self._change(
            "INSERT INTO savings_goals (name, target, starting, target_date, started, share)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            name, target, starting, target_date, started, share,
        )

    def save_shares(self, shares):
        with self.connect() as db:
            db.executemany(
                "UPDATE savings_goals SET share = ? WHERE id = ?",
                [(share, id) for id, share in shares.items()],
            )

    def update_goal(self, id, name, target, starting, target_date):
        self._change(
            "UPDATE savings_goals SET name = ?, target = ?, starting = ?, target_date = ?"
            " WHERE id = ?",
            name, target, starting, target_date, id,
        )

    def delete_goal(self, id):
        with self.connect() as db:  # both are removed, or neither is
            db.execute("DELETE FROM savings_entries WHERE goal_id = ?", (id,))
            db.execute("DELETE FROM savings_goals WHERE id = ?", (id,))

    def entries(self, goal_id):
        return self._all(
            "SELECT * FROM savings_entries WHERE goal_id = ? ORDER BY day DESC, id DESC", goal_id
        )

    def add_entry(self, goal_id, day, amount, note):
        self._change(
            "INSERT INTO savings_entries (goal_id, day, amount, note) VALUES (?, ?, ?, ?)",
            goal_id, day, amount, note,
        )

    def add_deposit(self, day, amount, unassigned, note, parts):
        """Save one amount and its split. parts is {goal id: cents}."""
        with self.connect() as db:  # all of it is saved, or none of it
            id = db.execute(
                "INSERT INTO deposits (day, amount, unassigned, note) VALUES (?, ?, ?, ?)",
                (day, amount, unassigned, note),
            ).lastrowid
            db.executemany(
                "INSERT INTO savings_entries (goal_id, day, amount, note, deposit_id)"
                " VALUES (?, ?, ?, ?, ?)",
                [(goal_id, day, cents, note, id) for goal_id, cents in parts.items()],
            )

    def deposits(self):
        found = self._all("SELECT * FROM deposits ORDER BY id DESC LIMIT 10")
        for deposit in found:
            deposit["parts"] = self._all(
                "SELECT g.name, e.amount FROM savings_entries e"
                " JOIN savings_goals g ON g.id = e.goal_id WHERE e.deposit_id = ? ORDER BY e.id",
                deposit["id"],
            )
        return found

    def delete_deposit(self, id):
        with self.connect() as db:
            db.execute("DELETE FROM savings_entries WHERE deposit_id = ?", (id,))
            db.execute("DELETE FROM deposits WHERE id = ?", (id,))

    def delete_entry(self, goal_id, id):
        self._change(
            "DELETE FROM savings_entries WHERE goal_id = ? AND id = ? AND deposit_id IS NULL",
            goal_id, id,
        )

    # Tasks
    def tasks(self):
        return self._all("SELECT * FROM tasks WHERE done = 0 ORDER BY due, id")

    def finished_tasks(self):
        return self._all("SELECT * FROM tasks WHERE done = 1 ORDER BY finished DESC, id DESC")

    def task(self, id):
        return self._one("SELECT * FROM tasks WHERE id = ?", id)

    def add_task(self, name, kind, due, estimate):
        self._change(
            "INSERT INTO tasks (name, kind, due, estimate) VALUES (?, ?, ?, ?)",
            name, kind, due, estimate,
        )

    def update_task(self, id, name, kind, due, estimate, spent, done, finished):
        self._change(
            "UPDATE tasks SET name = ?, kind = ?, due = ?, estimate = ?, spent = ?, done = ?,"
            " finished = ? WHERE id = ?",
            name, kind, due, estimate, spent, int(done), finished, id,
        )

    def delete_task(self, id):
        self._change("DELETE FROM tasks WHERE id = ?", id)

    # Events
    def events_from(self, day):
        return self._all("SELECT * FROM events WHERE day >= ? ORDER BY day, start, id", day)

    def event(self, id):
        return self._one("SELECT * FROM events WHERE id = ?", id)

    def add_event(self, name, day, start, finish):
        self._change(
            "INSERT INTO events (name, day, start, finish) VALUES (?, ?, ?, ?)",
            name, day, start, finish,
        )

    def update_event(self, id, name, day, start, finish):
        self._change(
            "UPDATE events SET name = ?, day = ?, start = ?, finish = ? WHERE id = ?",
            name, day, start, finish, id,
        )

    def delete_event(self, id):
        self._change("DELETE FROM events WHERE id = ?", id)

    # Settings
    def settings(self):
        return {row["name"]: row["value"] for row in self._all("SELECT * FROM settings")}

    def save_settings(self, values):
        with self.connect() as db:
            db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)", values.items())

    # This term's courses
    def term_courses(self):
        return self._all("SELECT * FROM courses ORDER BY id")

    def term_course(self, id):
        return self._one("SELECT * FROM courses WHERE id = ?", id)

    def add_term_course(self, name, credits, target, cutoffs, items=()):
        """Save a course with its (name, weight) items and return its id."""
        with self.connect() as db:
            id = db.execute(
                "INSERT INTO courses (name, credits, target, cutoffs) VALUES (?, ?, ?, ?)",
                (name, credits, target, cutoffs),
            ).lastrowid
            db.executemany(
                "INSERT INTO course_items (course_id, name, weight) VALUES (?, ?, ?)",
                [(id, item, weight) for item, weight in items],
            )
            return id

    def update_term_course(self, id, name, credits, target, cutoffs):
        self._change(
            "UPDATE courses SET name = ?, credits = ?, target = ?, cutoffs = ? WHERE id = ?",
            name, credits, target, cutoffs, id,
        )

    def delete_term_course(self, id):
        with self.connect() as db:  # both are removed, or neither is
            db.execute("DELETE FROM course_items WHERE course_id = ?", (id,))
            db.execute("DELETE FROM courses WHERE id = ?", (id,))

    def items(self, course_id):
        return self._all("SELECT * FROM course_items WHERE course_id = ? ORDER BY id", course_id)

    def item(self, course_id, id):
        return self._one(
            "SELECT * FROM course_items WHERE course_id = ? AND id = ?", course_id, id
        )

    def add_item(self, course_id, name, weight, mark):
        self._change(
            "INSERT INTO course_items (course_id, name, weight, mark) VALUES (?, ?, ?, ?)",
            course_id, name, weight, mark,
        )

    def update_item(self, course_id, id, name, weight, mark):
        self._change(
            "UPDATE course_items SET name = ?, weight = ?, mark = ? WHERE course_id = ? AND id = ?",
            name, weight, mark, course_id, id,
        )

    def delete_item(self, course_id, id):
        self._change("DELETE FROM course_items WHERE course_id = ? AND id = ?", course_id, id)

    # Google Calendar
    def calendar_events_from(self, day):
        return self._all("SELECT * FROM calendar_events WHERE day >= ? ORDER BY day, start", day)

    def replace_calendar_events(self, events):
        with self.connect() as db:  # the old copy stays if anything goes wrong
            db.execute("DELETE FROM calendar_events")
            db.executemany(
                "INSERT INTO calendar_events VALUES (:name, :day, :start, :finish, :busy)", events
            )
