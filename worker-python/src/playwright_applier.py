import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from playwright.sync_api import Page, sync_playwright

from .config import WorkerConfig
from .crypto import VaultCrypto
from .database import DatabaseRepository
from .imap_verifier import wait_for_otp_or_activation_link

logger = logging.getLogger("crspvagas.playwright")


def _extract_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    return netloc.lstrip("www.")


def _try_fill(page: Page, selectors: list[str], value: str) -> bool:
    if not value:
        return False
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                loc.fill(str(value), timeout=3000)
                return True
        except Exception:
            continue
    return False


def _get_secret_or_default(
    db: DatabaseRepository, crypto: VaultCrypto, key: str, default: str
) -> str:
    enc = db.get_system_secret(key)
    if enc:
        try:
            return crypto.decrypt(enc)
        except Exception:
            pass
    return default


def _handle_auth_if_needed(
    page: Page,
    domain: str,
    config: WorkerConfig,
    db: DatabaseRepository,
    crypto: VaultCrypto,
) -> None:
    account = db.get_platform_account(domain)

    # Detecta se há formulário de login/cadastro visível
    has_password_input = page.locator("input[type='password']").count() > 0
    if not has_password_input:
        return

    if account:
        logger.info("Conta existente encontrada para %s; tentando login.", domain)
        password = crypto.decrypt(account["encrypted_password"])
        _try_fill(
            page,
            ["input[type='email']", "input[name*='email']", "input[name*='user']"],
            account["email"],
        )
        _try_fill(page, ["input[type='password']"], password)
        for btn_sel in [
            "button[type='submit']",
            "button:has-text('Sign in')",
            "button:has-text('Log in')",
            "button:has-text('Entrar')",
        ]:
            try:
                btn = page.locator(btn_sel).first
                if btn.count() > 0 and btn.is_visible():
                    btn.click(timeout=5000)
                    page.wait_for_timeout(3000)
                    break
            except Exception:
                continue
        return

    # Verifica se há botão/aba de criar conta (auto-cadastro)
    signup_trigger = None
    for sel in [
        "a:has-text('Sign up')",
        "a:has-text('Create account')",
        "a:has-text('Criar conta')",
        "a:has-text('Cadastre-se')",
        "a:has-text('Register')",
        "button:has-text('Sign up')",
        "button:has-text('Criar conta')",
        "button:has-text('Cadastre-se')",
        "button:has-text('Register')",
        "button:has-text('Join')",
    ]:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                signup_trigger = loc
                break
        except Exception:
            continue

    if not signup_trigger:
        return

    signup_alias = _get_secret_or_default(db, crypto, "SIGNUP_EMAIL_ALIAS", config.signup_email_alias)
    imap_user = _get_secret_or_default(db, crypto, "IMAP_USER", config.imap_user)
    imap_pass = _get_secret_or_default(db, crypto, "IMAP_APP_PASSWORD", config.imap_app_password)

    logger.info("Iniciando auto-cadastro em %s com alias %s", domain, signup_alias)
    signup_trigger.click(timeout=5000)
    page.wait_for_timeout(2000)

    new_password = crypto.generate_strong_password()
    encrypted = crypto.encrypt(new_password)
    db.upsert_platform_account(
        domain=domain,
        email=signup_alias,
        encrypted_password=encrypted,
        imap_verified=False,
        notes="Auto-cadastro via CRSPVagas Playwright",
    )

    _try_fill(page, ["input[type='email']", "input[name*='email']"], signup_alias)
    _try_fill(page, ["input[type='password']"], new_password)
    for btn_sel in [
        "button[type='submit']",
        "button:has-text('Sign up')",
        "button:has-text('Create')",
        "button:has-text('Cadastrar')",
    ]:
        try:
            btn = page.locator(btn_sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.click(timeout=5000)
                break
        except Exception:
            continue

    # Escuta IMAP por até 90s para OTP ou link de ativação
    verif = wait_for_otp_or_activation_link(
        imap_host=config.imap_host,
        imap_port=config.imap_port,
        imap_user=imap_user,
        imap_app_password=imap_pass,
        domain_hint=domain,
        timeout_seconds=90,
    )
    if verif["otp_code"]:
        _try_fill(
            page,
            ["input[name*='otp']", "input[name*='code']", "input[autocomplete='one-time-code']"],
            verif["otp_code"],
        )
        db.mark_account_imap_verified(domain)
    elif verif["activation_link"]:
        page.goto(verif["activation_link"], wait_until="domcontentloaded", timeout=25000)
        db.mark_account_imap_verified(domain)


def apply_or_prefill_job(
    job: dict[str, Any],
    triage: dict[str, Any],
    profile: dict[str, Any],
    config: WorkerConfig,
    db: DatabaseRepository,
    crypto: VaultCrypto,
    tailored_resume_path: Path | None = None,
) -> tuple[str, str, str]:
    """
    Abre a vaga no Playwright com chrome_profile persistente, faz login/auto-cadastro se necessário,
    preenche formulário + upload de currículo, salva screenshot e retorna (status, screenshot_rel_path, error).
    """
    job_id = job["id"]
    url = job["url"]
    domain = _extract_domain(url)

    config.screenshots_dir.mkdir(parents=True, exist_ok=True)
    config.chrome_profile_dir.mkdir(parents=True, exist_ok=True)
    screenshot_file = config.screenshots_dir / f"job_{job_id}.png"
    screenshot_rel = f"/screenshots/job_{job_id}.png"

    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(config.chrome_profile_dir),
                headless=True,
                viewport={"width": 1366, "height": 900},
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(2500)

            # Tenta clicar em botão Apply / Candidatar-se caso seja página de descrição
            for apply_sel in [
                "a:has-text('Apply')",
                "button:has-text('Apply')",
                "a:has-text('Candidatar')",
                "button:has-text('Candidatar')",
            ]:
                try:
                    btn = page.locator(apply_sel).first
                    if btn.count() > 0 and btn.is_visible():
                        btn.click(timeout=4000)
                        page.wait_for_timeout(2000)
                        break
                except Exception:
                    continue

            _handle_auth_if_needed(page, domain, config, db, crypto)

            # Preenchimento padrão de campos
            _try_fill(
                page,
                ["input[name*='name']", "input[id*='name']", "input[placeholder*='Nome']"],
                profile.get("full_name", ""),
            )
            _try_fill(
                page,
                ["input[type='email']", "input[name*='email']"],
                profile.get("email", config.primary_email),
            )
            _try_fill(
                page,
                ["input[type='tel']", "input[name*='phone']", "input[id*='phone']"],
                profile.get("phone", ""),
            )
            _try_fill(
                page,
                ["input[name*='city']", "input[name*='location']", "input[id*='location']"],
                f"{profile.get('city', '')}, {profile.get('state', '')}, {profile.get('country', '')}",
            )
            _try_fill(
                page,
                ["input[name*='linkedin']", "input[placeholder*='LinkedIn']"],
                profile.get("linkedin_url", ""),
            )
            _try_fill(
                page,
                ["input[name*='github']", "input[placeholder*='GitHub']"],
                profile.get("github_url", ""),
            )
            salary_answer = (triage.get("screening_answers") or {}).get("salary_expectation", "")
            _try_fill(
                page,
                [
                    "input[name*='salary']",
                    "input[name*='compensation']",
                    "input[name*='pretensao']",
                    "input[placeholder*='Salário']",
                    "input[placeholder*='Salary']",
                ],
                str(salary_answer),
            )
            _try_fill(
                page,
                ["textarea[name*='cover']", "textarea[id*='cover']", "textarea"],
                triage.get("cover_letter", ""),
            )

            # Upload do currículo PDF (usa o adaptado à vaga se existir, senão o oficial)
            default_resume = Path(profile.get("resume_pdf_path", "/app/curriculos/Cassio - Curriculo.pdf"))
            resume_path = tailored_resume_path if (tailored_resume_path and tailored_resume_path.exists()) else default_resume
            if resume_path.exists():
                file_inputs = page.locator("input[type='file']")
                if file_inputs.count() > 0:
                    try:
                        file_inputs.first.set_input_files(str(resume_path), timeout=5000)
                        page.wait_for_timeout(1500)
                    except Exception as exc:
                        logger.warning("Falha no upload do currículo para vaga %s: %s", job_id, exc)

            final_status = "NEEDS_REVIEW"
            if config.auto_submit:
                for submit_sel in [
                    "button[type='submit']",
                    "button:has-text('Submit application')",
                    "button:has-text('Enviar candidatura')",
                ]:
                    try:
                        btn = page.locator(submit_sel).first
                        if btn.count() > 0 and btn.is_visible():
                            btn.click(timeout=5000)
                            page.wait_for_timeout(3000)
                            final_status = "APPLIED"
                            break
                    except Exception:
                        continue

            page.screenshot(path=str(screenshot_file), full_page=True)
            context.close()
            return final_status, screenshot_rel, ""

    except Exception as exc:
        logger.exception("Erro Playwright na vaga %s (%s): %s", job_id, url, exc)
        return "ERROR", "", str(exc)
