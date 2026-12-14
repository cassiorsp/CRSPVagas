import json
import logging
import re
from typing import Any
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("crspvagas.ollama")


def _resolve_compensation(
    job: dict[str, Any],
    page_text: str,
    profile: dict[str, Any],
) -> tuple[str, str]:
    """Determina o modelo de contratação e calcula a pretensão dentro das faixas do perfil."""
    comp = profile.get("compensation") or {}
    clt_min = int(comp.get("clt_brl_min", 12000))
    clt_max = int(comp.get("clt_brl_max", 16000))
    clt_mid = round((clt_min + clt_max) / 2 / 500) * 500
    pj_add_min = int(comp.get("pj_premium_over_clt_min", 2000))
    pj_add_max = int(comp.get("pj_premium_over_clt_max", 5000))
    pj_add_mid = round((pj_add_min + pj_add_max) / 2 / 500) * 500
    usd_min = int(comp.get("usd_hourly_min", 30))
    usd_max = int(comp.get("usd_hourly_max", 60))
    usd_mid = round((usd_min + usd_max) / 2)

    hay = " ".join(
        [
            str(job.get("title") or ""),
            str(job.get("location") or ""),
            str(job.get("url") or ""),
            str(job.get("source") or ""),
            (page_text or "")[:2500],
        ]
    ).lower()

    is_architect = any(k in hay for k in ("architect", "arquiteto", "principal", "staff", "lead"))
    is_senior = any(k in hay for k in ("senior", "sênior", "sr.", "sr "))
    clt_target = min(clt_max, clt_mid + 1000) if is_architect else clt_mid
    pj_target = clt_target + pj_add_mid
    if is_architect:
        usd_target = min(usd_max, usd_mid + 10)
    elif is_senior:
        usd_target = usd_mid
    else:
        usd_target = max(usd_min, usd_mid - 10)

    has_pj = bool(re.search(r"\bpj\b|pessoa jur[ií]dica|contrata[cç][aã]o pj", hay))
    has_clt = bool(re.search(r"\bclt\b|carteira assinada", hay))
    br_sources = {"searxng_gupy", "searxng_geekhunter_programathor", "jobspy_dotnet_br"}
    br_indicators = (
        "brasil",
        "brazil",
        ".com.br",
        "gupy.io",
        "geekhunter",
        "programathor",
        "infojobs",
        "catho",
        "são paulo",
        "sao paulo",
        "rio de janeiro",
        "florianópolis",
        "curitiba",
        "belo horizonte",
        "porto alegre",
        "campinas",
        "jundiaí",
        "itupeva",
        "r$",
        "reais",
    )
    is_brazil_job = (
        str(job.get("source") or "") in br_sources
        or has_pj
        or has_clt
        or any(k in hay for k in br_indicators)
    )

    if not is_brazil_job:
        return "USD_HOURLY", f"USD ${usd_target}/h"

    if has_pj and not has_clt:
        return "PJ", f"R$ {pj_target:,.0f} PJ".replace(",", ".")
    if has_clt and not has_pj:
        return "CLT", f"R$ {clt_target:,.0f} CLT".replace(",", ".")
    return (
        "UNSPECIFIED",
        f"R$ {clt_target:,.0f} CLT / R$ {pj_target:,.0f} PJ".replace(",", "."),
    )


def fetch_job_page_text(url: str) -> str:
    try:
        resp = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/128.0.0.0 Safari/537.36"},
        )
        if not resp.ok:
            return ""
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        text = " ".join(soup.get_text(separator=" ").split())
        return text[:7000]
    except Exception as exc:
        logger.warning("Falha ao baixar conteúdo da vaga %s: %s", url, exc)
        return ""


