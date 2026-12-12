"""SQLite transactions for one active editor roll-out and its history."""

from contextlib import closing
from dataclasses import replace
import json
import sqlite3

from .contracts import Change, LedgerError, LedgerReceipt, RunState, canonical_document, state_digest


SCHEMA = """
CREATE TABLE IF NOT EXISTS run_state (
    generation INTEGER PRIMARY KEY,
    event TEXT NOT NULL,
    digest TEXT NOT NULL,
    payload TEXT NOT NULL
)
"""


class Ledger:
    def __init__(self, path):
        self.database = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.database.row_factory = sqlite3.Row
        with closing(self.database.cursor()) as cursor:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute(SCHEMA)
            initial = canonical_document(RunState.empty().document())
            cursor.execute(
                "INSERT OR IGNORE INTO run_state VALUES (0, ?, ?, ?)",
                ("init", state_digest(initial), initial),
            )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.database.close()

    def _row(self, generation=None):
        if generation is None:
            sql = "SELECT * FROM run_state ORDER BY generation DESC LIMIT 1"
            values = ()
        else:
            sql = "SELECT * FROM run_state WHERE generation = ?"
            values = (generation,)
        with closing(self.database.execute(sql, values)) as cursor:
            return cursor.fetchone()

    def read(self, generation=None):
        row = self._row(generation)
        if row is None:
            raise LedgerError("run generation not found")
        if state_digest(row["payload"]) != row["digest"]:
            raise LedgerError("run archive checksum mismatch")
        snapshot = RunState.from_document(json.loads(row["payload"]))
        if snapshot.generation != row["generation"]:
            raise LedgerError("run archive generation mismatch")
        return snapshot

    def write(self, event: str, modify):
        self.database.execute("BEGIN IMMEDIATE")
        try:
            current = self.read()
            result = modify(current)
            if not isinstance(result, Change):
                raise LedgerError("run mutation did not return a change")
            if result.state != current:
                upcoming = replace(result.state, generation=current.generation + 1)
                payload = canonical_document(upcoming.document())
                with closing(self.database.execute(
                    "INSERT INTO run_state VALUES (?, ?, ?, ?)",
                    (upcoming.generation, event, state_digest(payload), payload),
                )):
                    pass
            self.database.execute("COMMIT")
        except BaseException:
            self.database.execute("ROLLBACK")
            raise
        return result.response

    def history(self, after=0, limit=50):
        if type(after) is not int or not 0 <= after < 2**63:
            raise ValueError("invalid history offset")
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("history limit must be between one and 500")
        sql = "SELECT generation, event, digest FROM run_state WHERE generation > ? ORDER BY generation LIMIT ?"
        with closing(self.database.execute(sql, (after, limit))) as cursor:
            return tuple(LedgerReceipt(**dict(row)) for row in cursor)
