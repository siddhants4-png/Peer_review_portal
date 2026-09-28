from django.contrib import admin

from .models import Bid, ConflictOfInterest, Review, ReviewAssignment, ReviewCriterion


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ["paper", "reviewer", "preference", "updated_at"]
    list_filter = ["preference"]


@admin.register(ConflictOfInterest)
class ConflictOfInterestAdmin(admin.ModelAdmin):
    list_display = ["paper", "user", "reason", "declared_at"]


@admin.register(ReviewAssignment)
class ReviewAssignmentAdmin(admin.ModelAdmin):
    list_display = ["paper", "reviewer", "status", "assigned_by", "due_date"]
    list_filter = ["status"]


@admin.register(ReviewCriterion)
class ReviewCriterionAdmin(admin.ModelAdmin):
    list_display = ["venue", "label", "scale_min", "scale_max", "order"]
    list_filter = ["venue"]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["assignment", "version", "recommendation", "confidence", "submitted_at"]
    list_filter = ["recommendation"]
