"""Email delivery abstraction with Dev and SMTP backends."""

import asyncio
from dataclasses import dataclass, field
from email.message import EmailMessage as StdlibEmailMessage
import logging
import smtplib
from typing import Protocol

from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailMessage:
    """Representation of an outbound transactional email."""

    to_email: str
    subject: str
    body: str
    token: str | None = None


class EmailSender(Protocol):
    """Protocol for transactional email delivery backends."""

    async def send_verification_email(self, to_email: str, token: str) -> None:
        """Deliver an email verification message."""

    async def send_password_reset_email(self, to_email: str, token: str) -> None:
        """Deliver a password reset message."""


@dataclass
class DevEmailSender:
    """Development/test email backend that captures messages in memory without SMTP."""

    outbox: list[EmailMessage] = field(default_factory=list)

    async def send_verification_email(self, to_email: str, token: str) -> None:
        """Record verification email in outbox without logging sensitive tokens."""
        message = EmailMessage(
            to_email=to_email,
            subject="Verify your email address",
            body="Use the verification token to verify your account.",
            token=token,
        )
        self.outbox.append(message)
        logger.info("Verification email queued for delivery (dev outbox)")

    async def send_password_reset_email(self, to_email: str, token: str) -> None:
        """Record password reset email in outbox without logging sensitive tokens."""
        message = EmailMessage(
            to_email=to_email,
            subject="Reset your password",
            body="Use the reset token to set a new password.",
            token=token,
        )
        self.outbox.append(message)
        logger.info("Password reset email queued for delivery (dev outbox)")


class SmtpEmailSender:
    """SMTP email delivery backend configured via environment variables."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        from_email: str,
        username: str = "",
        password: str = "",
        use_tls: bool = True,
    ) -> None:
        self._host = host
        self._port = port
        self._from_email = from_email
        self._username = username
        self._password = password
        self._use_tls = use_tls

    def _send_sync(self, *, to_email: str, subject: str, body: str) -> None:
        msg = StdlibEmailMessage()
        msg["From"] = self._from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP(self._host, self._port, timeout=10) as client:
            if self._use_tls:
                client.starttls()
            if self._username and self._password:
                client.login(self._username, self._password)
            client.send_message(msg)

    async def _send(self, *, to_email: str, subject: str, body: str) -> None:
        try:
            await asyncio.to_thread(
                self._send_sync,
                to_email=to_email,
                subject=subject,
                body=body,
            )
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("SMTP email delivery failed: %s", type(exc).__name__)
            raise ServiceUnavailableError("Email delivery service is unavailable.") from exc

    async def send_verification_email(self, to_email: str, token: str) -> None:
        """Send an email verification token via SMTP."""
        await self._send(
            to_email=to_email,
            subject="Verify your email address",
            body=(
                "Welcome to Developer Social Networking Platform!\n\n"
                f"Your email verification token is:\n{token}\n\n"
                "Submit this token to POST /api/v1/auth/verify-email."
            ),
        )

    async def send_password_reset_email(self, to_email: str, token: str) -> None:
        """Send a password reset token via SMTP."""
        await self._send(
            to_email=to_email,
            subject="Reset your password",
            body=(
                "You requested a password reset.\n\n"
                f"Your password reset token is:\n{token}\n\n"
                "Submit this token to POST /api/v1/auth/reset-password."
            ),
        )


def get_email_sender(request: Request) -> EmailSender:
    """FastAPI dependency returning the configured EmailSender."""
    sender: EmailSender | None = getattr(request.app.state, "email_sender", None)
    if sender is not None:
        return sender

    settings: Settings = request.app.state.settings
    if settings.EMAIL_PROVIDER == "smtp":
        sender = SmtpEmailSender(
            host=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            from_email=settings.SMTP_FROM_EMAIL,
            username=settings.SMTP_USER,
            password=(
                settings.SMTP_PASSWORD.get_secret_value()
                if settings.SMTP_PASSWORD
                else ""
            ),
            use_tls=settings.SMTP_USE_TLS,
        )
    else:
        sender = DevEmailSender()

    request.app.state.email_sender = sender
    return sender
