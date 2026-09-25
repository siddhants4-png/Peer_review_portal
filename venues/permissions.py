"""Role-check helpers for Venue-scoped permissions.

A user can hold multiple VenueRole rows for the same venue (e.g. a Chair who
is also a Reviewer), so "role" is a set, not a single value.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from .models import Venue, VenueRole


def get_roles(user, venue):
    if not user.is_authenticated:
        return set()
    if user.is_superuser:
        return {VenueRole.Role.CHAIR}
    return set(
        VenueRole.objects.filter(venue=venue, user=user).values_list("role", flat=True)
    )


def has_role(user, venue, *roles):
    return bool(get_roles(user, venue) & set(roles))


def is_chair(user, venue):
    return user.is_superuser or has_role(user, venue, VenueRole.Role.CHAIR)


def is_chair_or_cochair(user, venue):
    return is_chair(user, venue) or has_role(user, venue, VenueRole.Role.CO_CHAIR)


def is_reviewer(user, venue):
    return has_role(user, venue, VenueRole.Role.REVIEWER)


def is_author(user, venue):
    return has_role(user, venue, VenueRole.Role.AUTHOR)


def can_manage_cochairs(user, venue):
    """Only the Chair (or site superuser) may appoint/remove Co-Chairs."""
    return is_chair(user, venue)


def can_manage_reviewers(user, venue):
    """Chair and Co-Chair may appoint/remove Reviewers."""
    return is_chair_or_cochair(user, venue)


def can_manage_venue_settings(user, venue):
    return is_chair_or_cochair(user, venue)


def can_assign_papers(user, venue):
    return is_chair_or_cochair(user, venue)


def can_manage_decisions(user, venue):
    if is_chair(user, venue):
        return True
    if venue.co_chairs_manage_decisions and has_role(user, venue, VenueRole.Role.CO_CHAIR):
        return True
    return False


def venue_role_required(*roles, check=None):
    """View decorator: expects `slug` (or `venue_slug`) in the URL kwargs.

    Pass explicit `roles` to require any of those VenueRole values, or pass a
    `check` callable (user, venue) -> bool for a custom permission check.
    """

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(request, *args, **kwargs):
            slug = kwargs.get("slug") or kwargs.get("venue_slug")
            venue = get_object_or_404(Venue, slug=slug)
            allowed = check(request.user, venue) if check else has_role(request.user, venue, *roles)
            if not allowed:
                raise PermissionDenied("You do not have permission to do that for this venue.")
            request.venue = venue
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator
