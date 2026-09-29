"""SMTP email backend built directly on smtplib.

Used instead of django.core.mail.backends.smtp.EmailBackend so send failures
(auth errors, connection refusals, etc.) are always printed to stdout - which
Render captures in its logs - rather than depending on Django's LOGGING
config (which, with DEBUG=False, routes django.request errors to
AdminEmailHandler instead of the console, so they were effectively invisible).
"""

import smtplib
import traceback
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


class GmailSMTPBackend(BaseEmailBackend):
    def __init__(
        self,
        host=None,
        port=None,
        username=None,
        password=None,
        use_tls=None,
        fail_silently=False,
        **kwargs,
    ):
        super().__init__(fail_silently=fail_silently)
        self.host = host or getattr(settings, "EMAIL_HOST", "smtp.gmail.com")
        self.port = port or getattr(settings, "EMAIL_PORT", 587)
        self.username = getattr(settings, "EMAIL_HOST_USER", "") if username is None else username
        self.password = getattr(settings, "EMAIL_HOST_PASSWORD", "") if password is None else password
        self.use_tls = getattr(settings, "EMAIL_USE_TLS", True) if use_tls is None else use_tls

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        host = self.host or "smtp.gmail.com"
        port = self.port or 587
        user = self.username
        password = self.password

        sent = 0
        try:
            with smtplib.SMTP(host, port, timeout=20) as server:
                server.ehlo()
                if self.use_tls:
                    server.starttls()
                    server.ehlo()
                if user and password:
                    server.login(user, password)

                for message in email_messages:
                    mime_message = MIMEMultipart("alternative")
                    mime_message["Subject"] = message.subject
                    mime_message["From"] = message.from_email
                    mime_message["To"] = ", ".join(message.to)
                    mime_message.attach(MIMEText(message.body, "plain"))
                    for alt_content, alt_type in getattr(message, "alternatives", []):
                        if alt_type == "text/html":
                            mime_message.attach(MIMEText(alt_content, "html"))

                    recipients = list(message.to) + list(message.cc or []) + list(message.bcc or [])
                    server.sendmail(message.from_email, recipients, mime_message.as_string())
                    print(f"[email] sent '{message.subject}' to {recipients} via {host}")
                    sent += 1
        except Exception:
            print(f"[email] FAILED to send via {host}:{port} as {user!r}")
            print(traceback.format_exc())
            if not self.fail_silently:
                raise

        return sent
