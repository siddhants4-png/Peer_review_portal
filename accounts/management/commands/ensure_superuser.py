"""Create or reset a superuser from environment variables.

For hosts (like Render's free plan) with no shell access, this is the only
way to set/reset an admin password: set DJANGO_SUPERUSER_EMAIL and
DJANGO_SUPERUSER_PASSWORD as env vars and redeploy. Safe to run on every
deploy - it's a no-op unless both vars are present, and upserts rather than
failing if the account already exists.
"""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

User = get_user_model()


class Command(BaseCommand):
    help = "Create or reset a superuser from DJANGO_SUPERUSER_EMAIL/DJANGO_SUPERUSER_PASSWORD env vars."

    def handle(self, *args, **options):
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")

        if not email or not password:
            self.stdout.write("DJANGO_SUPERUSER_EMAIL/PASSWORD not set - skipping.")
            return

        email = User.objects.normalize_email(email.strip())
        user, created = User.objects.get_or_create(
            email=email,
            defaults={"is_staff": True, "is_superuser": True, "is_active": True},
        )
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()

        self.stdout.write(self.style.SUCCESS(
            f"{'Created' if created else 'Updated'} superuser {email}"
        ))
