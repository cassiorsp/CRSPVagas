import json
import logging
import re
from typing import Any
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("crspvagas.ollama")


def _detect_job_language(job: dict[str, Any], page_text: str) -> str:
    """Detecta se a vaga exige carta em 'pt-BR' ou 'en'."""
    hay = " ".join(
        [
            str(job.get("title") or ""),
            str(job.get("location") or ""),
            str(job.get("url") or ""),
            str(job.get("source") or ""),
            (page_text or "")[:2500],
        ]
    ).lower()

    pt_markers = (
        "desenvolvedor", "arquiteto", "vaga", "remoto", "brasil", "experiência",
        "requisitos", "conhecimento", "contratação", "salário", "benefícios",
        "sênior", "pleno", "trabalho", "equipe", "gupy", "geekhunter", "programathor",
    )
    en_markers = (
        "developer", "engineer", "architect", "remote", "requirements",
        "responsibilities", "experience", "skills", "benefits", "team",
        "company", "looking for", "we are", "join our",
    )
    pt_hits = sum(1 for m in pt_markers if m in hay)
    en_hits = sum(1 for m in en_markers if m in hay)

    if any(br in hay for br in (".com.br", "gupy.io", "geekhunter", "programathor", "brasil", "brazil")):
        if en_hits > pt_hits + 3 and "brazil" in hay and "brasil" not in hay:
            return "en"
        return "pt-BR"
    if pt_hits >= 2 and pt_hits >= en_hits:
        return "pt-BR"
    return "en"


def _clean_cover_letter(text: str) -> str:
    """Remove aspas acidentais, linhas de assunto e excesso de quebras."""
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", cleaned).strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        cleaned = cleaned[1:-1].strip()
    lines = [ln.rstrip() for ln in cleaned.splitlines()]
    if lines and re.match(r"^(subject|assunto)\s*:", lines[0], re.IGNORECASE):
        lines = lines[1:]
    if lines and re.search(r"\[[^\]]{2,40}\]", lines[0]):
        lines[0] = "Hello," if re.search(r"\b(dear|hi|hello)\b", lines[0], re.I) else "Olá,"
    cleaned = "\n".join(lines).strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned


