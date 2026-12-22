"""Generate fact-checked, job-tailored DOCX, PDF, and quick-apply notes."""

from __future__ import annotations

from datetime import datetime
import json
import logging
from pathlib import Path
import re
from typing import Any

from collectors import JobPosting

logger = logging.getLogger(__name__)


def _slugify(value: str, max_len: int = 40) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (value or "unknown").strip()).strip("_")
    return (cleaned or "unknown")[:max_len]


def validate_tailored_content(
    tailored: dict[str, Any], master_profile: dict[str, Any]
) -> list[str]:
    """Check tailored resume JSON against strict personal accuracy rules."""
    serialized = json.dumps(tailored, ensure_ascii=False)
    lower = serialized.lower()
    issues: list[str] = []

    rules = master_profile.get("accuracy_rules", {})
    for forbidden in rules.get("forbidden_spellings", ["Tamizh"]):
        if forbidden.lower() in lower:
            issues.append(f"Forbidden spelling detected: '{forbidden}' (use 'Tamil').")

    # Ensure SuperNova is never linked to defect leakage metrics
    for sentence in re.split(r"[.!?\n]", serialized):
        s_low = sentence.lower()
        if "supernova" in s_low or "super nova" in s_low:
            if "defect leakage" in s_low or "leakage metric" in s_low:
                issues.append(
                    "Accuracy rule violation: SuperNova must not be linked to defect leakage metrics."
                )
                break

    # Ensure Metro Bank (UK) stays under Maveric Systems, not another employer
    for exp in tailored.get("experience", []):
        company = str(exp.get("company", "")).lower()
        blob = json.dumps(exp, ensure_ascii=False).lower()
        if "metro bank" in blob and "maveric" not in company:
            issues.append(
                f"Accuracy rule violation: Metro Bank must be attributed under Maveric Systems, not '{exp.get('company')}'."
            )

    return issues


def sanitize_tailored_content(tailored: dict[str, Any]) -> dict[str, Any]:
    """Deterministic cleanup for common spelling drifts before rendering."""
    raw = json.dumps(tailored, ensure_ascii=False)
    raw = re.sub(r"\bTamizh\b", "Tamil", raw)
    raw = re.sub(r"\btamizh\b", "tamil", raw)
    return json.loads(raw)


def generate_tailored_data(
    job: JobPosting, master_profile: dict[str, Any], gemini_client: Any
) -> dict[str, Any]:
    """Use Gemini to tailor the master profile for a specific matched JD."""
    prompt = f"""
You are an expert ATS resume writer. Tailor the candidate's verified profile JSON for the target job opening.

STRICT ACCURACY RULES (must obey 100%):
1. Do NOT invent employers, titles, dates, degrees, certifications, tools, or metrics.
2. Always spell "Tamil" (NEVER "Tamizh").
3. Preserve verified metrics accurately: 98.5% coverage of automatable cases (DXP Playwright), 3x faster authoring, 99% reduction in QA environment breakages, 60% regression cycle reduction (Karate at Maveric), 15+ epics/PI.
4. SuperNova is a DXP conversational AI chatbot application recognized as a Top AI Innovation in Trimble's Innovation Premier League (2026). NEVER link SuperNova to defect leakage metrics.
5. Always keep Metro Bank (UK) attributed under Maveric Systems.
6. Reorder summary points, skills, and experience bullets to highlight what matches the JD most strongly.

Target Job:
- Title: {job.title}
- Company: {job.company}
- Location: {job.location}
- Description:
{job.description[:6000]}

Verified Master Profile JSON:
{json.dumps(master_profile, ensure_ascii=False)}

Return STRICT JSON with this exact shape:
{{
  "headline": "Tailored 1-line headline matching the role",
  "summary_points": ["3-4 concise bullet strings"],
  "skills": {{
    "Category Name": ["skill1", "skill2"]
  }},
  "experience": [
    {{
      "company": "Trimble",
      "title": "...",
      "dates": "...",
      "context": "...",
      "bullets": [
        {{"label": "...", "text": "..."}}
      ]
    }}
  ],
  "cover_note": "Short, natural 3-5 sentence intro note tailored to this company & role",
  "talking_points": ["3 concise talking points for the screening call"],
  "screening_answers": {{
    "Years of test automation experience": "...",
    "Why this role fits": "...",
    "Work setup & timezone": "Fully remote from India; comfortable collaborating between 5:00 AM and 11:00 PM IST."
  }}
}}
""".strip()

    tailored = gemini_client.generate_json(prompt)
    tailored = sanitize_tailored_content(tailored)
    issues = validate_tailored_content(tailored, master_profile)
    if issues:
        raise ValueError("Tailored resume failed accuracy check: " + "; ".join(issues))
    return tailored


