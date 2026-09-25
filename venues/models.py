from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


class Venue(models.Model):
    class VenueType(models.TextChoices):
        CONFERENCE = "conference", "Conference"
        JOURNAL = "journal", "Journal"
        TRANSACTIONS = "transactions", "Transactions"

    class BlindMode(models.TextChoices):
        SINGLE = "single", "Single-blind (reviewers see authors)"
        DOUBLE = "double", "Double-blind (identities hidden both ways)"
        OPEN = "open", "Open (no blinding)"

    class Status(models.TextChoices):
        SETUP = "setup", "Setup"
        SUBMISSION_OPEN = "submission_open", "Submission open"
        REVIEWING = "reviewing", "Reviewing"
        DECIDED = "decided", "Decisions recorded"
        RELEASED = "released", "Decisions released"
        CAMERA_READY = "camera_ready", "Camera-ready"
        CLOSED = "closed", "Closed"

    name = models.CharField(max_length=255)
    acronym = models.CharField(max_length=50)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    venue_type = models.CharField(max_length=20, choices=VenueType.choices, default=VenueType.CONFERENCE)
    year = models.PositiveIntegerField()
    description = models.TextField(blank=True)

    blind_mode = models.CharField(max_length=10, choices=BlindMode.choices, default=BlindMode.DOUBLE)
    co_chairs_manage_decisions = models.BooleanField(
        default=True, help_text="Allow Co-Chairs to record and release decisions, not only the Chair."
    )

    submission_deadline = models.DateTimeField(null=True, blank=True)
    review_deadline = models.DateTimeField(null=True, blank=True)
    decision_date = models.DateTimeField(null=True, blank=True)
    camera_ready_deadline = models.DateTimeField(null=True, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SETUP)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="created_venues"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-year", "name"]

    def __str__(self):
        return f"{self.acronym} {self.year}"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.acronym}-{self.year}")
            slug = base
            i = 1
            while Venue.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                i += 1
                slug = f"{base}-{i}"
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("venues:detail", args=[self.slug])

    @property
    def is_double_blind(self):
        return self.blind_mode == self.BlindMode.DOUBLE

    @property
    def is_single_blind(self):
        return self.blind_mode == self.BlindMode.SINGLE


class VenueRole(models.Model):
    class Role(models.TextChoices):
        CHAIR = "chair", "Chair"
        CO_CHAIR = "co_chair", "Co-Chair"
        REVIEWER = "reviewer", "Reviewer"
        AUTHOR = "author", "Author"

    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="roles")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="venue_roles")
    role = models.CharField(max_length=10, choices=Role.choices)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="roles_granted",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["venue", "user", "role"], name="unique_venue_user_role")
        ]
        ordering = ["role", "user__last_name", "user__first_name"]

    def __str__(self):
        return f"{self.user} - {self.get_role_display()} @ {self.venue}"


class Track(models.Model):
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="tracks")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["venue", "name"], name="unique_track_name_per_venue")
        ]

    def __str__(self):
        return f"{self.name} ({self.venue.acronym})"
