from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from notifications.services import notify
from papers.models import Paper
from papers.permissions import resolve_manuscript
from venues.models import Venue, VenueRole
from venues.permissions import can_assign_papers, is_reviewer, venue_role_required

from .forms import ReviewForm
from .models import Bid, ConflictOfInterest, Review, ReviewAssignment
from .services import pending_version_for


@venue_role_required(check=is_reviewer)
def bid_list(request, slug):
    venue = request.venue
    my_paper_ids = set(
        Paper.objects.filter(venue=venue, submitted_by=request.user).values_list("id", flat=True)
    ) | set(
        Paper.objects.filter(venue=venue, authors__user=request.user).values_list("id", flat=True)
    )
    papers = venue.papers.exclude(id__in=my_paper_ids)

    my_bids = {b.paper_id: b for b in Bid.objects.filter(paper__venue=venue, reviewer=request.user)}
    my_cois = set(
        ConflictOfInterest.objects.filter(paper__venue=venue, user=request.user).values_list("paper_id", flat=True)
    )

    rows = [
        {"paper": p, "bid": my_bids.get(p.id), "has_coi": p.id in my_cois}
        for p in papers
    ]

    return render(request, "reviews/bid_list.html", {
        "venue": venue, "rows": rows, "preferences": Bid.Preference.choices,
    })


@login_required
def bid_set(request, slug, paper_id):
    venue = get_object_or_404(Venue, slug=slug)
    if not is_reviewer(request.user, venue):
        raise PermissionDenied
    paper = get_object_or_404(Paper, pk=paper_id, venue=venue)

    if request.method == "POST":
        preference = request.POST.get("preference")
        if preference in Bid.Preference.values:
            Bid.objects.update_or_create(paper=paper, reviewer=request.user, defaults={"preference": preference})
    return redirect("reviews:bid_list", slug=venue.slug)


@login_required
def coi_toggle(request, slug, paper_id):
    venue = get_object_or_404(Venue, slug=slug)
    if not is_reviewer(request.user, venue) and not can_assign_papers(request.user, venue):
        raise PermissionDenied
    paper = get_object_or_404(Paper, pk=paper_id, venue=venue)

    if request.method == "POST":
        coi, created = ConflictOfInterest.objects.get_or_create(
            paper=paper, user=request.user, defaults={"reason": request.POST.get("reason", "")}
        )
        if not created:
            coi.delete()
    return redirect("reviews:bid_list", slug=venue.slug)


@venue_role_required(check=can_assign_papers)
def assign_venue(request, slug):
    venue = request.venue
    papers = venue.papers.all()
    return render(request, "reviews/assign_venue.html", {"venue": venue, "papers": papers})


def _paper_manager_check(user, paper):
    return can_assign_papers(user, paper.venue)


