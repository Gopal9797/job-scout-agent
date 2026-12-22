"""SQLite persistence and deduplication for discovered jobs."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from collectors import JobPosting


class JobStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                job_hash TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                url TEXT NOT NULL,
                canonical_url TEXT NOT NULL,
                source TEXT NOT NULL,
                location TEXT DEFAULT '',
                description TEXT DEFAULT '',
                posted_at TEXT DEFAULT '',
                salary TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'new',
                score INTEGER,
                reason TEXT DEFAULT '',
                evaluation_json TEXT DEFAULT '',
                docx_path TEXT DEFAULT '',
                pdf_path TEXT DEFAULT '',
                notes_path TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def exists(self, job: JobPosting) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM jobs WHERE job_hash = ? LIMIT 1", (job.job_hash,)
        ).fetchone()
        return row is not None

    def record_job(
        self,
        job: JobPosting,
        status: str,
        score: int | None = None,
        reason: str = "",
        evaluation: dict[str, Any] | None = None,
        docx_path: str = "",
        pdf_path: str = "",
        notes_path: str = "",
    ) -> bool:
        """Insert a job if not seen before. Returns True if inserted."""
        now = datetime.now(timezone.utc).isoformat()
        cur = self._conn.execute(
            """
            INSERT OR IGNORE INTO jobs (
                job_hash, title, company, url, canonical_url, source,
                location, description, posted_at, salary, status, score,
                reason, evaluation_json, docx_path, pdf_path, notes_path,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job.job_hash,
                job.title,
                job.company,
                job.url,
                job.canonical_url,
                job.source,
                job.location,
                job.description[:15000],
                job.posted_at,
                job.salary,
                status,
                score,
                reason,
                json.dumps(evaluation or {}),
                docx_path,
                pdf_path,
                notes_path,
                now,
                now,
            ),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def update_status(
        self,
        job_hash: str,
        status: str,
        docx_path: str | None = None,
        pdf_path: str | None = None,
        notes_path: str | None = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        fields = ["status = ?", "updated_at = ?"]
        values: list[Any] = [status, now]
        if docx_path is not None:
            fields.append("docx_path = ?")
            values.append(docx_path)
        if pdf_path is not None:
            fields.append("pdf_path = ?")
            values.append(pdf_path)
        if notes_path is not None:
            fields.append("notes_path = ?")
            values.append(notes_path)
        values.append(job_hash)
        self._conn.execute(
            f"UPDATE jobs SET {', '.join(fields)} WHERE job_hash = ?", values
        )
        self._conn.commit()

    def mark_by_prefix(self, hash_prefix: str, status: str) -> list[str]:
        """Set status on jobs whose hash starts with prefix. Returns 'title @ company' of updated rows."""
        prefix = hash_prefix.strip().lower()
        if len(prefix) < 6:
            raise ValueError("Job id must be at least 6 characters.")
        rows = self._conn.execute(
            "SELECT job_hash, title, company FROM jobs WHERE job_hash LIKE ?",
            (prefix.replace("%", "").replace("_", "") + "%",),
        ).fetchall()
        for row in rows:
            self.update_status(row["job_hash"], status=status)
        return [f"{r['title']} @ {r['company']}" for r in rows]

    def close(self) -> None:
        self._conn.close()
