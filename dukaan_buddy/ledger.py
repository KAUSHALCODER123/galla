"""Saved entries. Money is in paise. Entries are never edited or deleted."""
import sqlite3


def connect(path="db.sqlite3"):
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS entries (
          id INTEGER PRIMARY KEY,
          type TEXT NOT NULL,
          party TEXT,
          amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
          due_text TEXT,
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TRIGGER IF NOT EXISTS no_edit BEFORE UPDATE ON entries
          BEGIN SELECT RAISE(ABORT, 'entries cannot be edited'); END;
        CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON entries
          BEGIN SELECT RAISE(ABORT, 'entries cannot be deleted'); END;
        """
    )
    return db


def save(db, draft):
    with db:
        db.execute(
            "INSERT INTO entries (type, party, amount_paise, due_text) VALUES (?, ?, ?, ?)",
            (draft["type"], draft["party_text"], draft["amount_rupees"] * 100, draft["due_text"]),
        )