@login_required
def assign_paper(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    venue = paper.venue
    if not _paper_manager_check(request.user, paper):
        raise PermissionDenied("Only the Chair/Co-Chair can assign reviewers.")

    reviewer_role_ids = VenueRole.objects.filter(venue=venue, role=VenueRole.Role.REVIEWER).values_list("user_id", flat=True)
    from accounts.models import User
    reviewers = User.objects.filter(id__in=reviewer_role_ids).distinct()

    assigned_ids = set(paper.assignments.values_list("reviewer_id", flat=True))
    coi_ids = set(paper.conflicts.values_list("user_id", flat=True))
    bids = {b.reviewer_id: b for b in Bid.objects.filter(paper=paper)}

    rows = []
    for r in reviewers:
        bid = bids.get(r.id)
        has_coi = r.id in coi_ids or (bid and bid.preference == Bid.Preference.CONFLICT)
        rows.append({
            "reviewer": r,
            "assigned": r.id in assigned_ids,
            "has_coi": has_coi,
            "bid": bid,
        })

    return render(request, "reviews/assign_paper.html", {"paper": paper, "venue": venue, "rows": rows})


@login_required
def assign_toggle(request, pk, reviewer_id):
    paper = get_object_or_404(Paper, pk=pk)
    venue = paper.venue
    if not _paper_manager_check(request.user, paper):
        raise PermissionDenied
    from accounts.models import User
    reviewer = get_object_or_404(User, pk=reviewer_id)

    if request.method != "POST":
        return redirect("reviews:assign_paper", pk=paper.pk)

    existing = ReviewAssignment.objects.filter(paper=paper, reviewer=reviewer).first()
    if existing:
        existing.delete()
        messages.info(request, f"Unassigned {reviewer.display_name()}.")
    else:
        has_coi = ConflictOfInterest.objects.filter(paper=paper, user=reviewer).exists() or Bid.objects.filter(
            paper=paper, reviewer=reviewer, preference=Bid.Preference.CONFLICT
        ).exists()
        if has_coi:
            messages.error(request, f"{reviewer.display_name()} has a declared conflict of interest on this paper and cannot be assigned.")
        else:
            ReviewAssignment.objects.create(paper=paper, reviewer=reviewer, assigned_by=request.user)
            notify(
                reviewer,
                "review_assigned",
                f"You've been assigned to review a paper for {venue}",
                f"{request.user.display_name()} assigned you to review \"{paper.title}\" for {venue}.",
                venue=venue,
                paper=paper,
            )
            if paper.status == paper.Status.SUBMITTED:
                paper.status = paper.Status.UNDER_REVIEW
                paper.save(update_fields=["status"])
            messages.success(request, f"Assigned {reviewer.display_name()}.")

    return redirect("reviews:assign_paper", pk=paper.pk)


@venue_role_required(check=is_reviewer)
def my_assignments(request, slug):
    venue = request.venue
    assignments = ReviewAssignment.objects.filter(paper__venue=venue, reviewer=request.user).select_related("paper")
    return render(request, "reviews/my_assignments.html", {"venue": venue, "assignments": assignments})


@login_required
def review_form(request, assignment_id):
    assignment = get_object_or_404(ReviewAssignment, pk=assignment_id)
    if assignment.reviewer_id != request.user.id and not request.user.is_superuser:
        raise PermissionDenied("This isn't your review assignment.")

    venue = assignment.paper.venue
    version = pending_version_for(assignment)
    review = Review.objects.filter(assignment=assignment, version=version).first() or Review(
        assignment=assignment, version=version
    )
    criteria = list(venue.review_criteria.all())
    past_reviews = (
        Review.objects.filter(assignment=assignment).exclude(version=version)
        .select_related("version").order_by("version__number")
    )
    is_behind = version.number != assignment.paper.latest_version.number

    if request.method == "POST":
        form = ReviewForm(request.POST, instance=review)
        if form.is_valid():
            review = form.save(commit=False)
            review.version = version
            scores = {}
            for c in criteria:
                raw = request.POST.get(f"criterion_{c.id}")
                if raw:
                    scores[str(c.id)] = raw
            review.criterion_scores = scores

            if "submit_final" in request.POST:
                review.submitted_at = timezone.now()
                assignment.status = ReviewAssignment.Status.COMPLETED
                assignment.save(update_fields=["status"])
                messages.success(request, "Review submitted.")
            else:
                messages.success(request, "Draft saved.")
            review.save()
            return redirect("papers:detail", pk=assignment.paper_id)
    else:
        form = ReviewForm(instance=review)

    criteria_with_scores = [(c, review.criterion_scores.get(str(c.id), "")) for c in criteria]

    return render(request, "reviews/review_form.html", {
        "assignment": assignment, "paper": assignment.paper, "form": form, "version": version,
        "criteria_with_scores": criteria_with_scores, "review": review, "past_reviews": past_reviews,
        "is_behind": is_behind,
        "manuscript": resolve_manuscript(version.manuscript, version.anonymized_manuscript, venue, {VenueRole.Role.REVIEWER}),
    })