def generate_human_cover_letter(
    ollama_url: str,
    model: str,
    job: dict[str, Any],
    page_text: str,
    profile: dict[str, Any],
    reasoning: str = "",
) -> str:
    """Gera carta de apresentação natural e humana (sem JSON rígido) no idioma da vaga."""
    lang = _detect_job_language(job, page_text)
    years = profile.get("years_experience") or {}
    years_arch = years.get("software_architecture", 10)
    years_dotnet = years.get("dotnet_csharp", 23)
    linkedin_url = profile.get("linkedin_url", "https://www.linkedin.com/in/cassiorsp/")
    full_name = profile.get("full_name", "Cássio Prado")
    short_name = "Cássio Prado" if "Cássio" in full_name else full_name

    title = str(job.get("title") or "").strip()
    company = str(job.get("company") or "").strip()
    location = str(job.get("location") or "").strip()
    desc_excerpt = (page_text or "")[:2200].strip()

    if lang == "pt-BR":
        system_msg = (
            "Você é Cássio Prado, arquiteto de software e desenvolvedor .NET sênior brasileiro. "
            "Escreva EXCLUSIVAMENTE em Português do Brasil (PT-BR) natural e direto. "
            "Jamais use outro idioma ou caracteres não latinos."
        )
        prompt = f"""Escreva uma carta de apresentação curta (90 a 130 palavras), direta e humana em Português do Brasil, em primeira pessoa, como um engenheiro sênior conversando com outro engenheiro ou tech lead.

VAGA:
- Cargo: {title}
- Empresa: {company or '(não informada — não invente nome)'}
- Local: {location}
- Contexto da vaga: {desc_excerpt or reasoning or title}

FATOS REAIS DO CANDIDATO (use só o que fizer sentido para a vaga):
- Nome: {short_name} | LinkedIn: {linkedin_url}
- Programador desde 1999; trabalha com .NET/C# desde 2003 ({years_dotnet} anos) e exclusivamente com .NET desde 2008.
- {years_arch} anos com Arquitetura de Software, SQL Server e PostgreSQL avançados (noções de Oracle), Docker e Linux.
- Projetos reais recentes (cite 1 só se a vaga envolver IA, automação ou arquitetura): WDOCopilot (Rust, Python, pgvector, Ollama e MCP) e CRSPTrade (C#/.NET e PostgreSQL).

REGRAS:
1. 3 parágrafos curtos e naturais. Sem listas, sem "Assunto:", sem colchetes [Empresa].
2. Não elogie a empresa de forma genérica ("admiro a inovação da empresa"). Vá direto ao ponto técnico da vaga.
3. PROIBIDO usar clichês: "Prezado recrutador", "Venho por meio desta", "Estou muito interessado na posição", "me torna um bom ajuste", "estou confiante em contribuir", "Fico ansioso para discutir".
4. Feche convidando de forma leve para uma conversa técnica e assine apenas:
{short_name}
{linkedin_url}

Responda SOMENTE com o texto final da carta em Português do Brasil."""
    else:
        system_msg = (
            "You are Cássio Prado, a Brazilian Senior .NET Software Engineer & Architect. "
            "Write EXCLUSIVELY in natural, conversational English. Never use non-Latin scripts."
        )
        prompt = f"""Write a short (90 to 130 words), natural, genuinely human cover letter in English, in first person, sounding like a senior engineer writing directly to a tech lead or hiring engineer.

ROLE:
- Title: {title}
- Company: {company or '(not specified — do not invent a name)'}
- Location: {location}
- Role context: {desc_excerpt or reasoning or title}

CANDIDATE FACTS (pick only 1-2 details that truly fit this role):
- Name: {short_name} | LinkedIn: {linkedin_url}
- Coding professionally since 1999; working with .NET/C# since 2003 ({years_dotnet} years) and exclusively in the .NET ecosystem since 2008.
- {years_arch} years in Software Architecture, strong SQL Server & PostgreSQL tuning (plus Oracle basics), Docker, and Linux.
- Real recent systems (mention briefly only if relevant to AI, automation, or architecture): WDOCopilot (Rust, Python, pgvector, Ollama, MCP) and CRSPTrade (C#/.NET & PostgreSQL).

STRICT RULES:
1. 3 short, conversational paragraphs. No bullet points, no "Subject:" line, no placeholders like [Company].
2. Do NOT use fake flattery ("I've been following your innovative approach"). Go straight to the engineering problem/stack in the role.
3. FORBIDDEN clichés: "Dear Hiring Manager", "To whom it may concern", "I am writing to express my keen interest", "makes me a great fit", "hit the ground running", "thrilled to apply", "I am confident I can contribute".
4. Close warmly with a low-pressure invite for a quick technical chat and sign:
{short_name}
{linkedin_url}

Return ONLY the final cover letter text."""

    for attempt_temp in (0.45, 0.25):
        try:
            resp = requests.post(
                f"{ollama_url}/api/generate",
                json={
                    "model": model,
                    "system": system_msg,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": attempt_temp,
                        "top_p": 0.9,
                        "repeat_penalty": 1.06,
                    },
                },
                timeout=90,
            )
            resp.raise_for_status()
            letter = _clean_cover_letter(resp.json().get("response", ""))
            if letter and not re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", letter):
                return letter
            logger.warning("Carta continha caracteres CJK na tentativa temp=%s; tentando novamente.", attempt_temp)
        except Exception as exc:
            logger.warning("Falha ao gerar carta humanizada para vaga %s: %s", job.get("id"), exc)
            return ""
    return ""


def _resolve_compensation(
    job: dict[str, Any],
    page_text: str,
    profile: dict[str, Any],
) -> tuple[str, str]:
    """Determina o modelo de contratação e calcula a pretensão dentro das faixas do perfil."""
    comp = profile.get("compensation") or {}
    if not comp.get("clt_brl_min") and not comp.get("usd_hourly_min"):
        return "NEGOTIABLE", "A combinar / Negotiable"
    clt_min = int(comp.get("clt_brl_min", 0))
    clt_max = int(comp.get("clt_brl_max", clt_min))
    clt_mid = round((clt_min + clt_max) / 2 / 500) * 500
    pj_add_min = int(comp.get("pj_premium_over_clt_min", 0))
    pj_add_max = int(comp.get("pj_premium_over_clt_max", pj_add_min))
    pj_add_mid = round((pj_add_min + pj_add_max) / 2 / 500) * 500
    usd_min = int(comp.get("usd_hourly_min", 0))
    usd_max = int(comp.get("usd_hourly_max", usd_min))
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