def render_docx(
    tailored: dict[str, Any], master_profile: dict[str, Any], out_path: Path
) -> Path:
    """Render a clean, ATS-friendly DOCX resume."""
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.6)
        section.right_margin = Inches(0.6)

    navy = RGBColor(0x0F, 0x17, 0x2A)
    accent = RGBColor(0x02, 0x84, 0xC7)
    muted = RGBColor(0x47, 0x55, 0x69)

    def add_section_heading(title: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run(title.upper())
        run.bold = True
        run.font.size = Pt(10.5)
        run.font.color.rgb = navy

    # Header
    name_p = doc.add_paragraph()
    name_p.paragraph_format.space_after = Pt(1)
    name_r = name_p.add_run(master_profile["name"])
    name_r.bold = True
    name_r.font.size = Pt(18)
    name_r.font.color.rgb = navy

    hl_p = doc.add_paragraph()
    hl_p.paragraph_format.space_after = Pt(2)
    hl_r = hl_p.add_run(tailored.get("headline", master_profile["headline"]))
    hl_r.bold = True
    hl_r.font.size = Pt(10.5)
    hl_r.font.color.rgb = accent

    c = master_profile["contact"]
    contact_p = doc.add_paragraph()
    contact_p.paragraph_format.space_after = Pt(6)
    contact_line = (
        f"{c['phone']}  |  {c['email']}  |  {c['location']}  |  {c['availability']}\n"
        f"{c['linkedin']}  |  {c['github']}  |  {c['portfolio']}"
    )
    cr = contact_p.add_run(contact_line)
    cr.font.size = Pt(8.5)
    cr.font.color.rgb = muted

    # Summary
    add_section_heading("Professional Summary")
    for pt_text in tailored.get("summary_points", master_profile["summary_points"]):
        bp = doc.add_paragraph(style="List Bullet")
        bp.paragraph_format.space_after = Pt(2)
        r = bp.add_run(pt_text)
        r.font.size = Pt(9.2)

    # Skills
    add_section_heading("Core Technical Skills")
    skills_map = tailored.get("skills", master_profile["skills"])
    for cat, items in skills_map.items():
        sp = doc.add_paragraph()
        sp.paragraph_format.space_after = Pt(2)
        rc = sp.add_run(f"{cat}: ")
        rc.bold = True
        rc.font.size = Pt(9.2)
        rv = sp.add_run(", ".join(items))
        rv.font.size = Pt(9.2)

    # Experience
    add_section_heading("Work Experience")
    for exp in tailored.get("experience", master_profile["experience"]):
        hp = doc.add_paragraph()
        hp.paragraph_format.space_before = Pt(5)
        hp.paragraph_format.space_after = Pt(1)
        rt = hp.add_run(f"{exp['title']} — {exp['company']}")
        rt.bold = True
        rt.font.size = Pt(10)
        rt.font.color.rgb = navy
        rd = hp.add_run(f"   ({exp['dates']})")
        rd.font.size = Pt(9)
        rd.font.color.rgb = muted

        if exp.get("context"):
            cp = doc.add_paragraph()
            cp.paragraph_format.space_after = Pt(2)
            cr2 = cp.add_run(exp["context"])
            cr2.italic = True
            cr2.font.size = Pt(8.8)
            cr2.font.color.rgb = muted

        for b in exp.get("bullets", []):
            bp = doc.add_paragraph(style="List Bullet")
            bp.paragraph_format.space_after = Pt(1.8)
            if isinstance(b, dict):
                rl = bp.add_run(f"{b.get('label', '')}: ")
                rl.bold = True
                rl.font.size = Pt(9)
                rt2 = bp.add_run(b.get("text", ""))
                rt2.font.size = Pt(9)
            else:
                rt2 = bp.add_run(str(b))
                rt2.font.size = Pt(9)

    # Education, Certs & Languages
    add_section_heading("Education, Certifications & Languages")
    for edu in master_profile.get("education", []):
        ep = doc.add_paragraph()
        ep.paragraph_format.space_after = Pt(1.5)
        re_run = ep.add_run(f"{edu['degree']} — {edu['school']} ({edu['dates']})")
        re_run.font.size = Pt(9)
    for cert in master_profile.get("certifications", []):
        ep = doc.add_paragraph()
        ep.paragraph_format.space_after = Pt(1.5)
        rc = ep.add_run(f"Certification: {cert['name']} ({cert['validity']})")
        rc.bold = True
        rc.font.size = Pt(9)
    lp = doc.add_paragraph()
    lp.paragraph_format.space_after = Pt(1.5)
    rl2 = lp.add_run("Languages: " + ", ".join(master_profile.get("languages", [])))
    rl2.font.size = Pt(9)

    # Projects
    add_section_heading("Selected Projects & Speaking")
    for proj in master_profile.get("projects", []):
        pp = doc.add_paragraph()
        pp.paragraph_format.space_after = Pt(1.5)
        rn = pp.add_run(f"{proj['name']}: ")
        rn.bold = True
        rn.font.size = Pt(8.8)
        rs = pp.add_run(f"{proj['summary']} ({proj['url']})")
        rs.font.size = Pt(8.8)
    for spk in master_profile.get("speaking", []):
        pp = doc.add_paragraph()
        pp.paragraph_format.space_after = Pt(1.5)
        rn = pp.add_run("Guest Speaking: ")
        rn.bold = True
        rn.font.size = Pt(8.8)
        rs = pp.add_run(f"{spk['title']} — {spk['venue']} ({spk['date']})")
        rs.font.size = Pt(8.8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path


def render_pdf(
    tailored: dict[str, Any], master_profile: dict[str, Any], out_path: Path
) -> Path:
    """Render a clean, ATS-friendly PDF resume using pure-Python ReportLab."""
    from html import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
    )
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F172A")
    accent = colors.HexColor("#0284C7")
    muted = colors.HexColor("#475569")

    s_name = ParagraphStyle("Name", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=17, textColor=navy, spaceAfter=2)
    s_hl = ParagraphStyle("Headline", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9.8, textColor=accent, spaceAfter=3)
    s_contact = ParagraphStyle("Contact", parent=styles["Normal"], fontName="Helvetica", fontSize=8, textColor=muted, leading=10.5, spaceAfter=6)
    s_sec = ParagraphStyle("Section", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10, textColor=navy, spaceBefore=8, spaceAfter=3)
    s_body = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=8.6, leading=11.3, spaceAfter=2)
    s_bullet = ParagraphStyle("Bullet", parent=s_body, leftIndent=12, bulletIndent=3, spaceAfter=2)
    s_role = ParagraphStyle("Role", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9.3, textColor=navy, spaceBefore=5, spaceAfter=1)
    s_ctx = ParagraphStyle("Ctx", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=8.2, textColor=muted, leading=10.5, spaceAfter=2)

    story: list[Any] = []
    story.append(Paragraph(escape(master_profile["name"]), s_name))
    story.append(Paragraph(escape(tailored.get("headline", master_profile["headline"])), s_hl))

    c = master_profile["contact"]
    story.append(
        Paragraph(
            f"{escape(c['phone'])} | {escape(c['email'])} | {escape(c['location'])} | {escape(c['availability'])}<br/>"
            f"{escape(c['linkedin'])} | {escape(c['github'])} | {escape(c['portfolio'])}",
            s_contact,
        )
    )

    def add_section(label: str) -> None:
        story.append(Paragraph(escape(label.upper()), s_sec))
        story.append(HRFlowable(width="100%", thickness=0.6, color=accent, spaceAfter=4))

    add_section("Professional Summary")
    for pt_text in tailored.get("summary_points", master_profile["summary_points"]):
        story.append(Paragraph(f"&bull; {escape(pt_text)}", s_bullet))

    add_section("Core Technical Skills")
    skills_map = tailored.get("skills", master_profile["skills"])
    for cat, items in skills_map.items():
        story.append(Paragraph(f"<b>{escape(cat)}:</b> {escape(', '.join(items))}", s_body))

    add_section("Work Experience")
    for exp in tailored.get("experience", master_profile["experience"]):
        story.append(
            Paragraph(
                f"{escape(exp['title'])} &mdash; {escape(exp['company'])} "
                f"<font color='#475569' size='8'>({escape(exp['dates'])})</font>",
                s_role,
            )
        )
        if exp.get("context"):
            story.append(Paragraph(escape(exp["context"]), s_ctx))
        for b in exp.get("bullets", []):
            if isinstance(b, dict):
                story.append(
                    Paragraph(
                        f"&bull; <b>{escape(b.get('label', ''))}:</b> {escape(b.get('text', ''))}",
                        s_bullet,
                    )
                )
            else:
                story.append(Paragraph(f"&bull; {escape(str(b))}", s_bullet))

    add_section("Education, Certifications & Languages")
    for edu in master_profile.get("education", []):
        story.append(Paragraph(f"{escape(edu['degree'])} &mdash; {escape(edu['school'])} ({escape(edu['dates'])})", s_body))
    for cert in master_profile.get("certifications", []):
        story.append(Paragraph(f"<b>Certification:</b> {escape(cert['name'])} ({escape(cert['validity'])})", s_body))
    story.append(Paragraph(f"<b>Languages:</b> {escape(', '.join(master_profile.get('languages', [])))}", s_body))

    add_section("Selected Projects & Speaking")
    for proj in master_profile.get("projects", []):
        story.append(Paragraph(f"<b>{escape(proj['name'])}:</b> {escape(proj['summary'])} ({escape(proj['url'])})", s_body))
    for spk in master_profile.get("speaking", []):
        story.append(Paragraph(f"<b>Guest Speaking:</b> {escape(spk['title'])} &mdash; {escape(spk['venue'])} ({escape(spk['date'])})", s_body))

    story.append(Spacer(1, 2))
    doc.build(story)
    return out_path


