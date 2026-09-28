from django.contrib import admin

from .models import FormatTemplate, Track, Venue, VenueRole


class VenueRoleInline(admin.TabularInline):
    model = VenueRole
    extra = 1
    autocomplete_fields = ["user"]


class TrackInline(admin.TabularInline):
    model = Track
    extra = 0


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ["acronym", "name", "venue_type", "year", "status", "blind_mode"]
    list_filter = ["venue_type", "status", "blind_mode"]
    search_fields = ["name", "acronym"]
    prepopulated_fields = {"slug": ("acronym", "year")}
    inlines = [VenueRoleInline, TrackInline]

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(VenueRole)
class VenueRoleAdmin(admin.ModelAdmin):
    list_display = ["venue", "user", "role", "invited_by", "created_at"]
    list_filter = ["role", "venue"]
    autocomplete_fields = ["user", "venue", "invited_by"]


@admin.register(Track)
class TrackAdmin(admin.ModelAdmin):
    list_display = ["name", "venue"]
    list_filter = ["venue"]


@admin.register(FormatTemplate)
class FormatTemplateAdmin(admin.ModelAdmin):
    list_display = ["name", "family", "page_size", "columns", "min_font_size_pt", "page_limit", "is_active"]
    list_filter = ["family", "is_active"]
    search_fields = ["name"]
