import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import Notification

logger = logging.getLogger(__name__)


def notify(user, kind, subject, message, venue=None, paper=None, send_email=True):
    """Create an in-app Notification and best-effort send it by email.

    Email failures are logged, not raised - a broken SMTP config should never
    stop the underlying workflow action (e.g. an assignment) from succeeding.
    """
    notification = Notification.objects.create(
        user=user, venue=venue, paper=paper, kind=kind, subject=subject, message=message
    )

    if send_email and user.email:
        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
            notification.email_sent = True
            notification.save(update_fields=["email_sent"])
        except Exception:
            logger.exception("Failed to send notification email to %s", user.email)

    return notification
