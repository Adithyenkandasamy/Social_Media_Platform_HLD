"""Email delivery abstraction and development email backend."""

from dataclasses import dataclass, field
import logging
from typing import Protocol

from fastapi import Request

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


def get_email_sender(request: Request) -> EmailSender:
    """FastAPI dependency returning the configured EmailSender."""
    sender: EmailSender | None = getattr(request.app.state, "email_sender", None)
    if sender is None:
        sender = DevEmailSender()
        request.app.state.email_sender = sender
    return sender
