from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

User = get_user_model()


def get_or_invite_user(email, request, extra_email_context=None):
    """Find a user by email, or create a placeholder account and email them a
    "set your password" link.

    Note: Django's PasswordResetForm deliberately skips accounts with an
    unusable password (to stop resets on accounts that never had a real
    password) - which is exactly what a freshly-invited placeholder account
    has. So invites build the reset link directly instead of going through
    that form.

    Returns (user, created).
    """
    email = User.objects.normalize_email(email.strip())
    user, created = User.objects.get_or_create(email=email)

    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
        _send_invite_email(user, request, extra_email_context or {})

    return user, created


def _send_invite_email(user, request, extra_context):
    context = {
        "user": user,
        "domain": request.get_host(),
        "protocol": "https" if request.is_secure() else "http",
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user),
        **extra_context,
    }
    subject = "".join(render_to_string("registration/invite_subject.txt", context).splitlines())
    message = render_to_string("registration/invite_email.html", context)
    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
