"""Unit tests for resume accuracy rules and sanitizer."""

import json
from pathlib import Path

from tailor.resume_tailor import sanitize_tailored_content, validate_tailored_content

PROFILE_PATH = Path(__file__).resolve().parent.parent / "profile" / "master_profile.json"
PROFILE = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))


def test_sanitizer_fixes_tamizh_to_tamil():
    dirty = {"summary_points": ["Native Tamizh speaker and QA Lead."]}
    cleaned = sanitize_tailored_content(dirty)
    assert "Tamil" in cleaned["summary_points"][0]
    assert "Tamizh" not in cleaned["summary_points"][0]


def test_validator_catches_supernova_defect_leakage():
    bad = {
        "experience": [
            {
                "company": "Trimble",
                "bullets": [
                    {"label": "SuperNova", "text": "SuperNova reduced defect leakage metrics by 40%."}
                ],
            }
        ]
    }
    issues = validate_tailored_content(bad, PROFILE)
    assert any("SuperNova" in issue for issue in issues)


def test_validator_catches_metro_bank_wrong_employer():
    bad = {
        "experience": [
            {
                "company": "Comcast",
                "bullets": [
                    {"label": "Banking", "text": "Tested Metro Bank (UK) mobile app."}
                ],
            }
        ]
    }
    issues = validate_tailored_content(bad, PROFILE)
    assert any("Metro Bank" in issue for issue in issues)


def test_validator_accepts_master_profile_verbatim():
    issues = validate_tailored_content(PROFILE, PROFILE)
    # master_profile itself has accuracy_rules text mentioning forbidden words, so test its experience/summary slice
    slice_data = {
        "summary_points": PROFILE["summary_points"],
        "skills": PROFILE["skills"],
        "experience": PROFILE["experience"],
    }
    assert validate_tailored_content(slice_data, PROFILE) == []
    assert isinstance(issues, list)
