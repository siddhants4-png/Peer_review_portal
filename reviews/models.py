from django.conf import settings
from django.db import models

from papers.models import Paper
from venues.models import Venue


class Bid(models.Model):
    class Preference(models.TextChoices):
        EAGER = "eager", "Eager to review"
        WILLING = "willing", "Willing"
        NEUTRAL = "neutral", "Neutral"
        UNWILLING = "unwilling", "Unwilling"
        CONFLICT = "conflict", "Conflict of interest"

    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="bids")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bids")
    preference = models.CharField(max_length=10, choices=Preference.choices, default=Preference.NEUTRAL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["paper", "reviewer"], name="unique_bid_per_reviewer")]

    def __str__(self):
        return f"{self.reviewer} bids {self.preference} on {self.paper}"


class ConflictOfInterest(models.Model):
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="conflicts")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="declared_conflicts")
    reason = models.CharField(max_length=500, blank=True)
    declared_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["paper", "user"], name="unique_coi_per_user_paper")]

    def __str__(self):
        return f"COI: {self.user} on {self.paper}"


class ReviewAssignment(models.Model):
    class Status(models.TextChoices):
        INVITED = "invited", "Invited"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        COMPLETED = "completed", "Completed"

    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name="assignments")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_assignments")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="assignments_made"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.INVITED)
    due_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["paper", "reviewer"], name="unique_assignment_per_reviewer")
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reviewer} <- {self.paper}"


class ReviewCriterion(models.Model):
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="review_criteria")
    label = models.CharField(max_length=255)
    description = models.CharField(max_length=500, blank=True)
    scale_min = models.PositiveSmallIntegerField(default=1)
    scale_max = models.PositiveSmallIntegerField(default=5)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.label} ({self.venue.acronym})"


class Review(models.Model):
    class Recommendation(models.TextChoices):
        STRONG_ACCEPT = "strong_accept", "Strong accept"
        ACCEPT = "accept", "Accept"
        WEAK_ACCEPT = "weak_accept", "Weak accept"
        BORDERLINE = "borderline", "Borderline"
        WEAK_REJECT = "weak_reject", "Weak reject"
        REJECT = "reject", "Reject"
        STRONG_REJECT = "strong_reject", "Strong reject"

    class Confidence(models.IntegerChoices):
        LOW = 1, "Low - outside my expertise"
        SOME = 2, "Some familiarity"
        FAIR = 3, "Fairly confident"
        HIGH = 4, "Confident"
        EXPERT = 5, "Expert in this area"

    assignment = models.ForeignKey(ReviewAssignment, on_delete=models.CASCADE, related_name="reviews")
    version = models.ForeignKey(
        "papers.PaperVersion", on_delete=models.CASCADE, related_name="reviews",
        help_text="The manuscript version this review evaluates.",
    )
    recommendation = models.CharField(max_length=20, choices=Recommendation.choices)
    confidence = models.PositiveSmallIntegerField(choices=Confidence.choices)
    overall_score = models.PositiveSmallIntegerField(
        null=True, blank=True, choices=[(i, str(i)) for i in range(1, 6)],
        help_text="Overall score, 1 (weak) - 5 (strong).",
    )
    criterion_scores = models.JSONField(
        default=dict, blank=True, help_text="Maps ReviewCriterion id -> score, for venues with a custom rubric."
    )
    comments_to_authors = models.TextField()
    comments_to_chair = models.TextField(
        blank=True, help_text="Confidential - never shown to authors, only to Chair/Co-Chairs."
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["version__number"]
        constraints = [
            models.UniqueConstraint(fields=["assignment", "version"], name="unique_review_per_assignment_version")
        ]

    def __str__(self):
        return f"Review of {self.assignment.paper} v{self.version.number} by {self.assignment.reviewer}"

    @property
    def is_submitted(self):
        return self.submitted_at is not None
