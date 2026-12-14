import logging
from jobspy import scrape_jobs
from .database import DatabaseRepository
from .ollama_triage import check_brazil_eligibility

logger = logging.getLogger("crspvagas.jobspy")


def run_jobspy_scrape(db: DatabaseRepository) -> tuple[int, int]:
    """
    Coleta vagas remotas .NET / C# no Indeed e LinkedIn público via python-jobspy
    e grava em job_applications (status='NEW') + search_runs.
    """
    queries = [
        ("jobspy_dotnet_br", '".NET" OR "C#" Senior Remote', "Brazil"),
        ("jobspy_dotnet_usa", '".NET" OR "C#" Architect OR Senior Remote', "USA"),
        ("jobspy_dotnet_uk", '".NET" OR "C#" Senior OR Architect Remote', "UK"),
        ("jobspy_dotnet_ca", '".NET" OR "C#" Senior OR Architect Remote', "Canada"),
        ("jobspy_dotnet_de", '".NET" OR "C#" Senior OR Architect Remote', "Germany"),
        ("jobspy_dotnet_es", '".NET" OR "C#" Senior OR Architect Remote', "Spain"),
    ]

    total_found = 0
    total_saved = 0

    for engine_name, search_term, country in queries:
        try:
            df = scrape_jobs(
                site_name=["indeed", "linkedin"],
                search_term=search_term,
                location="Remote",
                results_wanted=20,
                hours_old=72,
                country_indeed=country,
                is_remote=True,
            )
            urls_found = len(df) if df is not None else 0
            new_saved = 0

            if df is not None and not df.empty:
                for _, row in df.iterrows():
                    job_url = str(row.get("job_url") or "").strip()
                    if not job_url or job_url == "nan":
                        continue
                    title = str(row.get("title") or "Vaga .NET / C#").strip()
                    company = str(row.get("company") or "").strip()
                    location = str(row.get("location") or "Remote").strip()
                    description = str(row.get("description") or "").strip()
                    site = str(row.get("site") or "jobspy").strip()
                    source = f"jobspy_{site}"

                    eligible, _ = check_brazil_eligibility(title, location, description)
                    if not eligible:
                        continue

                    if db.insert_discovered_job(job_url, title, company, location, source):
                        new_saved += 1

            total_found += urls_found
            total_saved += new_saved
            db.log_search_run(
                engine=engine_name,
                query=f"{search_term} ({country})",
                urls_found=urls_found,
                new_jobs_saved=new_saved,
                status="SUCCESS",
            )
            logger.info("[%s] %d encontradas, %d novas salvas.", engine_name, urls_found, new_saved)
        except Exception as exc:
            logger.exception("Erro no JobSpy [%s]: %s", engine_name, exc)
            db.log_search_run(
                engine=engine_name,
                query=f"{search_term} ({country})",
                urls_found=0,
                new_jobs_saved=0,
                status="ERROR",
                error_message=str(exc),
            )

    return total_found, total_saved
