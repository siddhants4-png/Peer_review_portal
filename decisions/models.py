from django.conf import settings
from django.db import models

from papers.models import Paper


class Decision(models.Model):
    class Outcome(models.TextChoices):
        ACCEPT = "accept", "Accept"
        MINOR_REVISION = "minor_revision", "Accept with minor revisions"
        MAJOR_REVISION = "major_revision", "Major revision required"
        REJECT = "reject", "Reject"

    paper = models.OneToOneField(Paper, on_delete=models.CASCADE, related_name="decision")
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    summary_for_authors = models.TextField(
        blank=True, help_text="Meta-review / rationale shown to authors once released."
    )
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="decisions_made")
    decided_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.get_outcome_display()} - {self.paper}"

    @property
    def is_released(self):
        return self.released_at is not None
