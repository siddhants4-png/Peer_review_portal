from django.contrib import admin

from .models import Rebuttal


@admin.register(Rebuttal)
class RebuttalAdmin(admin.ModelAdmin):
    list_display = ["paper", "submitted_by", "submitted_at", "updated_at"]
    list_filter = ["paper__venue"]
