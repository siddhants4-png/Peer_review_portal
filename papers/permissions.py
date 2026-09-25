from venues.models import VenueRole
from venues.permissions import get_roles, is_chair_or_cochair


def paper_access(user, paper):
    """Return the viewer's relationship to a paper: which roles they hold on
    the venue, whether they manage it, are an assigned reviewer, or an author.

    Any Reviewer on the venue can view a paper's details (respecting the
    blind-review mode) even before being assigned - they need to see the
    title/abstract/manuscript in order to bid on it.
    """
    venue = paper.venue
    roles = get_roles(user, venue)
    manages = is_chair_or_cochair(user, venue)

    is_venue_reviewer = VenueRole.Role.REVIEWER in roles
    is_assigned_reviewer = paper.assignments.filter(reviewer=user).exists()
    is_author = paper.submitted_by_id == user.id or paper.authors.filter(user=user).exists()

    can_view = manages or is_venue_reviewer or is_author
    return {
        "roles": roles,
        "manages": manages,
        "is_venue_reviewer": is_venue_reviewer,
        "is_assigned_reviewer": is_assigned_reviewer,
        "is_author": is_author,
        "can_view": can_view,
    }
