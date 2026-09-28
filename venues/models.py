from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


class FormatTemplate(models.Model):
    """A publisher/venue-family manuscript format (IEEE conference, ACM, AAAI, ...).

    Seeded with real, long-stable IEEEtran/acmart/neurips.sty-class numeric specs
    by a data migration; editable via the admin since exact page limits vary by
    a venue's specific call for papers.
    """

    class Family(models.TextChoices):
        IEEE = "ieee", "IEEE"
        ACM = "acm", "ACM"
        AAAI = "aaai", "AAAI"
        NEURIPS = "neurips", "NeurIPS"
        ICLR = "iclr", "ICLR"
        OTHER = "other", "Other / Custom"

    class PageSize(models.TextChoices):
        LETTER = "letter", "US Letter (8.5 x 11 in)"
        A4 = "a4", "A4 (210 x 297 mm)"

    name = models.CharField(max_length=150)
    family = models.CharField(max_length=10, choices=Family.choices, default=Family.OTHER)

    page_size = models.CharField(max_length=10, choices=PageSize.choices, blank=True)
    columns = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Expected number of text columns (1 or 2). Blank = not checked."
    )
    font_keywords = models.CharField(
        max_length=500, blank=True,
        help_text="Comma-separated, case-insensitive substrings of acceptable embedded font names "
                   "(e.g. 'times, nimbusroman, timesnewroman'). Blank = font family not checked.",
    )
    min_font_size_pt = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True,
        help_text="Minimum acceptable body text size in points. Blank = not checked.",
    )
    margins_note = models.CharField(
        max_length=255, blank=True,
        help_text="Descriptive margin/column-width requirement shown to authors (not automatically verified).",
    )
    page_limit = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text="Typical page limit for this format - adjust to match this venue's exact call for papers. "
                   "Blank = no page-limit check.",
    )
    exclude_references_from_page_limit = models.BooleanField(
        default=False, help_text="If set, pages from the detected References/Bibliography heading onward don't count toward the page limit.",
    )
    reference_style = models.CharField(
        max_length=255, blank=True, help_text="Descriptive reference-style requirement shown to authors.",
    )
    enforce_reference_style = models.BooleanField(
        default=False,
        help_text="If set, requires the detected references section to use numbered-bracket citations, e.g. [1]. "
                   "Best-effort text heuristic - leave off for venues with flexible citation styles.",
    )
    template_url = models.URLField(blank=True, help_text="Link to the official template (LaTeX/Word/Overleaf).")
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["family", "name"]

    def __str__(self):
        return self.name

    def checklist_items(self, page_limit_override=None):
        """Human-readable requirement bullets. `page_limit_override` lets a
        venue substitute its own page limit for this template's typical
        default (exact limits vary by a venue's specific call for papers).
        """
        limit = page_limit_override if page_limit_override is not None else self.page_limit
        items = []
        if self.font_keywords or self.min_font_size_pt:
            size = f", {self.min_font_size_pt}pt minimum" if self.min_font_size_pt else ""
            font = self.get_font_display_label()
            items.append(f"Font: {font}{size}")
        if self.columns:
            items.append(f"Layout: {self.columns}-column")
        if self.page_size:
            items.append(f"Page size: {self.get_page_size_display()}")
        if self.margins_note:
            items.append(f"Margins: {self.margins_note}")
        if limit:
            scope = " (excluding references)" if self.exclude_references_from_page_limit else ""
            items.append(f"Page limit: {limit} pages{scope}")
        if self.reference_style:
            items.append(f"References: {self.reference_style}")
        items.append("No Type 3 (bitmap) fonts; all fonts must be embedded.")
        return items

    def get_font_display_label(self):
        if not self.font_keywords:
            return ""
        first = self.font_keywords.split(",")[0].strip()
        return first.title()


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
        OPEN = "open", "Open"
        CAMERA_READY = "camera_ready", "Camera-ready"
        CLOSED = "closed", "Closed"

    name = models.CharField(max_length=255)
    acronym = models.CharField(max_length=50)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    venue_type = models.CharField(max_length=20, choices=VenueType.choices, default=VenueType.CONFERENCE)
    year = models.PositiveIntegerField()
    description = models.TextField(blank=True)

    blind_mode = models.CharField(max_length=10, choices=BlindMode.choices, default=BlindMode.DOUBLE)

    submission_start_date = models.DateTimeField(
        null=True, blank=True, help_text="When authors may begin submitting papers. Leave blank to allow submissions immediately."
    )
    submission_deadline = models.DateTimeField(null=True, blank=True)
    review_deadline = models.DateTimeField(null=True, blank=True)
    rebuttal_deadline = models.DateTimeField(null=True, blank=True)
    camera_ready_deadline = models.DateTimeField(null=True, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)

    format_template = models.ForeignKey(
        FormatTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="venues",
        help_text="Manuscript format this venue requires. Leave blank to skip format checks entirely.",
    )
    format_check_enforced = models.BooleanField(
        default=True,
        help_text="If on, submissions that fail the automated format check are blocked. If off (safety valve for "
                   "false positives), failures are shown as a warning only and submission still proceeds.",
    )
    format_page_limit = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text="Override the format template's typical page limit for this venue's exact call for papers "
                   "(e.g. this year's CFP allows 8 pages, not the template's usual 6). Leave blank to use the "
                   "template's default.",
    )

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

    @property
    def submission_open(self):
        if self.status == self.Status.CLOSED:
            return False
        now = timezone.now()
        if self.submission_start_date and now < self.submission_start_date:
            return False
        if self.submission_deadline and now > self.submission_deadline:
            return False
        return True

    @property
    def rebuttal_open(self):
        if self.status == self.Status.CLOSED:
            return False
        if self.rebuttal_deadline and timezone.now() > self.rebuttal_deadline:
            return False
        return True

    @property
    def effective_page_limit(self):
        """This venue's page-limit override if the Chair set one, else the
        format template's typical default."""
        if self.format_page_limit is not None:
            return self.format_page_limit
        return self.format_template.page_limit if self.format_template else None

    def format_checklist_items(self):
        if not self.format_template:
            return []
        return self.format_template.checklist_items(page_limit_override=self.format_page_limit)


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
