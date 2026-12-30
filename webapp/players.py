import json
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    portfolio_sub TEXT PRIMARY KEY,
    progress TEXT NOT NULL,
    saved_at REAL NOT NULL
);
"""


class Players:
    """Range progress kept for each portfolio account, so it follows the player to other browsers."""

    def __init__(self, path: str):
        self.path = path
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def merge(
        self, sub: str, range_state: dict | None, saved_at: float, destroyed: int = 0
    ) -> tuple[dict | None, int, float]:
        """Adds destroyed to the account's count and keeps whichever range is newer, the account's or the one
        given. Returns the range, count and stamp the account now holds."""
        with self._db() as db:
            # Takes the write lock before reading, so two requests cannot both add to the same old count.
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT progress, saved_at FROM players WHERE portfolio_sub = ?", (sub,)).fetchone()
            if row:
                stored = json.loads(row[0])
                destroyed += stored.get("destroyed") or 0
                if row[1] > saved_at:
                    range_state, saved_at = stored.get("range"), row[1]
            db.execute(
                """INSERT INTO players (portfolio_sub, progress, saved_at) VALUES (?, ?, ?)
                   ON CONFLICT (portfolio_sub) DO UPDATE SET progress = excluded.progress, saved_at = excluded.saved_at""",
                (sub, json.dumps({"range": range_state, "destroyed": destroyed}), saved_at),
            )
        return range_state, destroyed, saved_at
