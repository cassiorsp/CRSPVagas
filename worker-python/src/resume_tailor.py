import logging
from pathlib import Path
from typing import Any
from fpdf import FPDF

logger = logging.getLogger("crspvagas.resume_tailor")


def _safe_text(text: str) -> str:
    # fpdf2 core fonts (Helvetica) use latin-1; replace unsupported chars safely
    return (text or "").encode("latin-1", "replace").decode("latin-1")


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
    pdf.cell(0, 8, _safe_text(profile.get("full_name", "")), ln=True)

    headline = triage.get("tailored_headline") or profile.get("headline", "")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, _safe_text(headline), ln=True)

    contact = (
        f"{profile.get('city', '')} - {profile.get('state', '')}, {profile.get('country', '')} | "
        f"{profile.get('phone', '')} | {profile.get('email', '')}"
    )
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, _safe_text(contact), ln=True)
    pdf.cell(
        0,
        5,
        _safe_text(f"LinkedIn: {profile.get('linkedin_url', '')} | GitHub: {profile.get('github_url', '')}"),
        ln=True,
    )
    pdf.ln(4)

    # Resumo
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, "Professional Summary", ln=True)
    pdf.set_font("Helvetica", "", 9.5)
    summary = triage.get("tailored_summary") or profile.get("summary_pt", "")
    pdf.multi_cell(0, 5, _safe_text(summary))
    pdf.ln(3)

    # Skills destacadas para a vaga + IA/Antigravity/Claude
    tailored_skills = triage.get("tailored_skills") or []
    ai_skills = profile.get("ai_and_agentic_skills") or []
    if tailored_skills or ai_skills:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 6, "Core Skills & AI Engineering", ln=True)
        pdf.set_font("Helvetica", "", 9.5)
        if tailored_skills:
            pdf.multi_cell(0, 5, _safe_text("Focus for Role: " + ", ".join(map(str, tailored_skills))))
        if ai_skills:
            pdf.multi_cell(0, 5, _safe_text("AI & Agentic Systems: " + " | ".join(map(str, ai_skills))))
        pdf.ln(3)

    # Projetos em destaque
    projects = profile.get("featured_projects") or []
    if projects:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 6, "Featured Projects", ln=True)
        for proj in projects:
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.cell(0, 5, _safe_text(f"{proj.get('name', '')} ({proj.get('stack', '')})"), ln=True)
            pdf.set_font("Helvetica", "", 9)
            pdf.multi_cell(0, 4.5, _safe_text(proj.get("description", "")))
        pdf.ln(3)

    # Experiência Profissional
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, "Experience", ln=True)
    for exp in profile.get("experience", []):
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.cell(
            0,
            5,
            _safe_text(f"{exp.get('role', '')} - {exp.get('company', '')} ({exp.get('period', '')})"),
            ln=True,
        )
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 4.5, _safe_text(exp.get("highlights", "")))
        pdf.ln(1.5)

    # Formação & Certificações
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, "Education & Certifications", ln=True)
    pdf.set_font("Helvetica", "", 9)
    for edu in profile.get("education", []):
        pdf.cell(0, 4.5, _safe_text(f"- {edu.get('degree', '')} ({edu.get('institution', '')})"), ln=True)
    certs = profile.get("certifications_and_courses", [])
    if certs:
        pdf.multi_cell(0, 4.5, _safe_text("Certifications: " + ", ".join(certs)))

    pdf.output(str(out_path))
    logger.info("Currículo adaptado gerado em %s", out_path)
    return out_path