def check_brazil_eligibility(title: str, location: str, text: str) -> tuple[bool, str]:
    """Verifica deterministicamente se a vaga aceita candidato residente no Brasil."""
    loc = (location or "").strip().lower()
    hay = f"{(title or '').lower()} {loc} {(text or '')[:6000].lower()}"

    explicit_brazil_or_global = any(
        kw in hay
        for kw in (
            "brazil",
            "brasil",
            "latam",
            "latin america",
            "south america",
            "americas",
            "worldwide",
            "anywhere in the world",
            "work from anywhere",
            "remote anywhere",
            "global remote",
        )
    )

    hard_blockers = [
        ("us only", "Restrita aos EUA (US only)"),
        ("u.s. only", "Restrita aos EUA (U.S. only)"),
        ("usa only", "Restrita aos EUA (USA only)"),
        ("united states only", "Restrita aos EUA"),
        ("us-based only", "Exige residência nos EUA"),
        ("us residents only", "Exige residência nos EUA"),
        ("must reside in the us", "Exige residência nos EUA"),
        ("must reside in the united states", "Exige residência nos EUA"),
        ("must be located in the u.s", "Exige localização nos EUA"),
        ("must be located in the united states", "Exige localização nos EUA"),
        ("authorized to work in the u.s", "Exige autorização de trabalho nos EUA"),
        ("authorized to work in the united states", "Exige autorização de trabalho nos EUA"),
        ("work authorization in the united states", "Exige autorização de trabalho nos EUA"),
        ("us citizen", "Exige cidadania americana"),
        ("green card", "Exige Green Card"),
        ("w2 only", "Contratação apenas W2 (EUA)"),
        ("no visa sponsorship", "Sem patrocínio de visto / restrição local"),
        ("unable to sponsor", "Sem patrocínio de visto"),
        ("will not sponsor", "Sem patrocínio de visto"),
        ("security clearance", "Exige Security Clearance local"),
        ("uk only", "Restrita ao Reino Unido (UK only)"),
        ("united kingdom only", "Restrita ao Reino Unido"),
        ("right to work in the uk", "Exige direito de trabalho no Reino Unido"),
        ("canada only", "Restrita ao Canadá"),
        ("work authorization in canada", "Exige autorização de trabalho no Canadá"),
        ("must reside in canada", "Exige residência no Canadá"),
        ("eu only", "Restrita à União Europeia"),
        ("europe only", "Restrita à Europa"),
        ("european union only", "Restrita à União Europeia"),
        ("eu work permit", "Exige permissão de trabalho na UE"),
        ("emea only", "Restrita a EMEA"),
        ("apac only", "Restrita a APAC"),
        ("australia only", "Restrita à Austrália"),
        ("germany only", "Restrita à Alemanha"),
        ("spain only", "Restrita à Espanha"),
        ("poland only", "Restrita à Polônia"),
        ("estonia only", "Restrita à Estônia"),
        ("india only", "Restrita à Índia"),
    ]
    for pattern, reason in hard_blockers:
        if pattern in hay:
            return False, reason

    if not explicit_brazil_or_global:
        loc_blockers = [
            ("remote, us", "Localização restrita aos EUA (Remote, US)"),
            ("remote - us", "Localização restrita aos EUA (Remote - US)"),
            ("remote (us)", "Localização restrita aos EUA"),
            ("us remote", "Localização restrita aos EUA"),
            ("usa remote", "Localização restrita aos EUA"),
            ("united states", "Localização nos EUA sem menção a LATAM/Worldwide"),
            ("remote, uk", "Localização restrita ao Reino Unido"),
            ("remote - uk", "Localização restrita ao Reino Unido"),
            ("uk remote", "Localização restrita ao Reino Unido"),
            ("united kingdom", "Localização no Reino Unido sem menção a LATAM/Worldwide"),
            ("remote, ca", "Localização restrita ao Canadá"),
            ("canada", "Localização no Canadá sem menção a LATAM/Worldwide"),
            ("germany", "Localização na Alemanha sem menção a LATAM/Worldwide"),
            ("spain", "Localização na Espanha sem menção a LATAM/Worldwide"),
            (", us", "Localização nos EUA"),
            (", usa", "Localização nos EUA"),
        ]
        for pattern, reason in loc_blockers:
            if pattern in loc:
                return False, reason

        if re.search(r",\s*(ny|ca|tx|fl|wa|il|ma|co|nc|ga|va|pa|oh|nj|az|or)(\b|,)", loc):
            return False, f"Cidade/Estado dos EUA ({location})"

    return True, ""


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
    min_score: int = 50,
) -> dict[str, Any]:
    """
    Triagem Inteligente via Ollama Local (100% gratuito, qwen2.5:7b-instruct).
    Retorna score (0-100), discard (bool), reasoning (str), cover_letter (str) e screening_answers (dict).
    """
    eligible, geo_reason = check_brazil_eligibility(
        str(job.get("title") or ""),
        str(job.get("location") or ""),
        page_text or "",
    )
    if not eligible:
        return {
            "score": 15,
            "discard": True,
            "reasoning": f"Descartada automaticamente: vaga não aceita candidatura do Brasil ({geo_reason}).",
            "cover_letter": "",
            "tailored_headline": "",
            "tailored_summary": "",
            "tailored_skills": [],
            "screening_answers": {"brazil_eligible": "No", "discard_reason": geo_reason},
        }

    comp = profile.get("compensation") or {}
    clt_min = comp.get("clt_brl_min", 0)
    clt_max = comp.get("clt_brl_max", 0)
    pj_add_min = comp.get("pj_premium_over_clt_min", 0)
    pj_add_max = comp.get("pj_premium_over_clt_max", 0)
    pj_min = comp.get("pj_brl_min", clt_min + pj_add_min)
    pj_max = comp.get("pj_brl_max", clt_max + pj_add_max)
    usd_min = comp.get("usd_hourly_min", 0)
    usd_max = comp.get("usd_hourly_max", 0)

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
2. DESCARTE (`"discard": true`, score <= 20) se a vaga NÃO aceitar candidatos residindo no Brasil (ex: "US only", "UK/EU/Canada residents only", "must be authorized to work in the US/EU without sponsorship", "W2 only", ou presencial fora de Itupeva/Jundiaí/SP).
3. DESCARTE (`"discard": true`, score <= 30) se exigir inglês nativo/fluente falado obrigatório sem exceção (ex: "native English required", "fluent spoken English mandatory"). ACEITE vagas em português, times LATAM, remoto assíncrono ou que exijam apenas inglês técnico/leitura avançada e conversação básica.
4. Gere `cover_letter` curta (máx 120 palavras) no mesmo idioma da vaga (PT-BR ou EN), citando experiências reais aderentes.
5. Analise o tipo de contratação e complexidade da vaga para calcular `salary_expectation` seguindo ESTRITAMENTE estas faixas:
   - Se **CLT (Brasil)**: entre R$ {clt_min} e R$ {clt_max}/mês conforme senioridade/escopo.
   - Se **PJ (Brasil)**: sempre R$ {pj_add_min} a R$ {pj_add_max} ACIMA do equivalente CLT (faixa de R$ {pj_min} a R$ {pj_max}/mês) conforme escopo.
   - Se **QUALQUER vaga fora do Brasil** (EUA, Europa, Canadá, Reino Unido, Worldwide, Global ou remota internacional): SEMPRE informe valor/hora em dólar entre USD ${usd_min}/h e ${usd_max}/h conforme escopo/senioridade.
   - Se não especificado em vaga brasileira: informe a referência CLT e PJ claramente (informando referência CLT e PJ configuradas no cofre privado).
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
        cover_letter = _clean_cover_letter(str(parsed.get("cover_letter", "")))
        if not discard and score >= min_score:
            human_letter = generate_human_cover_letter(
                ollama_url=ollama_url,
                model=model,
                job=job,
                page_text=page_text,
                profile=profile,
                reasoning=reasoning,
            )
            if human_letter:
                cover_letter = human_letter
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
