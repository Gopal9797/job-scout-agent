"""Unit tests for URL canonicalization and SQLite deduplication."""

from pathlib import Path

from collectors import JobPosting, canonicalize_url
from pipeline.storage import JobStore


def test_canonicalize_strips_tracking_params():
    u1 = "https://boards.greenhouse.io/acme/jobs/42?utm_source=google&gh_src=abc"
    u2 = "https://boards.greenhouse.io/acme/jobs/42/"
    assert canonicalize_url(u1) == canonicalize_url(u2)


def test_storage_deduplicates_by_canonical_url(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.db")
    try:
        j1 = JobPosting(
            title="Lead SDET",
            company="Acme",
            url="https://jobs.lever.co/acme/123?utm_source=linkedin",
            source="serpapi_google",
        )
        j2 = JobPosting(
            title="Lead SDET",
            company="Acme",
            url="https://jobs.lever.co/acme/123",
            source="remotive",
        )
        assert store.record_job(j1, status="matched", score=88) is True
        assert store.exists(j2) is True
        assert store.record_job(j2, status="matched", score=88) is False
    finally:
        store.close()
