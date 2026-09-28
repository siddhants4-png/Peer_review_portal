import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

from papers.models import Paper, PaperVersion


def comment_attachment_path(instance, filename):
    return f"venues/{instance.paper.venue_id}/comments/{uuid.uuid4().hex}/{filename}"


ATTACHMENT_VALIDATOR = FileExtensionValidator(allowed_extensions=["pdf", "doc", "docx"])


class PaperComment(models.Model):
    """One message in a paper's author/reviewer/chair discussion thread.

    Covers the "reviewer edits the paper and sends it back" flow: a reviewer
    can attach their own marked-up file (pdf/doc/docx) alongside their note
    instead of - or in addition to - writing text.
    """

    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="comments")
    version = models.ForeignKey(
        PaperVersion, on_delete=models.SET_NULL, null=True, blank=True, related_name="comments",
        help_text="Manuscript version this comment was posted against, if any.",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="paper_comments"
    )
    body = models.TextField(blank=True)
    attachment = models.FileField(
        upload_to=comment_attachment_path, validators=[ATTACHMENT_VALIDATOR], null=True, blank=True,
    )
    is_confidential = models.BooleanField(
        default=False,
        help_text="Visible only to Chair/Co-Chairs - never shown to authors or other reviewers.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment on {self.paper} by {self.author}"
