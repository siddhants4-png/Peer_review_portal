from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from notifications.services import notify
from papers.models import Paper
from papers.permissions import average_score
from reviews.models import Review
from venues.permissions import can_manage_decisions

from .forms import DecisionForm
from .models import Decision

OUTCOME_TO_PAPER_STATUS = {
    Decision.Outcome.ACCEPT: Paper.Status.ACCEPTED,
    Decision.Outcome.REJECT: Paper.Status.REJECTED,
    Decision.Outcome.MINOR_REVISION: Paper.Status.DECIDED,
    Decision.Outcome.MAJOR_REVISION: Paper.Status.DECIDED,
}


@login_required
def paper_decision(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    venue = paper.venue
    if not can_manage_decisions(request.user, venue):
        raise PermissionDenied("Only the Chair (or Co-Chair, if permitted) can record decisions.")

    decision = Decision.objects.filter(paper=paper).first()

    if request.method == "POST" and "release" in request.POST:
        if not decision:
            messages.error(request, "Record a decision before releasing it.")
        elif decision.is_released:
            messages.info(request, "Decision was already released.")
        else:
            decision.released_at = timezone.now()
            decision.save(update_fields=["released_at"])

            paper.status = OUTCOME_TO_PAPER_STATUS.get(decision.outcome, Paper.Status.DECIDED)
            paper.save(update_fields=["status"])

            recipients = {paper.submitted_by}
            for author in paper.authors.exclude(user__isnull=True):
                recipients.add(author.user)
            for recipient in recipients:
                notify(
                    recipient,
                    "decision_released",
                    f"Decision for \"{paper.title}\" - {venue}",
                    f"The decision for your paper \"{paper.title}\" submitted to {venue} is: "
                    f"{decision.get_outcome_display()}.\n\n{decision.summary_for_authors}",
                    venue=venue,
                    paper=paper,
                )
            messages.success(request, "Decision released to authors.")
        return redirect("decisions:paper_decision", pk=paper.pk)

    if request.method == "POST":
        form = DecisionForm(request.POST, instance=decision)
        if form.is_valid():
            decision = form.save(commit=False)
            decision.paper = paper
            decision.decided_by = request.user
            decision.save()

            if paper.status == Paper.Status.SUBMITTED:
                paper.status = Paper.Status.UNDER_REVIEW
                paper.save(update_fields=["status"])

            messages.success(request, "Decision recorded (not yet visible to authors). Remember to release it once you're ready to notify them.")
            return redirect("decisions:paper_decision", pk=paper.pk)
    else:
        form = DecisionForm(instance=decision)

    reviews = (
        Review.objects.filter(assignment__paper=paper, submitted_at__isnull=False)
        .select_related("assignment__reviewer")
    )
    rebuttal = getattr(paper, "rebuttal", None)

    return render(request, "decisions/paper_decision.html", {
        "paper": paper, "venue": venue, "decision": decision, "form": form, "reviews": reviews,
        "rebuttal": rebuttal, "avg_score": average_score(paper),
    })
