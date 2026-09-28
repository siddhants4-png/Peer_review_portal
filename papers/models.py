from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

from venues.models import Track, Venue


def _paper_upload_path(instance, filename, prefix=""):
    # instance.pk isn't assigned yet on first save (FileField.upload_to runs
    # before the INSERT), so this can't key off the paper's id. Storage still
    # disambiguates same-named files by suffixing them, so collisions are safe.
    import uuid

    # PaperVersion doesn't have its own venue FK - it's reached via .paper.
    venue_id = instance.venue_id if hasattr(instance, "venue_id") else instance.paper.venue_id
    return f"venues/{venue_id}/papers/{uuid.uuid4().hex}/{prefix}{filename}"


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

    @property
    def latest_version(self):
        return self.versions.first()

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


class FormatCompliance(models.Model):
    """Snapshot of the automated format-check result at submission time."""

    paper = models.OneToOneField(Paper, on_delete=models.CASCADE, related_name="format_compliance")
    template = models.ForeignKey(
        "venues.FormatTemplate", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    page_count = models.PositiveIntegerField(null=True, blank=True)
    passed = models.BooleanField(default=False)
    issues = models.JSONField(default=list, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    checked_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Format check for {self.paper} ({'passed' if self.passed else 'failed'})"


class PaperVersion(models.Model):
    """A snapshot of the manuscript at one point in the review cycle.

    Created on the initial submission (number=1) and again each time the
    author uploads a revision. `Paper.manuscript`/`anonymized_manuscript`
    always mirror the latest version, so existing code that reads those
    fields (blind-review resolution, format checks, decisions) keeps working
    unchanged - this table exists purely as append-only history.
    """

    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveSmallIntegerField()
    manuscript = models.FileField(upload_to=manuscript_path, validators=[PDF_VALIDATOR])
    anonymized_manuscript = models.FileField(
        upload_to=anonymized_manuscript_path, validators=[PDF_VALIDATOR], null=True, blank=True,
    )
    change_note = models.TextField(
        blank=True, help_text="What changed since the previous version, e.g. in response to reviewer comments.",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="paper_versions"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["paper", "number"], name="unique_version_number_per_paper")
        ]

    def __str__(self):
        return f"{self.paper} v{self.number}"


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
