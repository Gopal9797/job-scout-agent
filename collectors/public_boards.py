"""Zero-key public remote job board and ATS board JSON API collectors."""

from __future__ import annotations

import logging
from typing import Any

import requests

from collectors import JobPosting, strip_html

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": "JobScoutAgent/1.0 (+personal-job-search-assistant)",
    "Accept": "application/json",
}


def fetch_remotive(timeout: int = 20) -> list[JobPosting]:
    """Fetch remote QA jobs from Remotive's public API."""
    jobs: list[JobPosting] = []
    for url in (
        "https://remotive.com/api/remote-jobs?category=qa",
        "https://remotive.com/api/remote-jobs?search=SDET",
    ):
        try:
            resp = requests.get(url, headers=_HEADERS, timeout=timeout)
            resp.raise_for_status()
            for item in resp.json().get("jobs", []):
                jobs.append(
                    JobPosting(
                        title=item.get("title", ""),
                        company=item.get("company_name", ""),
                        url=item.get("url", ""),
                        source="remotive",
                        location=item.get("candidate_required_location", ""),
                        description=strip_html(item.get("description", "")),
                        posted_at=item.get("publication_date", ""),
                        salary=item.get("salary", "") or "",
                        tags=item.get("tags", []) or [],
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Remotive fetch failed (%s): %s", url, exc)
    return jobs


def fetch_arbeitnow(timeout: int = 20) -> list[JobPosting]:
    """Fetch public remote job listings from Arbeitnow API."""
    jobs: list[JobPosting] = []
    try:
        resp = requests.get(
            "https://www.arbeitnow.com/api/job-board-api",
            headers=_HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        for item in resp.json().get("data", []):
            if not item.get("remote", False):
                continue
            jobs.append(
                JobPosting(
                    title=item.get("title", ""),
                    company=item.get("company_name", ""),
                    url=item.get("url", ""),
                    source="arbeitnow",
                    location=item.get("location", "Remote"),
                    description=strip_html(item.get("description", "")),
                    posted_at=str(item.get("created_at", "")),
                    tags=item.get("tags", []) or [],
                )
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Arbeitnow fetch failed: %s", exc)
    return jobs


def fetch_remoteok(timeout: int = 20) -> list[JobPosting]:
    """Fetch public remote listings from RemoteOK JSON API."""
    jobs: list[JobPosting] = []
    try:
        resp = requests.get(
            "https://remoteok.com/api",
            headers=_HEADERS,
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
        for item in payload:
            if not isinstance(item, dict) or not item.get("position"):
                continue
            jobs.append(
                JobPosting(
                    title=item.get("position", ""),
                    company=item.get("company", ""),
                    url=item.get("url", ""),
                    source="remoteok",
                    location=item.get("location", "") or "Remote",
                    description=strip_html(item.get("description", "")),
                    posted_at=item.get("date", ""),
                    salary=(
                        f"{item.get('salary_min')}–{item.get('salary_max')}"
                        if item.get("salary_min") and item.get("salary_max")
                        else ""
                    ),
                    tags=item.get("tags", []) or [],
                )
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("RemoteOK fetch failed: %s", exc)
    return jobs


def fetch_greenhouse_boards(tokens: list[str], timeout: int = 20) -> list[JobPosting]:
    jobs: list[JobPosting] = []
    for token in tokens:
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
        try:
            resp = requests.get(url, headers=_HEADERS, timeout=timeout)
            resp.raise_for_status()
            for item in resp.json().get("jobs", []):
                loc = (item.get("location") or {}).get("name", "")
                jobs.append(
                    JobPosting(
                        title=item.get("title", ""),
                        company=token.replace("-", " ").title(),
                        url=item.get("absolute_url", ""),
                        source=f"greenhouse:{token}",
                        location=loc,
                        description=strip_html(item.get("content", "")),
                        posted_at=item.get("updated_at", ""),
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Greenhouse board '%s' failed: %s", token, exc)
    return jobs


def fetch_lever_boards(tokens: list[str], timeout: int = 20) -> list[JobPosting]:
    jobs: list[JobPosting] = []
    for token in tokens:
        url = f"https://api.lever.co/v0/postings/{token}?mode=json"
        try:
            resp = requests.get(url, headers=_HEADERS, timeout=timeout)
            resp.raise_for_status()
            for item in resp.json():
                cats = item.get("categories") or {}
                jobs.append(
                    JobPosting(
                        title=item.get("text", ""),
                        company=token.replace("-", " ").title(),
                        url=item.get("hostedUrl", ""),
                        source=f"lever:{token}",
                        location=cats.get("location", ""),
                        description=strip_html(item.get("descriptionPlain", "") or item.get("description", "")),
                        posted_at=str(item.get("createdAt", "")),
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Lever board '%s' failed: %s", token, exc)
    return jobs


def fetch_ashby_boards(tokens: list[str], timeout: int = 20) -> list[JobPosting]:
    jobs: list[JobPosting] = []
    for token in tokens:
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
        try:
            resp = requests.get(url, headers=_HEADERS, timeout=timeout)
            resp.raise_for_status()
            for item in resp.json().get("jobs", []):
                jobs.append(
                    JobPosting(
                        title=item.get("title", ""),
                        company=token.replace("-", " ").title(),
                        url=item.get("jobUrl", ""),
                        source=f"ashby:{token}",
                        location=item.get("location", ""),
                        description=strip_html(item.get("descriptionPlain", "") or item.get("descriptionHtml", "")),
                        posted_at=item.get("publishedAt", ""),
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Ashby board '%s' failed: %s", token, exc)
    return jobs


def collect_public_jobs(config: dict[str, Any]) -> list[JobPosting]:
    """Collect from all enabled zero-key public feeds and configured ATS boards."""
    search_cfg = config.get("search", {})
    feeds = search_cfg.get("public_feeds", {})
    boards = search_cfg.get("company_boards", {})

    jobs: list[JobPosting] = []
    if feeds.get("remotive", True):
        jobs.extend(fetch_remotive())
    if feeds.get("arbeitnow", True):
        jobs.extend(fetch_arbeitnow())
    if feeds.get("remoteok", True):
        jobs.extend(fetch_remoteok())

    jobs.extend(fetch_greenhouse_boards(boards.get("greenhouse", [])))
    jobs.extend(fetch_lever_boards(boards.get("lever", [])))
    jobs.extend(fetch_ashby_boards(boards.get("ashby", [])))

    logger.info("Public boards collected %d total raw listings", len(jobs))
    return jobs
