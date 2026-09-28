from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from notifications.services import notify
from venues.models import Venue, VenueRole

from .forms import PaperAuthorFormSet, PaperCameraReadyForm, PaperForm, PaperRevisionForm
from .models import FormatCompliance, Paper, PaperVersion
from .permissions import (
    anonymized_reviews,
    average_score,
    can_comment,
    paper_access,
    resolve_manuscript,
    reviews_visible_to_author,
    visible_comments,
)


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

                PaperVersion.objects.create(
                    paper=paper,
                    number=1,
                    manuscript=paper.manuscript.name,
                    anonymized_manuscript=paper.anonymized_manuscript.name or None,
                    change_note="Initial submission",
                    submitted_by=request.user,
                )

                result = form._format_result
                if result is not None:
                    FormatCompliance.objects.create(
                        paper=paper,
                        template=venue.format_template,
                        page_count=result.page_count,
                        passed=result.passed,
                        issues=result.issues,
                        detail=result.detail,
                    )
                    if not result.passed:
                        messages.warning(
                            request,
                            "This venue's format check found issues with your manuscript, but enforcement is "
                            "off for this venue so your paper was still submitted. A chair can review the "
                            "details on the paper page.",
                        )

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


def _notify_new_version(paper, actor):
    venue = paper.venue
    recipients = set()
    for assignment in paper.assignments.select_related("reviewer"):
        recipients.add(assignment.reviewer)
    chair_ids = VenueRole.objects.filter(
        venue=venue, role__in=[VenueRole.Role.CHAIR, VenueRole.Role.CO_CHAIR]
    ).values_list("user_id", flat=True)
    from accounts.models import User

    recipients |= set(User.objects.filter(id__in=chair_ids).distinct())
    for recipient in recipients:
        notify(
            recipient,
            "paper_revised",
            f"Revised manuscript submitted for \"{paper.title}\" - {venue}",
            f"{actor.display_name()} submitted a revised manuscript for \"{paper.title}\".",
            venue=venue,
            paper=paper,
        )


@login_required
def paper_new_version(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    access = paper_access(request.user, paper)
    if not access["is_author"]:
        raise PermissionDenied("Only an author of this paper can submit a revised manuscript.")

    venue = paper.venue
    decision = getattr(paper, "decision", None)
    is_open = paper.status != Paper.Status.WITHDRAWN and not (decision and decision.is_released)
    if not is_open:
        messages.error(request, "This paper is no longer open for manuscript revisions.")
        return redirect("papers:detail", pk=paper.pk)

    if request.method == "POST":
        form = PaperRevisionForm(request.POST, request.FILES, venue=venue)
        if form.is_valid():
            with transaction.atomic():
                next_number = (paper.latest_version.number if paper.latest_version else 0) + 1
                version = form.save(commit=False)
                version.paper = paper
                version.number = next_number
                version.submitted_by = request.user
                version.save()

                paper.manuscript = version.manuscript.name
                paper.anonymized_manuscript = version.anonymized_manuscript.name or None
                paper.save(update_fields=["manuscript", "anonymized_manuscript", "updated_at"])

                result = form._format_result
                FormatCompliance.objects.filter(paper=paper).delete()
                if result is not None:
                    FormatCompliance.objects.create(
                        paper=paper,
                        template=venue.format_template,
                        page_count=result.page_count,
                        passed=result.passed,
                        issues=result.issues,
                        detail=result.detail,
                    )

            _notify_new_version(paper, request.user)
            messages.success(request, f"Version {next_number} submitted.")
            return redirect("papers:detail", pk=paper.pk)
    else:
        form = PaperRevisionForm(venue=venue)

    return render(request, "papers/paper_new_version.html", {"paper": paper, "venue": venue, "form": form})


@login_required
def paper_camera_ready(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    access = paper_access(request.user, paper)
    if not access["is_author"]:
        raise PermissionDenied("Only an author of this paper can submit the camera-ready manuscript.")

    venue = paper.venue
    if venue.status != Venue.Status.CAMERA_READY:
        messages.error(request, "This venue isn't in its camera-ready phase.")
        return redirect("papers:detail", pk=paper.pk)

    if request.method == "POST":
        form = PaperCameraReadyForm(request.POST, request.FILES, instance=paper)
        if form.is_valid():
            paper = form.save(commit=False)
            paper.status = Paper.Status.CAMERA_READY
            paper.save(update_fields=["camera_ready_manuscript", "status", "updated_at"])
            messages.success(request, "Camera-ready manuscript submitted.")
            return redirect("papers:detail", pk=paper.pk)
    else:
        form = PaperCameraReadyForm(instance=paper)

    return render(request, "papers/paper_camera_ready.html", {"paper": paper, "venue": venue, "form": form})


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

    rows = [(p, average_score(p)) for p in papers.select_related("track")]

    return render(
        request, "papers/paper_list.html",
        {"venue": venue, "rows": rows, "heading": heading, "manages": manages},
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

    reviews = []
    if access["is_author"] and reviews_visible_to_author(paper):
        reviews = anonymized_reviews(paper)
    rebuttal = getattr(paper, "rebuttal", None)
    rebuttal_open = paper.venue.status == paper.venue.Status.REBUTTAL and (
        not paper.venue.rebuttal_deadline or timezone.now() <= paper.venue.rebuttal_deadline
    )

    can_submit_version = access["is_author"] and paper.status != Paper.Status.WITHDRAWN and not (
        decision and decision.is_released
    )
    can_submit_camera_ready = access["is_author"] and paper.venue.status == paper.venue.Status.CAMERA_READY

    context = {
        "paper": paper,
        "manuscript": manuscript,
        "show_authors": show_authors,
        "my_assignment": my_assignment,
        "decision": decision if show_decision else None,
        "reviews": reviews,
        "rebuttal": rebuttal,
        "rebuttal_open": rebuttal_open,
        "version_rows": [
            {"version": v, "manuscript": resolve_manuscript(v.manuscript, v.anonymized_manuscript, paper.venue, access["roles"])}
            for v in paper.versions.all()
        ],
        "can_submit_version": can_submit_version,
        "can_submit_camera_ready": can_submit_camera_ready,
        "avg_score": average_score(paper),
        "comments": visible_comments(request.user, paper, access) if can_comment(access) else [],
        "can_comment": can_comment(access),
        "can_flag_confidential": access["is_assigned_reviewer"] or access["manages"],
        **access,
    }
    return render(request, "papers/paper_detail.html", context)
