from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

from venues.models import Track, Venue


def _paper_upload_path(instance, filename, prefix=""):
    # instance.pk isn't assigned yet on first save (FileField.upload_to runs
    # before the INSERT), so this can't key off the paper's id. Storage still
    # disambiguates same-named files by suffixing them, so collisions are safe.
    import uuid

    return f"venues/{instance.venue_id}/papers/{uuid.uuid4().hex}/{prefix}{filename}"


def manuscript_path(instance, filename):
    return _paper_upload_path(instance, filename)


def anonymized_manuscript_path(instance, filename):
    return _paper_upload_path(instance, filename, prefix="anonymized_")


def camera_ready_path(instance, filename):
    return _paper_upload_path(instance, filename, prefix="camera_ready_")


PDF_VALIDATOR = FileExtensionValidator(allowed_extensions=["pdf"])


class Paper(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under review"
        DECIDED = "decided", "Decision recorded"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        CAMERA_READY = "camera_ready", "Camera-ready submitted"
        WITHDRAWN = "withdrawn", "Withdrawn"

    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="papers")
    track = models.ForeignKey(Track, on_delete=models.SET_NULL, null=True, blank=True, related_name="papers")

    title = models.CharField(max_length=500)
    abstract = models.TextField()
    keywords = models.CharField(max_length=500, help_text="Comma-separated keywords")

    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="submitted_papers"
    )

    manuscript = models.FileField(upload_to=manuscript_path, validators=[PDF_VALIDATOR])
    anonymized_manuscript = models.FileField(
        upload_to=anonymized_manuscript_path, validators=[PDF_VALIDATOR], null=True, blank=True,
        help_text="Required for double-blind venues: a version of the PDF with author identity removed.",
    )
    camera_ready_manuscript = models.FileField(
        upload_to=camera_ready_path, validators=[PDF_VALIDATOR], null=True, blank=True
    )

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.title}"

    @property
    def keyword_list(self):
        return [k.strip() for k in self.keywords.split(",") if k.strip()]

    def manuscript_for(self, user, venue_roles):
        """Return the manuscript FileField a given viewer is allowed to see,
        respecting the venue's blind-review mode. venue_roles is the set of
        VenueRole.Role values the viewer holds on this paper's venue.
        """
        from venues.models import VenueRole

        is_reviewer_only = bool(venue_roles & {VenueRole.Role.REVIEWER}) and not bool(
            venue_roles & {VenueRole.Role.CHAIR, VenueRole.Role.CO_CHAIR}
        )
        if self.venue.is_double_blind and is_reviewer_only:
            return self.anonymized_manuscript or self.manuscript
        return self.manuscript


class PaperAuthor(models.Model):
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="authors")
    name = models.CharField(max_length=255)
    email = models.EmailField()
    affiliation = models.CharField(max_length=255, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_corresponding = models.BooleanField(default=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="author_credits"
    )

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.name} <{self.email}>"
