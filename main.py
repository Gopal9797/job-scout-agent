"""Main CLI entry point for Job Scout Agent."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import yaml

from collectors.google_search import collect_google_jobs
from collectors.public_boards import collect_public_jobs
from notify.discord_notifier import send_discord_alert, send_discord_heartbeat
from pipeline.filters import deterministic_prefilter, evaluate_with_gemini
from pipeline.gemini_client import GeminiClient
from pipeline.storage import JobStore
from tailor.resume_tailor import build_application_packet

BASE_DIR = Path(__file__).resolve().parent


def setup_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    file_handler = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(formatter)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    root.addHandler(file_handler)
    root.addHandler(stream_handler)


def load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fp:
        return yaml.safe_load(fp)


def load_profile(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fp:
        return json.load(fp)


def run_once(
    config: dict[str, Any],
    dry_run: bool = False,
    source: str = "all",
    heartbeat: bool = False,
) -> dict[str, int]:
    paths = config.get("paths", {})
    profile = load_profile(BASE_DIR / paths.get("master_profile", "profile/master_profile.json"))
    store = JobStore(BASE_DIR / paths.get("db", "data/jobs.db"))
    output_dir = BASE_DIR / paths.get("output_dir", "output")
    logger = logging.getLogger("main")

    stats = {
        "collected": 0,
        "new": 0,
        "prefilter_passed": 0,
        "matched": 0,
        "notified": 0,
        "errors": 0,
    }

    prefilter_reasons: Counter[str] = Counter()
    gemini: GeminiClient | None = None
    if not dry_run:
        llm_cfg = config.get("llm", {})
        gemini = GeminiClient(
            model=llm_cfg.get("model"),
            temperature=float(llm_cfg.get("temperature", 0.2)),
        )

    try:
        raw_jobs = []
        if source in ("all", "public"):
            raw_jobs.extend(collect_public_jobs(config))
        if source in ("all", "google"):
            raw_jobs.extend(collect_google_jobs(config))
        stats["collected"] = len(raw_jobs)

        seen_in_run: set[str] = set()
        for job in raw_jobs:
            if not job.url or not job.title:
                continue
            if job.job_hash in seen_in_run or store.exists(job):
                continue
            seen_in_run.add(job.job_hash)
            stats["new"] += 1

            ok, reason = deterministic_prefilter(job, config)
            if not ok:
                store.record_job(job, status="filtered_out", reason=reason)
                logger.info("Prefilter rejected: %s @ %s — %s", job.title, job.company, reason)
                prefilter_reasons[reason.split(":")[0].split("(")[0].strip()] += 1
                continue

            stats["prefilter_passed"] += 1
            if dry_run:
                logger.info("[DRY-RUN] Prefilter PASS: %s @ %s | %s | %s", job.title, job.company, job.location, job.url)
                continue

            assert gemini is not None
            try:
                result = evaluate_with_gemini(job, profile, gemini, config)
                if not result.passed:
                    store.record_job(
                        job,
                        status="filtered_out",
                        score=result.score,
                        reason=result.reason,
                        evaluation=result.to_dict(),
                    )
                    logger.info("Rejected (%d): %s @ %s — %s", result.score, job.title, job.company, result.reason)
                    continue

                stats["matched"] += 1
                docx_path, pdf_path, notes_path, tailored = build_application_packet(
                    job, profile, gemini, output_dir
                )
                store.record_job(
                    job,
                    status="matched",
                    score=result.score,
                    reason=result.reason,
                    evaluation=result.to_dict(),
                    docx_path=str(docx_path),
                    pdf_path=str(pdf_path),
                    notes_path=str(notes_path),
                )

                discord_cfg = config.get("notifications", {}).get("discord", {})
                if discord_cfg.get("enabled", True):
                    sent = send_discord_alert(
                        job=job,
                        result=result,
                        tailored=tailored,
                        docx_path=docx_path,
                        pdf_path=pdf_path,
                        attach_docx=bool(discord_cfg.get("attach_docx", True)),
                        attach_pdf=bool(discord_cfg.get("attach_pdf", True)),
                        notes_path=notes_path,
                        attach_notes=bool(discord_cfg.get("attach_notes", True)),
                    )
                    if sent:
                        stats["notified"] += 1
                        store.update_status(job.job_hash, status="notified")
            except Exception as exc:  # noqa: BLE001
                stats["errors"] += 1
                logger.exception("Error processing %s @ %s: %s", job.title, job.company, exc)
    finally:
        store.close()

    if prefilter_reasons:
        logger.info("Prefilter rejections by reason: %s", dict(prefilter_reasons.most_common()))
    logger.info("Run summary: %s", stats)
    if heartbeat and not dry_run:
        send_discord_heartbeat(stats, source)
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Remote Lead SDET Job Scout Agent")
    parser.add_argument("--once", action="store_true", help="Run a single discovery cycle")
    parser.add_argument("--dry-run", action="store_true", help="Collect and run deterministic filter only")
    parser.add_argument(
        "--source",
        choices=["all", "public", "google"],
        default="all",
        help="Job source group to scan (default: all)",
    )
    parser.add_argument(
        "--heartbeat",
        action="store_true",
        help="Post a one-line run summary to Discord even when nothing matches",
    )
    parser.add_argument("--config", default=str(BASE_DIR / "config.yaml"), help="Path to config.yaml")
    parser.add_argument("--mark", metavar="JOB_ID", help="Mark a job (id shown in Discord footer) and exit")
    parser.add_argument(
        "--status",
        choices=["applied", "skipped", "interview", "rejected"],
        default="applied",
        help="Status to set with --mark (default: applied)",
    )
    args = parser.parse_args()

    load_dotenv(BASE_DIR / ".env")
    config = load_config(Path(args.config))
    if args.mark:
        db = BASE_DIR / config.get("paths", {}).get("db", "data/jobs.db")
        store = JobStore(db)
        try:
            updated = store.mark_by_prefix(args.mark, args.status)
        finally:
            store.close()
        print(f"Marked {len(updated)} job(s) as {args.status}: {updated}")
        raise SystemExit(0 if updated else 1)
    setup_logging(BASE_DIR / config.get("paths", {}).get("log_file", "logs/agent.log"))
    run_once(config, dry_run=args.dry_run, source=args.source, heartbeat=args.heartbeat)


if __name__ == "__main__":
    main()
