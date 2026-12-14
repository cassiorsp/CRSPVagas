import email
import imaplib
import logging
import re
import time
from email.header import decode_header
from typing import Optional

logger = logging.getLogger("crspvagas.imap")


def _decode_mime_words(raw_val: str) -> str:
    parts = decode_header(raw_val or "")
    out = []
    for text, charset in parts:
        if isinstance(text, bytes):
            out.append(text.decode(charset or "utf-8", errors="ignore"))
        else:
            out.append(text)
    return "".join(out)


def _extract_body(msg: email.message.Message) -> str:
    body_parts = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype in ("text/plain", "text/html"):
                payload = part.get_payload(decode=True)
                if payload:
                    body_parts.append(payload.decode("utf-8", errors="ignore"))
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            body_parts.append(payload.decode("utf-8", errors="ignore"))
    return "\n".join(body_parts)


def wait_for_otp_or_activation_link(
    imap_host: str,
    imap_port: int,
    imap_user: str,
    imap_app_password: str,
    domain_hint: str,
    timeout_seconds: int = 90,
) -> dict[str, Optional[str]]:
    """
    Escuta a caixa de entrada via imaplib por até 90 segundos para capturar
    código OTP de 6 dígitos ou link de ativação de conta.
    """
    if not imap_app_password or "CHANGE_ME" in imap_app_password:
        logger.warning("IMAP_APP_PASSWORD não configurado; pulando verificação IMAP.")
        return {"otp_code": None, "activation_link": None}

    deadline = time.time() + timeout_seconds
    domain_keyword = domain_hint.split(".")[0].lower()

    while time.time() < deadline:
        try:
            with imaplib.IMAP4_SSL(imap_host, imap_port) as mail:
                mail.login(imap_user, imap_app_password)
                mail.select("INBOX")
                status, data = mail.search(None, "UNSEEN")
                if status == "OK" and data and data[0]:
                    msg_ids = data[0].split()[-10:]  # últimos 10 não lidos
                    for msg_id in reversed(msg_ids):
                        _, msg_data = mail.fetch(msg_id, "(RFC822)")
                        if not msg_data or not msg_data[0]:
                            continue
                        raw_bytes = msg_data[0][1]
                        if not isinstance(raw_bytes, (bytes, bytearray)):
                            continue
                        msg = email.message_from_bytes(raw_bytes)
                        subject = _decode_mime_words(msg.get("Subject", ""))
                        sender = _decode_mime_words(msg.get("From", ""))
                        body = _extract_body(msg)
                        combined = f"{sender}\n{subject}\n{body}"

                        if domain_keyword and domain_keyword not in combined.lower():
                            # Ainda assim verifica se há palavras-chave fortes de verificação
                            if not any(
                                k in subject.lower()
                                for k in ("verify", "confirm", "code", "otp", "ativar", "código")
                            ):
                                continue

                        otp_match = re.search(r"\b(\d{6})\b", body)
                        link_match = re.search(
                            r"(https?://[^\s\"'<>]*(?:verify|confirm|activate|token|auth)[^\s\"'<>]*)",
                            body,
                            re.IGNORECASE,
                        )
                        if otp_match or link_match:
                            return {
                                "otp_code": otp_match.group(1) if otp_match else None,
                                "activation_link": link_match.group(1) if link_match else None,
                            }
        except Exception as exc:
            logger.warning("Erro ao consultar IMAP: %s", exc)

        time.sleep(6)

    return {"otp_code": None, "activation_link": None}
