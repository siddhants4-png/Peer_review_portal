from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from notifications.services import notify
from papers.models import Paper
from papers.permissions import anonymized_reviews, paper_access, reviews_visible_to_author
from venues.models import Venue, VenueRole

from .forms import RebuttalForm
from .models import Rebuttal


@login_required
def rebuttal_edit(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    access = paper_access(request.user, paper)
    if not access["is_author"]:
        raise PermissionDenied("Only an author of this paper can view/submit its rebuttal.")

    venue = paper.venue
    is_open = venue.status == Venue.Status.REBUTTAL and (
        not venue.rebuttal_deadline or timezone.now() <= venue.rebuttal_deadline
    )

    rebuttal = Rebuttal.objects.filter(paper=paper).first() or Rebuttal(paper=paper)

    if request.method == "POST":
        if not is_open:
            raise PermissionDenied("The rebuttal phase for this venue isn't open.")
        form = RebuttalForm(request.POST, instance=rebuttal)
        if form.is_valid():
            rebuttal = form.save(commit=False)
            rebuttal.paper = paper
            rebuttal.submitted_by = request.user
            if "submit_final" in request.POST:
                rebuttal.submitted_at = timezone.now()
                rebuttal.save()
                messages.success(request, "Rebuttal submitted.")

                chair_ids = VenueRole.objects.filter(
                    venue=venue, role__in=[VenueRole.Role.CHAIR, VenueRole.Role.CO_CHAIR]
                ).values_list("user_id", flat=True)
                from accounts.models import User

                for chair in User.objects.filter(id__in=chair_ids).distinct():
                    notify(
                        chair,
                        "rebuttal_submitted",
                        f"Rebuttal submitted for \"{paper.title}\" - {venue}",
                        f"{request.user.display_name()} submitted a rebuttal for \"{paper.title}\".",
                        venue=venue,
                        paper=paper,
                    )
            else:
                rebuttal.save()
                messages.success(request, "Draft saved.")
            return redirect("papers:detail", pk=paper.pk)
    else:
        form = RebuttalForm(instance=rebuttal)

    reviews = anonymized_reviews(paper) if reviews_visible_to_author(paper) else []

    return render(request, "rebuttals/rebuttal_form.html", {
        "paper": paper, "venue": venue, "form": form, "rebuttal": rebuttal,
        "reviews": reviews, "is_open": is_open,
    })
