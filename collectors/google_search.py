"""Optional Google Boolean Search collectors (SerpAPI or Google Custom Search API)."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

import requests

from collectors import JobPosting

logger = logging.getLogger(__name__)


def _build_site_clause(ats_sites: list[str]) -> str:
    if not ats_sites:
        return ""
    return "(" + " OR ".join(f"site:{site}" for site in ats_sites) + ")"


def _build_queries(search_cfg: dict[str, Any]) -> list[str]:
    """Build short queries: each boolean group x a chunk of ATS sites (avoids query bloat)."""
    groups: list[str] = search_cfg.get("boolean_groups", [])
    sites: list[str] = search_cfg.get("ats_sites", [])
    chunk_size = int(search_cfg.get("ats_sites_per_query", 6)) or 6
    chunks = [sites[i : i + chunk_size] for i in range(0, len(sites), chunk_size)] or [[]]
    return [
        f"{_build_site_clause(chunk)} {group}".strip()
        for group in groups
        for chunk in chunks
    ]


def _infer_company(url: str, title: str = "") -> str:
    """Company from URL, falling back to an 'X at Company' style title."""
    company = _infer_company_from_url(url)
    if company != "Unknown Company":
        return company
    m = re.search(r"\s(?:at|@)\s+([^|\-–—]+?)\s*(?:[|\-–—].*)?$", title)
    return m.group(1).strip() if m else company


def _infer_company_from_url(url: str) -> str:
    """Best-effort company extraction from common ATS URLs."""
    host = url.split("/")[2] if url.count("/") >= 2 else ""
    if host.endswith("myworkdayjobs.com") or host.endswith("icims.com"):
        sub = host.split(".")[0]
        if sub and not sub.isdigit():
            return sub.replace("-", " ").title()
    parts = [p for p in url.split("/") if p]
    if "boards.greenhouse.io" in url and len(parts) >= 4:
        return parts[3].replace("-", " ").title()
    if "jobs.lever.co" in url and len(parts) >= 4:
        return parts[3].replace("-", " ").title()
    if "jobs.ashbyhq.com" in url and len(parts) >= 4:
        return parts[3].replace("-", " ").title()
    if "jobs.smartrecruiters.com" in url and len(parts) >= 4:
        return parts[3].replace("-", " ").title()
    return "Unknown Company"


def fetch_via_serpapi(config: dict[str, Any], timeout: int = 20) -> list[JobPosting]:
    """Run configured Boolean queries via SerpAPI (last week)."""
    api_key = os.getenv("SERPAPI_KEY", "").strip()
    if not api_key:
        return []

    search_cfg = config.get("search", {})
    jobs: list[JobPosting] = []

    max_queries = int(search_cfg.get("max_serpapi_queries_per_run", 4))
    for query in _build_queries(search_cfg)[:max_queries]:
        try:
            resp = requests.get(
                "https://serpapi.com/search.json",
                params={
                    "engine": "google",
                    "q": query,
                    "api_key": api_key,
                    "tbs": "qdr:w",
                    "num": 15,
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("organic_results", []):
                link = item.get("link", "")
                title = item.get("title", "")
                snippet = item.get("snippet", "")
                if not link or not title:
                    continue
                jobs.append(
                    JobPosting(
                        title=title,
                        company=_infer_company(link, title),
                        url=link,
                        source="serpapi_google",
                        location="See JD",
                        description=snippet,
                        posted_at=item.get("date", ""),
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("SerpAPI query failed (%s): %s", query[:60], exc)

    logger.info("SerpAPI collected %d candidate results", len(jobs))
    return jobs


def fetch_via_google_cse(config: dict[str, Any], timeout: int = 20) -> list[JobPosting]:
    """Run configured Boolean queries via Google Custom Search JSON API (last week)."""
    api_key = os.getenv("GOOGLE_CSE_KEY", "").strip()
    cx = os.getenv("GOOGLE_CSE_CX", "").strip()
    if not api_key or not cx:
        return []

    search_cfg = config.get("search", {})
    jobs: list[JobPosting] = []

    for query in _build_queries(search_cfg):
        try:
            resp = requests.get(
                "https://www.googleapis.com/customsearch/v1",
                params={
                    "key": api_key,
                    "cx": cx,
                    "q": query,
                    "dateRestrict": "w1",
                    "num": 10,
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("items", []):
                link = item.get("link", "")
                title = item.get("title", "")
                snippet = item.get("snippet", "")
                if not link or not title:
                    continue
                jobs.append(
                    JobPosting(
                        title=title,
                        company=_infer_company(link, title),
                        url=link,
                        source="google_cse",
                        location="See JD",
                        description=snippet,
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Google CSE query failed (%s): %s", query[:60], exc)

    logger.info("Google CSE collected %d candidate results", len(jobs))
    return jobs


def collect_google_jobs(config: dict[str, Any]) -> list[JobPosting]:
    """Collect from whichever Google search API keys are configured."""
    results: list[JobPosting] = []
    results.extend(fetch_via_serpapi(config))
    if not results:
        results.extend(fetch_via_google_cse(config))
    return results

