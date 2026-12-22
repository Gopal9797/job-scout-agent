"""Shared job schema and helper utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "gh_src",
    "lever-source",
}


def canonicalize_url(url: str) -> str:
    """Strip tracking query params and normalize URL for deduplication."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    query_items = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    cleaned = parsed._replace(
        scheme=parsed.scheme.lower() or "https",
        netloc=parsed.netloc.lower(),
        path=parsed.path.rstrip("/"),
        query=urlencode(sorted(query_items)),
        fragment="",
    )
    return urlunparse(cleaned)


def compute_job_hash(url: str, company: str, title: str) -> str:
    """Stable SHA-256 hash identifying a unique job opening."""
    canon_url = canonicalize_url(url)
    norm_company = re.sub(r"\s+", " ", (company or "").strip().lower())
    norm_title = re.sub(r"\s+", " ", (title or "").strip().lower())
    key = canon_url if canon_url else f"{norm_company}::{norm_title}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def strip_html(text: str) -> str:
    """Lightweight HTML tag stripper for public API descriptions."""
    if not text:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<li\s*>", "\n- ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


@dataclass
class JobPosting:
    """Normalized representation of a discovered job opening."""

    title: str
    company: str
    url: str
    source: str
    location: str = ""
    description: str = ""
    posted_at: str = ""
    salary: str = ""
    tags: list[str] = field(default_factory=list)

    @property
    def canonical_url(self) -> str:
        return canonicalize_url(self.url)

    @property
    def job_hash(self) -> str:
        return compute_job_hash(self.url, self.company, self.title)
