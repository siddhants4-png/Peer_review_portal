from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Kind(models.TextChoices):
        VENUE_CREATED = "venue_created", "Venue created"
        ROLE_GRANTED = "role_granted", "Role granted"
        ROLE_REVOKED = "role_revoked", "Role revoked"
        PAPER_SUBMITTED = "paper_submitted", "Paper submitted"
        REVIEW_ASSIGNED = "review_assigned", "Review assigned"
        REVIEW_REMINDER = "review_reminder", "Review reminder"
        DECISION_RELEASED = "decision_released", "Decision released"
        REBUTTAL_OPEN = "rebuttal_open", "Rebuttal phase open"
        REBUTTAL_SUBMITTED = "rebuttal_submitted", "Rebuttal submitted"
        PAPER_REVISED = "paper_revised", "Revised manuscript submitted"
        PAPER_COMMENT = "paper_comment", "New discussion comment"
        CLOSEOUT_ARCHIVE_SENT = "closeout_archive_sent", "Closeout archive sent"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    venue = models.ForeignKey("venues.Venue", on_delete=models.CASCADE, null=True, blank=True, related_name="notifications")
    paper = models.ForeignKey("papers.Paper", on_delete=models.CASCADE, null=True, blank=True, related_name="notifications")

    kind = models.CharField(max_length=30, choices=Kind.choices)
    subject = models.CharField(max_length=255)
    message = models.TextField()

    email_sent = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.kind}] {self.subject} -> {self.user}"
