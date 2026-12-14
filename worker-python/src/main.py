from pathlib import Path
import logging
import time

from .config import WorkerConfig
from .crypto import VaultCrypto
from .database import DatabaseRepository
from .jobspy_scraper import run_jobspy_scrape
from .ollama_triage import evaluate_job_with_ollama, fetch_job_page_text
from .playwright_applier import apply_or_prefill_job
from .resume_tailor import generate_tailored_resume_pdf

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("crspvagas.worker")


def process_new_jobs(
    config: WorkerConfig,
    db: DatabaseRepository,
    crypto: VaultCrypto,
    profile: dict,
) -> None:
    jobs = db.fetch_next_new_jobs(limit=5)
    if not jobs:
        return

    for job in jobs:
        job_id = job["id"]
        logger.info("Processando vaga #%s: %s (%s)", job_id, job["title"], job["url"])

        page_text = fetch_job_page_text(job["url"])
        triage = evaluate_job_with_ollama(
            ollama_url=config.ollama_url,
            model=config.ollama_model,
            profile=profile,
            job=job,
            page_text=page_text,
            min_score=config.min_ai_score,
        )

        if "error" in triage:
            db.update_job_application_result(
                job_id=job_id,
                status="ERROR",
                error_message=triage["error"],
            )
            continue

        score = triage["score"]
        if triage["discard"] or score < config.min_ai_score:
            db.update_job_triage(
                job_id=job_id,
                status="DISCARDED",
                ai_score=score,
                ai_reasoning=triage["reasoning"],
                cover_letter=triage["cover_letter"],
                screening_answers=triage["screening_answers"],
            )
            logger.info("Vaga #%s descartada (score=%d).", job_id, score)
            continue

        # Aprovada pela IA -> marca READY e parte para auto-preenchimento
        db.update_job_triage(
            job_id=job_id,
            status="READY",
            ai_score=score,
            ai_reasoning=triage["reasoning"],
            cover_letter=triage["cover_letter"],
            screening_answers=triage["screening_answers"],
        )

        tailored_pdf = None
        if triage.get("tailored_summary") or triage.get("tailored_headline"):
            try:
                tailored_pdf = generate_tailored_resume_pdf(
                    job_id=job_id,
                    profile=profile,
                    triage=triage,
                    output_dir=Path("/app/curriculos"),
                )
            except Exception as exc:
                logger.warning("Falha ao gerar currículo adaptado para vaga #%s: %s", job_id, exc)

        final_status, screenshot_rel, err = apply_or_prefill_job(
            job=job,
            triage=triage,
            profile=profile,
            config=config,
            db=db,
            crypto=crypto,
            tailored_resume_path=tailored_pdf,
        )
        db.update_job_application_result(
            job_id=job_id,
            status=final_status,
            screenshot_path=screenshot_rel,
            error_message=err,
        )
        logger.info("Vaga #%s finalizada com status=%s.", job_id, final_status)


def main() -> None:
    config = WorkerConfig.from_env()
    db = DatabaseRepository(config.database_url)
    crypto = VaultCrypto(config.fernet_key)
    default_profile = config.load_profile()
    db.seed_candidate_profile_if_empty(default_profile)

    logger.info(
        "CRSPVagas Worker iniciado (Ollama=%s @ %s, AUTO_SUBMIT=%s)",
        config.ollama_model,
        config.ollama_url,
        config.auto_submit,
    )

    last_jobspy_run = 0.0
    jobspy_interval_sec = config.jobspy_interval_minutes * 60

    while True:
        now = time.time()
        if now - last_jobspy_run >= jobspy_interval_sec:
            logger.info("Executando scraper complementar python-jobspy...")
            run_jobspy_scrape(db)
            last_jobspy_run = now

        try:
            profile = db.get_candidate_profile() or default_profile
            process_new_jobs(config, db, crypto, profile)
        except Exception as exc:
            logger.exception("Erro no loop principal do worker: %s", exc)

        time.sleep(config.poll_seconds)


if __name__ == "__main__":
    main()
