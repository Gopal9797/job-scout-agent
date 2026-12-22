"""Two-stage qualification filter: deterministic hard gate + Gemini evaluator."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import re
from typing import Any

from collectors import JobPosting

logger = logging.getLogger(__name__)


@dataclass
class FilterResult:
    passed: bool
    status: str  # "matched" | "needs_check" | "filtered_out"
    score: int
    reason: str
    checks: dict[str, bool] = field(default_factory=dict)
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    caveats: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "status": self.status,
            "score": self.score,
            "reason": self.reason,
            "checks": self.checks,
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "caveats": self.caveats,
        }


_EXP_RANGE_RE = re.compile(
    r"(\d{1,2})\s*(?:\+|to|-|–|—)\s*(\d{1,2})?\s*(?:years?|yrs?)",
    flags=re.IGNORECASE,
)


_EXP_MIN_RE = re.compile(
    r"(?:minimum|min\.?|at least)\s*(?:of\s*)?(\d{1,2})\s*(?:years?|yrs?)",
    flags=re.IGNORECASE,
)


def _extract_experience_hint(text: str) -> tuple[int | None, int | None]:
    """Return (min_years, max_years) from the first plausible JD experience mention."""
    m = _EXP_MIN_RE.search(text)
    if m and 0 <= int(m.group(1)) <= 20:
        return int(m.group(1)), None
    for match in _EXP_RANGE_RE.finditer(text):
        low = int(match.group(1))
        high = int(match.group(2)) if match.group(2) else None
        if 0 <= low <= 20:
            return low, high
    return None, None


def deterministic_prefilter(
    job: JobPosting, config: dict[str, Any]
) -> tuple[bool, str]:
    """Cheap rule-based gate that rejects obvious mismatches before calling Gemini."""
    search_cfg = config.get("search", {})
    elig_cfg = config.get("eligibility", {})

    title_l = (job.title or "").lower()
    loc_l = (job.location or "").lower()
    desc_l = (job.description or "").lower()
    combined = f"{title_l}\n{loc_l}\n{desc_l}"

    # 1. Must match a QA / SDET / Test Automation title keyword
    include_terms = [t.lower() for t in search_cfg.get("title_include_any", [])]
    if include_terms and not any(term in title_l for term in include_terms):
        return False, "Title does not match QA/SDET/Test Automation keywords"

    # 2. Exclude pure dev, DevOps, intern, junior titles
    exclude_terms = [t.lower() for t in search_cfg.get("exclude_titles", [])]
    for term in exclude_terms:
        if re.search(rf"\b{re.escape(term)}\b", title_l):
            return False, f"Excluded title keyword: '{term}'"

    # 3. Block explicit non-India / non-remote location clauses
    desc_patterns = {
        t.lower()
        for t in elig_cfg.get(
            "description_blocked_patterns", elig_cfg.get("blocked_location_patterns", [])
        )
    }
    for pat in elig_cfg.get("blocked_location_patterns", []):
        p = pat.lower()
        if p in loc_l:
            return False, f"Blocked location pattern in location: '{pat}'"
        # In description, reject explicit hard restrictions (config-driven)
        if p in desc_patterns and p in desc_l:
            return False, f"Blocked restriction in description: '{pat}'"

    # 3b. Reject a location that names only non-India regions (e.g. "Germany", "Remote - USA").
    # Anything global / worldwide / anywhere / unspecified is kept for the Gemini stage.
    allowed = [t.lower() for t in elig_cfg.get("allowed_locations", [])]
    regions = [t.lower() for t in elig_cfg.get("non_india_regions", [])]
    mentions_region = any(re.search(rf"\b{re.escape(r)}\b", loc_l) for r in regions)
    mentions_allowed = any(re.search(rf"\b{re.escape(a)}\b", loc_l) for a in allowed) or any(
        w in loc_l for w in ("global", "worldwide", "anywhere", "international")
    )
    if mentions_region and not mentions_allowed:
        return False, f"Location restricted to non-India region: '{job.location}'"

    # 4. Block US night-shift timezone mandates
    tz_cfg = elig_cfg.get("timezone_window_ist", {})
    for pat in tz_cfg.get("reject_patterns", []):
        if pat.lower() in combined:
            return False, f"Blocked timezone/shift requirement: '{pat}'"

    # 5. Coarse experience range sanity check
    acc_min, acc_max = elig_cfg.get("accepted_experience_range", [6, 11])
    low, high = _extract_experience_hint(f"{title_l} {desc_l}")
    if low is not None:
        if high is not None and high < acc_min:
            return False, f"Experience too junior ({low}-{high} yrs)"
        if low > acc_max + 2:
            return False, f"Experience requirement too high ({low}+ yrs)"

    return True, "Passed deterministic pre-filter"


def evaluate_with_gemini(
    job: JobPosting,
    profile: dict[str, Any],
    gemini_client: Any,
    config: dict[str, Any],
) -> FilterResult:
    """Ask Gemini to strictly evaluate all 5 mandatory criteria."""
    min_score = int(
        config.get("notifications", {}).get("discord", {}).get("min_match_score", 65)
    )
    key_skills = ", ".join(
        dict.fromkeys(sk for items in profile.get("skills", {}).values() for sk in items)
    )
    prompt = f"""
You are a strict technical recruiting filter for a **Lead SDET / QA Lead** based in **India**.

Evaluate the job posting below against ALL 5 mandatory criteria:
1. `is_qa_focused`: Primarily QA, SDET, Test Automation, or Quality Engineering leadership (NOT primarily software development, DevOps, or SRE).
2. `experience_match`: Roughly 6–11 years of experience (ideal target: ~8 years).
3. `fully_remote`: 100% fully remote (NO hybrid, NO onsite, NO relocation).
4. `india_eligible_no_visa`: Can legally work from **India** with NO US/UK/EU/Canada/Australia work authorization or residency restriction.
5. `ist_hours_ok`: Working hours fit within **5:00 AM – 11:00 PM IST** (reject US East/West business hours / night-shift mandates; APAC, India, EMEA, or async global remote is OK).

Candidate Summary:
- Headline: {profile.get('headline')}
- Key skills: {key_skills}

Job Posting:
- Title: {job.title}
- Company: {job.company}
- Location field: {job.location}
- Source: {job.source}
- Description:
{job.description[:7000]}

Return STRICT JSON with this exact shape:
{{
  "checks": {{
    "is_qa_focused": true,
    "experience_match": true,
    "fully_remote": true,
    "india_eligible_no_visa": true,
    "ist_hours_ok": true
  }},
  "score": 0,
  "reason": "1-2 concise sentences explaining the decision",
  "matched_skills": ["skill1", "skill2"],
  "missing_skills": ["skillA"],
  "caveats": "Any ambiguity to double-check during screening (e.g. timezone not stated)"
}}
""".strip()

    data = gemini_client.generate_json(prompt)
    checks = {
        k: bool(data.get("checks", {}).get(k, False))
        for k in (
            "is_qa_focused",
            "experience_match",
            "fully_remote",
            "india_eligible_no_visa",
            "ist_hours_ok",
        )
    }
    score = max(0, min(100, int(data.get("score", 0))))
    all_passed = all(checks.values()) and score >= min_score

    return FilterResult(
        passed=all_passed,
        status="matched" if all_passed else "filtered_out",
        score=score,
        reason=str(data.get("reason", "")).strip(),
        checks=checks,
        matched_skills=list(data.get("matched_skills", []))[:10],
        missing_skills=list(data.get("missing_skills", []))[:8],
        caveats=str(data.get("caveats", "")).strip(),
    )
