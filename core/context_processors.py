from venues.models import Venue, VenueRole


def venue_roles(request):
    """Expose the current user's venues (for the nav bar) to every template."""
    if not request.user.is_authenticated:
        return {}

    if request.user.is_superuser:
        my_venues = Venue.objects.all()
    else:
        venue_ids = VenueRole.objects.filter(user=request.user).values_list("venue_id", flat=True).distinct()
        my_venues = Venue.objects.filter(id__in=venue_ids)

    return {"nav_venues": my_venues}
