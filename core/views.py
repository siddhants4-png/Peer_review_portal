from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import render

from papers.models import Paper
from reviews.models import ReviewAssignment
from venues.models import Venue, VenueRole
from venues.permissions import is_chair_or_cochair


@login_required
def dashboard(request):
    user = request.user

    if user.is_superuser:
        venues = Venue.objects.all()
        venue_ids = list(venues.values_list("id", flat=True))
    else:
        venue_ids = list(
            VenueRole.objects.filter(user=user).values_list("venue_id", flat=True).distinct()
        )
        venues = Venue.objects.filter(id__in=venue_ids)

    roles_by_venue = {}
    if not user.is_superuser:
        for vr in VenueRole.objects.filter(user=user, venue_id__in=venue_ids):
            roles_by_venue.setdefault(vr.venue_id, set()).add(vr.role)

    cards = []
    for venue in venues:
        roles = {VenueRole.Role.CHAIR} if user.is_superuser else roles_by_venue.get(venue.id, set())
        manages = is_chair_or_cochair(user, venue)

        card = {
            "venue": venue,
            "roles": roles,
            "manages": manages,
        }

        if manages:
            papers = Paper.objects.filter(venue=venue)
            card["total_papers"] = papers.count()
            card["papers_unassigned"] = (
                papers.annotate(n_assignments=Count("assignments")).filter(n_assignments=0).count()
            )
            card["papers_awaiting_decision"] = papers.filter(
                status=Paper.Status.UNDER_REVIEW
            ).exclude(decision__isnull=False).count()

        if VenueRole.Role.REVIEWER in roles or user.is_superuser:
            my_assignments = ReviewAssignment.objects.filter(reviewer=user, paper__venue=venue)
            card["pending_reviews"] = my_assignments.filter(
                Q(review__isnull=True) | Q(review__submitted_at__isnull=True)
            ).count()

        if VenueRole.Role.AUTHOR in roles:
            card["my_papers"] = Paper.objects.filter(venue=venue, submitted_by=user).count()

        cards.append(card)

    return render(request, "core/dashboard.html", {"cards": cards, "is_superuser": user.is_superuser})
