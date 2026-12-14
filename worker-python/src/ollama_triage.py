import json
import logging
import re
from typing import Any
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("crspvagas.ollama")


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
1. Avalie aderência de 0 a 100 considerando .NET, C#, Arquitetura, SQL Server/PostgreSQL/Oracle, Docker/Linux e IA/LLMs/MCP/Claude/Antigravity.
2. DESCARTE (`"discard": true`, score <= 30) se a vaga for presencial fora de Itupeva/Jundiaí/SP ou híbrida presencial obrigatória fora da região.
3. DESCARTE (`"discard": true`, score <= 30) se exigir inglês nativo/fluente falado obrigatório sem exceção (ex: "native English required", "fluent spoken English mandatory"). ACEITE vagas em português, times LATAM, remoto assíncrono ou que exijam apenas inglês técnico/leitura avançada e conversação básica.
4. Gere `cover_letter` curta (máx 120 palavras) no mesmo idioma da vaga (PT-BR ou EN).
5. Gere `screening_answers` com respostas objetivas para perguntas comuns de triagem:
   - `years_dotnet`: número de anos
   - `years_architecture`: número de anos
   - `remote_ready`: "Yes / Sim"
   - `salary_expectation`: valor compatível com o idioma/moeda da vaga
   - `english_proficiency`: descrição honesta conforme perfil
   - `ai_experience`: resumo prático (Ollama, RAG, Claude, Antigravity, MCP)
6. Gere também adaptação honesta de currículo (`tailored_headline`, `tailored_summary`, `tailored_skills`) no idioma da vaga, destacando as experiências e projetos reais do candidato mais aderentes à vaga (sem inventar dados).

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
    "years_dotnet": "11",
    "years_architecture": "10",
    "remote_ready": "Yes",
    "salary_expectation": "R$ 14.000 CLT/PJ ou USD 45/h",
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
