from django.contrib import admin

from .models import Paper, PaperAuthor


class PaperAuthorInline(admin.TabularInline):
    model = PaperAuthor
    extra = 1


@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "venue", "status", "submitted_by", "created_at"]
    list_filter = ["venue", "status"]
    search_fields = ["title", "abstract"]
    inlines = [PaperAuthorInline]
