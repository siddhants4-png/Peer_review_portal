from django.conf import settings
from django.db import models

from papers.models import Paper


class Rebuttal(models.Model):
    paper = models.OneToOneField(Paper, on_delete=models.CASCADE, related_name="rebuttal")
    content = models.TextField()
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="rebuttals"
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Rebuttal for {self.paper}"

    @property
    def is_submitted(self):
        return self.submitted_at is not None
