"""Persist accepted events to a local SQLite database."""
import sqlite3
from contextlib import closing
from pathlib import Path

from calendar_model import Event

class Calendar:
    def __init__(self, database):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL, start TEXT NOT NULL,
                end TEXT NOT NULL, location TEXT NOT NULL, UNIQUE(title,start,end,location))""")

    def connect(self):
        return sqlite3.connect(self.database)

    def add(self, event):
        with closing(self.connect()) as conn, conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO events (title,start,end,location) VALUES (?,?,?,?)",
                (event.title,event.start,event.end,event.location))
            return cursor.rowcount == 1

    def list(self):
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT title,start,end,location FROM events ORDER BY start,id")
            return [Event(*row) for row in rows]
