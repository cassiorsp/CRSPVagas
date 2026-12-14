import logging
from pathlib import Path
from typing import Any
from fpdf import FPDF
from fpdf.enums import XPos, YPos

logger = logging.getLogger("crspvagas.resume_tailor")


def _safe_text(text: str) -> str:
    # fpdf2 core fonts (Helvetica) use latin-1; replace unsupported chars safely
    return (text or "").encode("latin-1", "replace").decode("latin-1")


def _write_line(pdf: FPDF, height: float, text: str) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.cell(pdf.epw, height, _safe_text(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _write_block(pdf: FPDF, height: float, text: str) -> None:
    cleaned = _safe_text(text).strip()
    if not cleaned:
        return
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, height, cleaned, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def generate_tailored_resume_pdf(
    job_id: int,
    profile: dict[str, Any],
    triage: dict[str, Any],
    output_dir: Path,
) -> Path:
    """
    Gera um currículo PDF adaptado à vaga específica usando os dados reais de profile_data.json
    e o resumo/skills destacados pelo Ollama.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"tailored_job_{job_id}.pdf"

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    # Header
    pdf.set_font("Helvetica", "B", 16)
    _write_line(pdf, 8, profile.get("full_name", ""))

    headline = triage.get("tailored_headline") or profile.get("headline", "")
    pdf.set_font("Helvetica", "B", 11)
    _write_block(pdf, 6, headline)

    contact = (
        f"{profile.get('city', '')} - {profile.get('state', '')}, {profile.get('country', '')} | "
        f"{profile.get('phone', '')} | {profile.get('email', '')}"
    )
    pdf.set_font("Helvetica", "", 9)
    _write_block(pdf, 5, contact)
    _write_block(
        pdf,
        5,
        f"LinkedIn: {profile.get('linkedin_url', '')} | GitHub: {profile.get('github_url', '')}",
    )
    pdf.ln(4)

    # Resumo
    pdf.set_font("Helvetica", "B", 11)
    _write_line(pdf, 6, "Professional Summary")
    pdf.set_font("Helvetica", "", 9.5)
    summary = triage.get("tailored_summary") or profile.get("summary_pt", "")
    _write_block(pdf, 5, summary)
    pdf.ln(3)

    # Skills destacadas para a vaga + IA/Antigravity/Claude
    tailored_skills = triage.get("tailored_skills") or []
    ai_skills = profile.get("ai_and_agentic_skills") or []
    if tailored_skills or ai_skills:
        pdf.set_font("Helvetica", "B", 11)
        _write_line(pdf, 6, "Core Skills & AI Engineering")
        pdf.set_font("Helvetica", "", 9.5)
        if tailored_skills:
            _write_block(pdf, 5, "Focus for Role: " + ", ".join(map(str, tailored_skills)))
        if ai_skills:
            _write_block(pdf, 5, "AI & Agentic Systems: " + " | ".join(map(str, ai_skills)))
        pdf.ln(3)

    # Projetos em destaque
    projects = profile.get("featured_projects") or []
    if projects:
        pdf.set_font("Helvetica", "B", 11)
        _write_line(pdf, 6, "Featured Projects")
        for proj in projects:
            pdf.set_font("Helvetica", "B", 9.5)
            _write_block(pdf, 5, f"{proj.get('name', '')} ({proj.get('stack', '')})")
            pdf.set_font("Helvetica", "", 9)
            _write_block(pdf, 4.5, proj.get("description", ""))
        pdf.ln(3)

    # Experiência Profissional
    pdf.set_font("Helvetica", "B", 11)
    _write_line(pdf, 6, "Experience")
    for exp in profile.get("experience", []):
        pdf.set_font("Helvetica", "B", 9.5)
        _write_block(pdf, 5, f"{exp.get('role', '')} - {exp.get('company', '')} ({exp.get('period', '')})")
        pdf.set_font("Helvetica", "", 9)
        _write_block(pdf, 4.5, exp.get("highlights", ""))
        pdf.ln(1.5)

    # Formação & Certificações
    pdf.set_font("Helvetica", "B", 11)
    _write_line(pdf, 6, "Education & Certifications")
    pdf.set_font("Helvetica", "", 9)
    for edu in profile.get("education", []):
        _write_block(pdf, 4.5, f"- {edu.get('degree', '')} ({edu.get('institution', '')})")
    certs = profile.get("certifications_and_courses", [])
    if certs:
        _write_block(pdf, 4.5, "Certifications: " + ", ".join(certs))

    pdf.output(str(out_path))
    logger.info("Currículo adaptado gerado em %s", out_path)
    return out_path
