"""SMTP-based customer reply adapter.

This adapter is the production-shaped entry point for customer email replies.
It only attempts delivery when the required SMTP settings are present.
"""

from __future__ import annotations

import smtplib
import time
from email.message import EmailMessage

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter


def _first_env(*keys: str, default: str = "") -> str:
    import os

    for key in keys:
        value = os.getenv(key, "").strip()
        if value:
            return value
    return default


class SMTPReplyAdapter(BaseAdapter):
    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        smtp_user: str,
        smtp_password: str,
        from_email: str,
        use_tls: bool = True,
    ) -> None:
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password
        self.from_email = from_email
        self.use_tls = use_tls

    @property
    def name(self) -> str:
        return "smtp_reply"

    @classmethod
    def is_configured_from_env(cls) -> bool:
        return all(
            [
                _first_env("SMTP_HOST", "MAILTRAP_SMTP_HOST"),
                _first_env("SMTP_PORT", "MAILTRAP_SMTP_PORT"),
                _first_env("SMTP_USER", "MAILTRAP_SMTP_USER"),
                _first_env("SMTP_PASSWORD", "MAILTRAP_SMTP_PASSWORD"),
                _first_env("SMTP_FROM_EMAIL", "MAILTRAP_SMTP_FROM_EMAIL"),
            ]
        )

    @classmethod
    def from_env(cls) -> "SMTPReplyAdapter":
        return cls(
            smtp_host=_first_env("SMTP_HOST", "MAILTRAP_SMTP_HOST"),
            smtp_port=int(_first_env("SMTP_PORT", "MAILTRAP_SMTP_PORT", default="587")),
            smtp_user=_first_env("SMTP_USER", "MAILTRAP_SMTP_USER"),
            smtp_password=_first_env("SMTP_PASSWORD", "MAILTRAP_SMTP_PASSWORD"),
            from_email=_first_env("SMTP_FROM_EMAIL", "MAILTRAP_SMTP_FROM_EMAIL"),
            use_tls=_first_env("SMTP_USE_TLS", "MAILTRAP_SMTP_USE_TLS", default="true").lower() in {"1", "true", "yes"},
        )

    @classmethod
    def env_status(cls) -> dict:
        host = _first_env("SMTP_HOST", "MAILTRAP_SMTP_HOST")
        port = _first_env("SMTP_PORT", "MAILTRAP_SMTP_PORT", default="587")
        user = _first_env("SMTP_USER", "MAILTRAP_SMTP_USER")
        from_email = _first_env("SMTP_FROM_EMAIL", "MAILTRAP_SMTP_FROM_EMAIL")
        password_present = bool(_first_env("SMTP_PASSWORD", "MAILTRAP_SMTP_PASSWORD"))
        return {
            "configured": bool(host and port and user and from_email and password_present),
            "host": host,
            "port": port,
            "user": user,
            "from_email": from_email,
            "password_present": password_present,
            "use_tls": _first_env("SMTP_USE_TLS", "MAILTRAP_SMTP_USE_TLS", default="true").lower()
            in {"1", "true", "yes"},
        }

    def test_connection(self) -> tuple[bool, str]:
        if not all([self.smtp_host, self.smtp_user, self.smtp_password, self.from_email]):
            return False, "SMTP reply adapter is not fully configured."
        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=5) as smtp:
                if self.use_tls:
                    smtp.starttls()
                smtp.login(self.smtp_user, self.smtp_password)
            return True, "SMTP connection and login succeeded."
        except Exception as exc:
            return False, f"SMTP connection failed: {type(exc).__name__}: {exc}"

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        t0 = time.perf_counter()
        to_email = str(request.payload.get("to_email", "")).strip()
        subject = str(request.payload.get("subject", "")).strip()
        body = str(request.payload.get("body", "")).strip()

        if not all([self.smtp_host, self.smtp_user, self.smtp_password, self.from_email]):
            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error="SMTP reply adapter is not fully configured.",
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )

        if not to_email:
            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error="Missing to_email for customer reply.",
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )

        msg = EmailMessage()
        msg["From"] = self.from_email
        msg["To"] = to_email
        msg["Subject"] = subject or f"Re: {request.case_id}"
        if request.payload.get("reply_to"):
            msg["Reply-To"] = str(request.payload.get("reply_to")).strip()
        msg.set_content(body)

        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=5) as smtp:
                if self.use_tls:
                    smtp.starttls()
                smtp.login(self.smtp_user, self.smtp_password)
                smtp.send_message(msg)

            return AdapterResponse(
                success=True,
                adapter_name=self.name,
                result={
                    "reply_id": f"SMTP-{int(time.time())}",
                    "to_email": to_email,
                    "subject": msg["Subject"],
                },
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )
        except Exception as exc:
            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error=f"SMTP send failed: {type(exc).__name__}: {exc}",
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )
