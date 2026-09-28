from django.contrib import admin

from .models import FormatCompliance, Paper, PaperAuthor, PaperVersion


class PaperAuthorInline(admin.TabularInline):
    model = PaperAuthor
    extra = 1


class FormatComplianceInline(admin.StackedInline):
    model = FormatCompliance
    extra = 0
    readonly_fields = ["template", "page_count", "passed", "issues", "detail", "checked_at"]
    can_delete = False


class PaperVersionInline(admin.TabularInline):
    model = PaperVersion
    extra = 0
    readonly_fields = ["number", "manuscript", "anonymized_manuscript", "change_note", "submitted_by", "created_at"]
    can_delete = False


@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "venue", "status", "submitted_by", "created_at"]
    list_filter = ["venue", "status"]
    search_fields = ["title", "abstract"]
    inlines = [PaperAuthorInline, PaperVersionInline, FormatComplianceInline]
