"""Posting messages to the group over SMTP (e.g. Gmail with an app password)."""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

GMAIL_HOST = "smtp.gmail.com"


class SendingLimitReached(Exception):
    """The mail provider refused to send more messages for now."""


def _looks_like_quota_error(code: int, text: str) -> bool:
    text = text.lower()
    return code in (421, 450, 451, 550, 552, 554) and (
        "limit" in text or "quota" in text or "5.4.5" in text or "rate" in text
    )


class SmtpSender:
    """A reusable SMTP connection that reconnects once if the server drops it."""

    def __init__(self, host: str, port: int, user: str, password: str, timeout: float = 60):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.timeout = timeout
        self._smtp: smtplib.SMTP | None = None

    def __enter__(self) -> "SmtpSender":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def connect(self) -> None:
        context = ssl.create_default_context()
        if self.port == 465:
            smtp: smtplib.SMTP = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout, context=context)
        else:
            smtp = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
        smtp.login(self.user, self.password)
        self._smtp = smtp

    def close(self) -> None:
        if self._smtp is not None:
            try:
                self._smtp.quit()
            except smtplib.SMTPException:
                pass
            self._smtp = None

    def send(self, message: EmailMessage, to: str) -> None:
        for attempt in (1, 2):
            if self._smtp is None:
                self.connect()
            try:
                self._smtp.send_message(message, from_addr=self.user, to_addrs=[to])
                return
            except smtplib.SMTPServerDisconnected:
                self._smtp = None
                if attempt == 2:
                    raise
            except (smtplib.SMTPDataError, smtplib.SMTPSenderRefused) as error:
                text = error.smtp_error.decode("utf-8", "replace") if isinstance(error.smtp_error, bytes) else str(error.smtp_error)
                if _looks_like_quota_error(error.smtp_code, text):
                    raise SendingLimitReached(f"{error.smtp_code} {text}") from error
                raise