def evaluate_job_with_ollama(
    ollama_url: str,
    model: str,
    profile: dict[str, Any],
    job: dict[str, Any],
    page_text: str,
) -> dict[str, Any]:
    """
    Triagem Inteligente via Ollama Local (100% gratuito, qwen2.5:7b-instruct).
    Retorna score (0-100), discard (bool), reasoning (str), cover_letter (str) e screening_answers (dict).
    """
    comp = profile.get("compensation") or {}
    clt_min = comp.get("clt_brl_min", 12000)
    clt_max = comp.get("clt_brl_max", 16000)
    pj_add_min = comp.get("pj_premium_over_clt_min", 2000)
    pj_add_max = comp.get("pj_premium_over_clt_max", 5000)
    pj_min = comp.get("pj_brl_min", clt_min + pj_add_min)
    pj_max = comp.get("pj_brl_max", clt_max + pj_add_max)
    usd_min = comp.get("usd_hourly_min", 30)
    usd_max = comp.get("usd_hourly_max", 60)

    years = profile.get("years_experience") or {}
    years_arch = years.get("software_architecture", 10)
    years_dotnet = years.get("dotnet_csharp", 23)
    years_total = years.get("total_software_development", 27)
    linkedin_url = profile.get("linkedin_url", "https://www.linkedin.com/in/cassiorsp/")

    prompt = f"""Você é um Recrutador Técnico Sênior avaliando a aderência de uma vaga para o candidato abaixo.
Responda ESTRITAMENTE em JSON válido, sem markdown ou texto fora do JSON.

PERFIL DO CANDIDATO:
{json.dumps(profile, ensure_ascii=False)}

VAGA:
Título: {job.get('title')}
Empresa: {job.get('company')}
Localização: {job.get('location')}
URL: {job.get('url')}
Descrição extraída:
{page_text or '(Descrição não disponível via HTTP; avalie pelo título e localização)'}

REGRAS OBRIGATÓRIAS DE TRIAGEM:
1. Avalie aderência de 0 a 100 considerando .NET/C# (desde 2003, exclusivo desde 2008), Arquitetura de Software ({years_arch} anos), programador desde 1999 ({years_total} anos), SQL Server/PostgreSQL (avançado) e noções de Oracle, Docker/Linux e IA/LLMs/MCP/Claude/Antigravity.
2. DESCARTE (`"discard": true`, score <= 30) se a vaga for presencial fora de Itupeva/Jundiaí/SP ou híbrida presencial obrigatória fora da região.
3. DESCARTE (`"discard": true`, score <= 30) se exigir inglês nativo/fluente falado obrigatório sem exceção (ex: "native English required", "fluent spoken English mandatory"). ACEITE vagas em português, times LATAM, remoto assíncrono ou que exijam apenas inglês técnico/leitura avançada e conversação básica.
4. Gere `cover_letter` curta (máx 120 palavras) no mesmo idioma da vaga (PT-BR ou EN), citando experiências reais aderentes.
5. Analise o tipo de contratação e complexidade da vaga para calcular `salary_expectation` seguindo ESTRITAMENTE estas faixas:
   - Se **CLT (Brasil)**: entre R$ {clt_min} e R$ {clt_max}/mês conforme senioridade/escopo.
   - Se **PJ (Brasil)**: sempre R$ {pj_add_min} a R$ {pj_add_max} ACIMA do equivalente CLT (faixa de R$ {pj_min} a R$ {pj_max}/mês) conforme escopo.
   - Se **QUALQUER vaga fora do Brasil** (EUA, Europa, Canadá, Reino Unido, Worldwide, Global ou remota internacional): SEMPRE informe valor/hora em dólar entre USD ${usd_min}/h e ${usd_max}/h conforme escopo/senioridade.
   - Se não especificado em vaga brasileira: informe a referência CLT e PJ claramente (ex: "R$ 14.000 CLT / R$ 17.500 PJ").
6. Gere `screening_answers` com respostas objetivas usando os dados reais do perfil:
   - `contract_type_detected`: "CLT" | "PJ" | "USD_HOURLY" | "UNSPECIFIED"
   - `years_dotnet`: "{years_dotnet} (desde 2003; exclusivo .NET/C# desde 2008)"
   - `years_architecture`: "{years_arch}"
   - `years_total_dev`: "{years_total} (programador desde 1999)"
   - `databases`: "SQL Server e PostgreSQL (avançado); Oracle (básico/intermediário)"
   - `linkedin_url`: "{linkedin_url}"
   - `remote_ready`: "Yes / Sim"
   - `salary_expectation`: valor calculado na regra 5
   - `english_proficiency`: descrição honesta conforme perfil
   - `ai_experience`: resumo prático (Ollama, RAG, Claude, Antigravity, MCP)
7. Gere também adaptação honesta de currículo (`tailored_headline`, `tailored_summary`, `tailored_skills`) no idioma da vaga, destacando as experiências e projetos reais do candidato mais aderentes à vaga (sem inventar dados).

FORMATO JSON EXATO:
{{
  "score": 0,
  "discard": false,
  "reasoning": "Justificativa clara em português",
  "cover_letter": "Carta curta no idioma da vaga",
  "tailored_headline": "Headline adaptada à vaga no idioma da vaga",
  "tailored_summary": "Resumo profissional adaptado à vaga (3-5 linhas) usando apenas fatos reais do perfil",
  "tailored_skills": ["Skill 1", "Skill 2", "Skill 3"],
  "screening_answers": {{
    "contract_type_detected": "<CLT | PJ | USD_HOURLY | UNSPECIFIED>",
    "years_dotnet": "{years_dotnet} (desde 2003; exclusivo .NET/C# desde 2008)",
    "years_architecture": "{years_arch}",
    "years_total_dev": "{years_total} (programador desde 1999)",
    "databases": "SQL Server e PostgreSQL (avançado); Oracle (básico/intermediário)",
    "linkedin_url": "{linkedin_url}",
    "remote_ready": "Yes",
    "salary_expectation": "<valor calculado conforme regras CLT/PJ/USD>",
    "english_proficiency": "Advanced technical reading / Basic conversation",
    "ai_experience": "Local LLMs (Ollama), RAG (pgvector), Claude, Google Antigravity, MCP"
  }}
}}"""

    try:
        resp = requests.post(
            f"{ollama_url}/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.2},
            },
            timeout=120,
        )
        resp.raise_for_status()
        raw = resp.json().get("response", "{}").strip()
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        parsed = json.loads(match.group(0) if match else raw)

        score = max(0, min(100, int(parsed.get("score", 0))))
        discard = bool(parsed.get("discard", False))
        reasoning = str(parsed.get("reasoning", "")).strip()
        cover_letter = str(parsed.get("cover_letter", "")).strip()
        screening_answers = parsed.get("screening_answers") or {}
        if not isinstance(screening_answers, dict):
            screening_answers = {"notes": str(screening_answers)}

        contract_type, salary_text = _resolve_compensation(job, page_text, profile)
        screening_answers["contract_type_detected"] = contract_type
        screening_answers["salary_expectation"] = salary_text
        screening_answers.setdefault("years_architecture", str(years_arch))
        screening_answers.setdefault(
            "years_dotnet", f"{years_dotnet} (desde 2003; exclusivo .NET/C# desde 2008)"
        )
        screening_answers.setdefault(
            "years_total_dev", f"{years_total} (programador desde 1999)"
        )
        screening_answers.setdefault(
            "databases", "SQL Server e PostgreSQL (avançado); Oracle (básico/intermediário)"
        )
        screening_answers["linkedin_url"] = linkedin_url

        return {
            "score": score,
            "discard": discard,
            "reasoning": reasoning,
            "cover_letter": cover_letter,
            "tailored_headline": str(parsed.get("tailored_headline", "")).strip(),
            "tailored_summary": str(parsed.get("tailored_summary", "")).strip(),
            "tailored_skills": parsed.get("tailored_skills") or [],
            "screening_answers": screening_answers,
        }
    except Exception as exc:
        logger.exception("Erro na triagem Ollama para vaga %s: %s", job.get("id"), exc)
        return {
            "score": 0,
            "discard": False,
            "reasoning": f"Falha na triagem Ollama: {exc}",
            "cover_letter": "",
            "screening_answers": {},
            "error": str(exc),
        }