def write_quick_apply_notes(
    job: JobPosting, tailored: dict[str, Any], out_path: Path
) -> Path:
    """Save cover note, talking points, and screening answers for fast manual apply."""
    lines = [
        f"# Quick-Apply Notes: {job.title} @ {job.company}",
        "",
        f"- **Apply Link:** {job.url}",
        f"- **Source:** {job.source}",
        f"- **Location:** {job.location}",
        "",
        "## Short Cover Note",
        tailored.get("cover_note", ""),
        "",
        "## Key Talking Points",
    ]
    for tp in tailored.get("talking_points", []):
        lines.append(f"- {tp}")
    lines.append("")
    lines.append("## Draft Screening Answers")
    for q, a in tailored.get("screening_answers", {}).items():
        lines.append(f"- **{q}:** {a}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def build_application_packet(
    job: JobPosting,
    master_profile: dict[str, Any],
    gemini_client: Any,
    output_root: str | Path,
) -> tuple[Path, Path, Path, dict[str, Any]]:
    """Tailor, validate, and render DOCX + PDF + quick-apply notes."""
    tailored = generate_tailored_data(job, master_profile, gemini_client)
    day_dir = datetime.now().strftime("%Y-%m-%d")
    folder = Path(output_root) / day_dir / f"{_slugify(job.company, 25)}_{_slugify(job.title, 30)}"
    docx_path = render_docx(tailored, master_profile, folder / "resume_tailored.docx")
    pdf_path = render_pdf(tailored, master_profile, folder / "resume_tailored.pdf")
    notes_path = write_quick_apply_notes(job, tailored, folder / "quick_apply_notes.md")
    return docx_path, pdf_path, notes_path, tailored
