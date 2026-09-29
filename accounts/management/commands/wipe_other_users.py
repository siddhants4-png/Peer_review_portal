"""One-time destructive cleanup: delete every user except one, and every
paper not submitted by that user (Paper.submitted_by is PROTECT, so it can't
be deleted while owned by an account that's going away).

Gated behind CONFIRM_WIPE_USERS so it never runs by accident - this is meant
to run once (set the env var, redeploy, then remove the env var so a later,
unrelated redeploy doesn't wipe out real signups made afterward).
"""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from papers.models import Paper

User = get_user_model()

CONFIRM_VALUE = "yes-delete-everyone-else"


class Command(BaseCommand):
    help = "Delete every user except DJANGO_SUPERUSER_EMAIL, and every paper not submitted by them."

    def handle(self, *args, **options):
        if os.environ.get("CONFIRM_WIPE_USERS") != CONFIRM_VALUE:
            self.stdout.write(
                f"CONFIRM_WIPE_USERS != '{CONFIRM_VALUE}' - skipping wipe."
            )
            return

        email = os.environ.get("DJANGO_SUPERUSER_EMAIL")
        if not email:
            raise CommandError("DJANGO_SUPERUSER_EMAIL must be set to the account to keep.")

        email = User.objects.normalize_email(email.strip())
        try:
            kept_user = User.objects.get(email=email)
        except User.DoesNotExist:
            raise CommandError(f"No user with email {email!r} exists - run ensure_superuser first.")

        paper_count, _ = Paper.objects.exclude(submitted_by=kept_user).delete()
        user_count, _ = User.objects.exclude(pk=kept_user.pk).delete()

        self.stdout.write(self.style.WARNING(
            f"Deleted {paper_count} paper-related rows and {user_count} user-related rows. "
            f"Kept only {email}. Remove CONFIRM_WIPE_USERS now so this doesn't run again."
        ))
