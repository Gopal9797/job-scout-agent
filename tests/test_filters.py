"""Unit tests for deterministic qualification pre-filters."""

from pathlib import Path
import yaml

from collectors import JobPosting
from pipeline.filters import deterministic_prefilter

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"
CONFIG = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _job(title: str, location: str = "Remote - India", description: str = "") -> JobPosting:
    return JobPosting(
        title=title,
        company="Acme Corp",
        url="https://boards.greenhouse.io/acme/jobs/123",
        source="test",
        location=location,
        description=description,
    )


def test_accepts_india_remote_lead_sdet():
    ok, _ = deterministic_prefilter(
        _job("Lead SDET", "Remote - India", "8+ years experience in Playwright and TypeScript."),
        CONFIG,
    )
    assert ok is True


def test_accepts_work_from_anywhere_qa_lead():
    ok, _ = deterministic_prefilter(
        _job("QA Lead", "Work from Anywhere", "7-10 years experience leading automation teams."),
        CONFIG,
    )
    assert ok is True


def test_rejects_us_only_remote():
    ok, reason = deterministic_prefilter(
        _job("SDET Lead", "Remote (US Only)", "Must be authorized to work in the US."),
        CONFIG,
    )
    assert ok is False
    assert "blocked" in reason.lower()


def test_rejects_night_shift_est_hours():
    ok, reason = deterministic_prefilter(
        _job("Lead SDET", "Remote", "Requires EST core hours and 8 years experience."),
        CONFIG,
    )
    assert ok is False
    assert "timezone" in reason.lower()


def test_rejects_hybrid_role():
    ok, _ = deterministic_prefilter(
        _job("QA Lead", "Hybrid - Bengaluru", "8 years experience"),
        CONFIG,
    )
    assert ok is False


def test_rejects_devops_and_junior_roles():
    ok_devops, _ = deterministic_prefilter(_job("Senior DevOps Engineer", "Remote - India"), CONFIG)
    ok_jr, _ = deterministic_prefilter(_job("Lead SDET", "Remote - India", "2-4 years experience"), CONFIG)
    assert ok_devops is False
    assert ok_jr is False
