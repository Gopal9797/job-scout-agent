"""Discord webhook notifier with rich embed and DOCX/PDF attachments."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import requests

from collectors import JobPosting
from pipeline.filters import FilterResult

logger = logging.getLogger(__name__)


def _check_icon(passed: bool) -> str:
    return "✅" if passed else "⚠️"


def send_discord_alert(
    job: JobPosting,
    result: FilterResult,
    tailored: dict[str, Any],
    docx_path: Path | None = None,
    pdf_path: Path | None = None,
    attach_docx: bool = True,
    attach_pdf: bool = True,
    notes_path: Path | None = None,
    attach_notes: bool = True,
    webhook_url: str | None = None,
    timeout: int = 30,
) -> bool:
    """Post a rich Discord message with tailored resume attachments."""
    url = (webhook_url or os.getenv("DISCORD_WEBHOOK_URL", "")).strip()
    if not url:
        logger.warning("DISCORD_WEBHOOK_URL not configured; skipping alert for %s", job.title)
        return False

    checks = result.checks
    check_line = (
        f"{_check_icon(checks.get('is_qa_focused', False))} QA-Focused  |  "
        f"{_check_icon(checks.get('experience_match', False))} ~8 Yrs  |  "
        f"{_check_icon(checks.get('fully_remote', False))} Fully Remote\n"
        f"{_check_icon(checks.get('india_eligible_no_visa', False))} India / No Visa  |  "
        f"{_check_icon(checks.get('ist_hours_ok', False))} 5 AM–11 PM IST"
    )

    fields: list[dict[str, Any]] = [
        {"name": "Eligibility Checks", "value": check_line, "inline": False},
        {"name": "Match Score", "value": f"**{result.score}/100**", "inline": True},
        {"name": "Source", "value": job.source, "inline": True},
        {"name": "Location", "value": job.location or "Not specified", "inline": True},
    ]
    if result.matched_skills:
        fields.append(
            {"name": "Matched Skills", "value": ", ".join(result.matched_skills)[:1024], "inline": False}
        )
    if result.missing_skills:
        fields.append(
            {"name": "Gaps to Note", "value": ", ".join(result.missing_skills)[:1024], "inline": False}
        )
    if result.caveats:
        fields.append({"name": "Check Before Applying", "value": result.caveats[:1024], "inline": False})
    if tailored.get("cover_note"):
        fields.append({"name": "Quick Cover Note", "value": str(tailored["cover_note"])[:1024], "inline": False})

    payload = {
        "username": "Job Scout Agent",
        "content": f"🎯 **New Remote Match:** {job.title} @ **{job.company}** — open in Microsoft Edge to review & submit:",
        "embeds": [
            {
                "title": f"{job.title} — {job.company}",
                "url": job.url,
                "description": result.reason[:2000],
                "color": 0x38BDF8,
                "fields": fields,
                "footer": {
                    "text": (
                        f"Job ID: {job.job_hash[:8]} · Human-in-the-loop · No auto-apply · "
                        "Mark applied/skipped via the workflow's mark inputs"
                    )
                },
            }
        ],
    }

    opened_files: list[Any] = []
    files: dict[str, Any] = {"payload_json": (None, json.dumps(payload), "application/json")}
    try:
        idx = 0
        if attach_pdf and pdf_path and pdf_path.exists():
            fp = pdf_path.open("rb")
            opened_files.append(fp)
            files[f"files[{idx}]"] = (pdf_path.name, fp, "application/pdf")
            idx += 1
        if attach_docx and docx_path and docx_path.exists():
            fp = docx_path.open("rb")
            opened_files.append(fp)
            files[f"files[{idx}]"] = (
                docx_path.name,
                fp,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            idx += 1
        if attach_notes and notes_path and notes_path.exists():
            fp = notes_path.open("rb")
            opened_files.append(fp)
            files[f"files[{idx}]"] = (notes_path.name, fp, "text/markdown")
            idx += 1

        resp = requests.post(url, files=files, timeout=timeout)
        resp.raise_for_status()
        logger.info("Discord alert sent for %s @ %s", job.title, job.company)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to send Discord alert for %s: %s", job.title, exc)
        return False
    finally:
        for fp in opened_files:
            fp.close()


def send_discord_heartbeat(
    stats: dict[str, int],
    source: str,
    webhook_url: str | None = None,
    timeout: int = 20,
) -> bool:
    """Post a one-line run summary so you know the agent is alive even with 0 matches."""
    url = (webhook_url or os.getenv("DISCORD_WEBHOOK_URL", "")).strip()
    if not url:
        logger.warning("DISCORD_WEBHOOK_URL not configured; skipping heartbeat")
        return False

    content = (
        f"💓 **Job Scout daily run ({source})** — "
        f"collected {stats.get('collected', 0)} | new {stats.get('new', 0)} | "
        f"prefilter passed {stats.get('prefilter_passed', 0)} | "
        f"matched {stats.get('matched', 0)} | notified {stats.get('notified', 0)} | "
        f"errors {stats.get('errors', 0)}"
    )
    try:
        resp = requests.post(
            url, json={"username": "Job Scout Agent", "content": content}, timeout=timeout
        )
        resp.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to send Discord heartbeat: %s", exc)
        return False
