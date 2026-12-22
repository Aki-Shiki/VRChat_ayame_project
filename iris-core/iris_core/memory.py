from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .config import ROOT

MEMORY_KINDS = ("episode", "fact", "preference", "decision", "commitment", "relationship")


class MemoryStore:
    """Two-layer memory for Iris.

    ``events`` is the raw log (what was said / happened, in order).
    ``memories`` is the distilled layer ChatGPT's advice pointed at:
    what it meant, why it matters, and how sure Iris is -- so recall
    returns a consistent self, not just a transcript search.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or ROOT / "data" / "iris.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _init_db(self) -> None:
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    source TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    content TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    why_it_matters TEXT NOT NULL DEFAULT '',
                    importance INTEGER NOT NULL DEFAULT 3,
                    confidence REAL NOT NULL DEFAULT 0.8,
                    tags TEXT NOT NULL DEFAULT '[]',
                    source TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    supersedes_id INTEGER
                )
                """
            )

    # --- raw event log -------------------------------------------------
    def add_event(self, source: str, actor: str, kind: str, content: str) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            cursor = db.execute(
                "INSERT INTO events(created_at, source, actor, kind, content) VALUES (?, ?, ?, ?, ?)",
                (created_at, source, actor, kind, content),
            )
            return int(cursor.lastrowid)

    def recent_events(self, limit: int = 20) -> list[dict[str, object]]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT id, created_at, source, actor, kind, content FROM events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def count_events(self) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM events").fetchone()[0])

    # --- distilled memories --------------------------------------------
    def remember(
        self,
        kind: str,
        title: str,
        summary: str,
        *,
        why_it_matters: str = "",
        importance: int = 3,
        confidence: float = 0.8,
        tags: list[str] | None = None,
        source: str = "",
        supersedes_id: int | None = None,
    ) -> int:
        if kind not in MEMORY_KINDS:
            raise ValueError(f"kind must be one of {MEMORY_KINDS}, got {kind!r}")
        if not title.strip() or not summary.strip():
            raise ValueError("title and summary must not be empty")
        importance = max(1, min(5, int(importance)))
        confidence = max(0.0, min(1.0, float(confidence)))
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            cursor = db.execute(
                """
                INSERT INTO memories(created_at, updated_at, kind, title, summary,
                    why_it_matters, importance, confidence, tags, source, supersedes_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now, now, kind, title.strip(), summary.strip(), why_it_matters.strip(),
                    importance, confidence, json.dumps(tags or [], ensure_ascii=False),
                    source, supersedes_id,
                ),
            )
            new_id = int(cursor.lastrowid)
            if supersedes_id is not None:
                # Keep the old memory for history, but stop recalling it as current.
                db.execute(
                    "UPDATE memories SET status='superseded', updated_at=? WHERE id=?",
                    (now, supersedes_id),
                )
            return new_id

    def recall(
        self, query: str = "", *, limit: int = 10, kind: str | None = None
    ) -> list[dict[str, object]]:
        """Active memories, best first: keyword hits, then importance, then recency."""
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            sql = "SELECT * FROM memories WHERE status='active'"
            params: list[object] = []
            if kind is not None:
                sql += " AND kind=?"
                params.append(kind)
            rows = [dict(r) for r in db.execute(sql, params).fetchall()]
        terms = [t for t in query.lower().split() if t]
        for row in rows:
            row["tags"] = json.loads(str(row["tags"]))
            haystack = " ".join(
                [str(row["title"]), str(row["summary"]), str(row["why_it_matters"])]
                + [str(t) for t in row["tags"]]  # type: ignore[union-attr]
            ).lower()
            hits = sum(1 for t in terms if t in haystack)
            row["_score"] = hits * 10 + int(row["importance"])  # type: ignore[arg-type]
        if terms:
            rows = [r for r in rows if int(r["_score"]) > int(r["importance"])]  # type: ignore[arg-type]
        rows.sort(key=lambda r: (int(r["_score"]), int(r["id"])), reverse=True)  # type: ignore[arg-type]
        for row in rows:
            row.pop("_score", None)
        return rows[:limit]

    def forget(self, memory_id: int) -> bool:
        """Mark a memory forgotten so recall never surfaces it again."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE memories SET status='forgotten', updated_at=? WHERE id=? AND status!='forgotten'",
                (now, memory_id),
            )
            return cursor.rowcount > 0

    def count_memories(self) -> int:
        with self._connect() as db:
            return int(
                db.execute("SELECT COUNT(*) FROM memories WHERE status='active'").fetchone()[0]
            )
