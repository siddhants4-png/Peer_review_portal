from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["user", "kind", "subject", "email_sent", "created_at"]
    list_filter = ["kind", "email_sent"]
    search_fields = ["subject", "message"]
