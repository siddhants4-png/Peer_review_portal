from django.contrib import admin

from .models import PaperComment


@admin.register(PaperComment)
class PaperCommentAdmin(admin.ModelAdmin):
    list_display = ["id", "paper", "author", "is_confidential", "created_at"]
    list_filter = ["is_confidential"]
    search_fields = ["body", "paper__title"]
