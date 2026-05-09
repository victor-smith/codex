"""SQLite persistence for notes and journal entries."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Note:
    id: int
    title: str
    content: str
    entry_type: str
    tags: str
    created_at: str
    updated_at: str


SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('note', 'journal')) DEFAULT 'note',
    tags TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_type ON notes(entry_type);
CREATE INDEX IF NOT EXISTS idx_notes_updated_at ON notes(updated_at DESC);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(title, content, tags, content='notes', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN
    INSERT INTO notes_fts(rowid, title, content, tags) VALUES (new.id, new.title, new.content, new.tags);
END;
CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, content, tags) VALUES('delete', old.id, old.title, old.content, old.tags);
END;
CREATE TRIGGER IF NOT EXISTS notes_au AFTER UPDATE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, content, tags) VALUES('delete', old.id, old.title, old.content, old.tags);
    INSERT INTO notes_fts(rowid, title, content, tags) VALUES (new.id, new.title, new.content, new.tags);
END;
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class NotesRepository:
    """Repository object that owns all database operations."""

    def __init__(self, db_path: str | Path = "data/notes.sqlite3") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def create(self, title: str, content: str, entry_type: str = "note", tags: str = "") -> int:
        self._validate(entry_type, title, content)
        now = utc_now()
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO notes(title, content, entry_type, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (title.strip(), content, entry_type, tags.strip(), now, now),
            )
            return int(cursor.lastrowid)

    def update(self, note_id: int, title: str, content: str, entry_type: str, tags: str) -> None:
        self._validate(entry_type, title, content)
        with self.connect() as conn:
            cursor = conn.execute(
                """
                UPDATE notes
                SET title = ?, content = ?, entry_type = ?, tags = ?, updated_at = ?
                WHERE id = ?
                """,
                (title.strip(), content, entry_type, tags.strip(), utc_now(), note_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"note {note_id} not found")

    def delete(self, note_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    def get(self, note_id: int) -> Note | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        return self._to_note(row) if row else None

    def search(self, query: str = "", entry_type: str = "all", limit: int = 100) -> list[Note]:
        params: list[object] = []
        where: list[str] = []
        if entry_type in {"note", "journal"}:
            where.append("n.entry_type = ?")
            params.append(entry_type)
        if query.strip():
            terms = [term for term in query.split() if term.strip()]
            like_clause = " OR ".join("(n.title LIKE ? OR n.content LIKE ? OR n.tags LIKE ?)" for _ in terms)
            where.append(f"(n.id IN (SELECT rowid FROM notes_fts WHERE notes_fts MATCH ?) OR {like_clause})")
            params.append(self._fts_query(query))
            for term in terms:
                like_term = f"%{term}%"
                params.extend([like_term, like_term, like_term])
        clause = " WHERE " + " AND ".join(where) if where else ""
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT n.* FROM notes n{clause} ORDER BY n.updated_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [self._to_note(row) for row in rows]

    def stats(self) -> dict[str, int]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT entry_type, COUNT(*) AS total FROM notes GROUP BY entry_type"
            ).fetchall()
        stats = {"note": 0, "journal": 0}
        stats.update({row["entry_type"]: int(row["total"]) for row in rows})
        stats["all"] = stats["note"] + stats["journal"]
        return stats

    @staticmethod
    def _fts_query(query: str) -> str:
        terms = [term.replace('"', ' ') for term in query.split() if term.strip()]
        return " OR ".join(f'"{term}"' for term in terms) or '""'

    @staticmethod
    def _validate(entry_type: str, title: str, content: str) -> None:
        if entry_type not in {"note", "journal"}:
            raise ValueError("entry_type must be note or journal")
        if not title.strip():
            raise ValueError("title is required")
        if not content.strip():
            raise ValueError("content is required")

    @staticmethod
    def _to_note(row: sqlite3.Row) -> Note:
        return Note(
            id=int(row["id"]),
            title=str(row["title"]),
            content=str(row["content"]),
            entry_type=str(row["entry_type"]),
            tags=str(row["tags"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )
