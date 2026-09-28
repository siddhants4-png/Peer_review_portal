from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect

from notifications.services import notify
from papers.models import Paper
from papers.permissions import can_comment, paper_access, reviews_visible_to_author
from venues.models import VenueRole

from .forms import PaperCommentForm


def _comment_recipients(paper, access, is_confidential):
    from accounts.models import User

    venue = paper.venue
    chair_ids = VenueRole.objects.filter(
        venue=venue, role__in=[VenueRole.Role.CHAIR, VenueRole.Role.CO_CHAIR]
    ).values_list("user_id", flat=True)
    chairs = set(User.objects.filter(id__in=chair_ids).distinct())

    if is_confidential:
        return chairs

    recipients = set(chairs)
    if access["is_author"]:
        for assignment in paper.assignments.select_related("reviewer"):
            recipients.add(assignment.reviewer)
    elif reviews_visible_to_author(paper):
        recipients.add(paper.submitted_by)
        for author in paper.authors.exclude(user__isnull=True):
            recipients.add(author.user)
    return recipients


@login_required
def add_comment(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    access = paper_access(request.user, paper)
    if not can_comment(access):
        raise PermissionDenied("You do not have access to this paper's discussion thread.")

    if request.method != "POST":
        return redirect("papers:detail", pk=paper.pk)

    form = PaperCommentForm(request.POST, request.FILES)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.paper = paper
        comment.author = request.user
        comment.version = paper.latest_version
        if access["is_author"]:
            comment.is_confidential = False
        comment.save()

        for recipient in _comment_recipients(paper, access, comment.is_confidential) - {request.user}:
            notify(
                recipient,
                "paper_comment",
                f"New comment on \"{paper.title}\" - {paper.venue}",
                f"{request.user.display_name()} commented on \"{paper.title}\".",
                venue=paper.venue,
                paper=paper,
            )
        messages.success(request, "Comment posted.")
    else:
        messages.error(request, " ".join(
            e for errs in form.errors.values() for e in errs
        ) or "Couldn't post that comment.")

    return redirect("papers:detail", pk=paper.pk)
