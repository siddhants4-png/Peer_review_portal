from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from venues.models import Venue, VenueRole

from .forms import PaperAuthorFormSet, PaperForm
from .models import Paper
from .permissions import paper_access


@login_required
def paper_submit(request, slug):
    venue = get_object_or_404(Venue, slug=slug)
    if venue.status not in (Venue.Status.SETUP, Venue.Status.SUBMISSION_OPEN):
        messages.error(request, "Submissions are closed for this venue.")
        return redirect("venues:detail", slug=venue.slug)

    if request.method == "POST":
        form = PaperForm(request.POST, request.FILES, venue=venue)
        formset = PaperAuthorFormSet(request.POST, prefix="authors")
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                paper = form.save(commit=False)
                paper.venue = venue
                paper.submitted_by = request.user
                paper.save()

                formset.instance = paper
                formset.save()

                VenueRole.objects.get_or_create(venue=venue, user=request.user, role=VenueRole.Role.AUTHOR)

            messages.success(request, "Paper submitted.")
            return redirect("papers:detail", pk=paper.pk)
    else:
        form = PaperForm(venue=venue)
        formset = PaperAuthorFormSet(
            prefix="authors",
            initial=[{
                "name": request.user.display_name(),
                "email": request.user.email,
                "affiliation": request.user.affiliation,
                "is_corresponding": True,
            }],
        )

    return render(
        request, "papers/paper_submit.html",
        {"venue": venue, "form": form, "formset": formset},
    )


@login_required
def venue_paper_list(request, slug):
    venue = get_object_or_404(Venue, slug=slug)
    roles = VenueRole.objects.filter(venue=venue, user=request.user).values_list("role", flat=True)
    manages = request.user.is_superuser or VenueRole.Role.CHAIR in roles or VenueRole.Role.CO_CHAIR in roles

    if manages:
        papers = venue.papers.all()
        heading = f"All papers - {venue}"
    elif VenueRole.Role.AUTHOR in roles:
        papers = venue.papers.filter(submitted_by=request.user)
        heading = f"My papers - {venue}"
    else:
        raise PermissionDenied("You don't have access to the paper list for this venue.")

    return render(
        request, "papers/paper_list.html",
        {"venue": venue, "papers": papers.select_related("track"), "heading": heading, "manages": manages},
    )


@login_required
def paper_detail(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    access = paper_access(request.user, paper)
    if not access["can_view"]:
        raise PermissionDenied("You do not have access to this paper.")

    manuscript = paper.manuscript_for(request.user, access["roles"])
    show_authors = access["manages"] or access["is_author"] or not paper.venue.is_double_blind

    my_assignment = paper.assignments.filter(reviewer=request.user).first()
    decision = getattr(paper, "decision", None)
    show_decision = decision and (access["manages"] or decision.is_released)

    context = {
        "paper": paper,
        "manuscript": manuscript,
        "show_authors": show_authors,
        "my_assignment": my_assignment,
        "decision": decision if show_decision else None,
        **access,
    }
    return render(request, "papers/paper_detail.html", context)
