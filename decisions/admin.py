from django.contrib import admin

from .models import Decision


@admin.register(Decision)
class DecisionAdmin(admin.ModelAdmin):
    list_display = ["paper", "outcome", "decided_by", "decided_at", "released_at"]
    list_filter = ["outcome"]
