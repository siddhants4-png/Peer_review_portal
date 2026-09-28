from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from accounts.services import get_or_invite_user
from notifications.services import notify

from .forms import InviteRoleForm, TrackForm, VenueForm, VenueSettingsForm
from .models import Track, Venue, VenueRole
from .services import send_closeout_archive
from .permissions import (
    can_manage_cochairs,
    can_manage_reviewers,
    can_manage_venue_settings,
    get_roles,
    is_chair,
    is_chair_or_cochair,
    venue_role_required,
)

superuser_required = user_passes_test(lambda u: u.is_superuser)


@login_required
@superuser_required
def venue_list(request):
    venues = Venue.objects.all()
    return render(request, "venues/venue_list.html", {"venues": venues})


@login_required
def venue_create(request):
    """Any signed-in user can start a new conference/journal - doing so makes
    them its Chair. The chair_email field defaults to the requester's own
    email but stays editable, so a Chair (or superuser) can hand a freshly
    created venue to someone else instead of themselves.
    """
    if request.method == "POST":
        form = VenueForm(request.POST)
        if form.is_valid():
            venue = form.save(commit=False)
            venue.created_by = request.user
            venue.save()

            chair_email = form.cleaned_data["chair_email"]
            if chair_email.strip().lower() == request.user.email.strip().lower():
                chair, created = request.user, False
            else:
                chair, created = get_or_invite_user(
                    chair_email,
                    request,
                    extra_email_context={"venue_name": str(venue), "role_label": "Chair"},
                )
            VenueRole.objects.get_or_create(venue=venue, user=chair, role=VenueRole.Role.CHAIR)
            if chair != request.user:
                notify(
                    chair,
                    "role_granted",
                    f"You are the Chair of {venue}",
                    f"You have been made Chair of {venue} on Paper Portal.",
                    venue=venue,
                    send_email=not created,  # the invite email already told them; avoid double-send
                )

            if chair == request.user:
                messages.success(request, f"{venue} created. You are its Chair.")
            else:
                messages.success(request, f"{venue} created and {chair.email} invited as Chair.")
            return redirect("venues:detail", slug=venue.slug)
    else:
        form = VenueForm(initial={"chair_email": request.user.email})

    return render(request, "venues/venue_form.html", {"form": form, "title": "Create a venue"})


@login_required
def venue_detail(request, slug):
    venue = get_object_or_404(Venue, slug=slug)
    roles = get_roles(request.user, venue)
    if not roles and not request.user.is_superuser:
        raise PermissionDenied("You do not have a role on this venue.")

    context = {
        "venue": venue,
        "roles": roles,
        "manages": is_chair_or_cochair(request.user, venue),
        "can_manage_settings": can_manage_venue_settings(request.user, venue),
    }
    return render(request, "venues/venue_detail.html", context)


@venue_role_required(check=can_manage_venue_settings)
def venue_settings(request, slug):
    venue = request.venue
    if request.method == "POST":
        previous_status = venue.status
        form = VenueSettingsForm(request.POST, instance=venue)
        if form.is_valid():
            form.save()
            if venue.status == Venue.Status.REBUTTAL and previous_status != Venue.Status.REBUTTAL:
                recipients = set()
                for paper in venue.papers.all():
                    recipients.add(paper.submitted_by)
                    for author in paper.authors.exclude(user__isnull=True):
                        recipients.add(author.user)
                deadline_note = (
                    f" The rebuttal deadline is {venue.rebuttal_deadline:%b %d, %Y %H:%M}."
                    if venue.rebuttal_deadline else ""
                )
                for recipient in recipients:
                    notify(
                        recipient,
                        "rebuttal_open",
                        f"Rebuttal phase open - {venue}",
                        f"Reviews are now available and the rebuttal phase is open for your submission(s) to "
                        f"{venue}.{deadline_note}",
                        venue=venue,
                    )
            if venue.status == Venue.Status.CLOSED and previous_status != Venue.Status.CLOSED:
                sent, chair_count = send_closeout_archive(venue)
                if not chair_count:
                    messages.warning(request, "Venue closed, but no Chair is assigned - no closeout archive was sent.")
                elif sent:
                    messages.success(request, f"Venue closed. Closeout archive emailed to the Chair ({chair_count}).")
                else:
                    messages.error(request, "Venue closed, but the closeout archive email failed to send - check the logs.")
            messages.success(request, "Venue settings updated.")
            return redirect("venues:detail", slug=venue.slug)
    else:
        form = VenueSettingsForm(instance=venue)

    return render(request, "venues/venue_form.html", {"form": form, "title": f"Settings - {venue}", "venue": venue})


@venue_role_required(check=can_manage_venue_settings)
def venue_tracks(request, slug):
    venue = request.venue
    if request.method == "POST":
        form = TrackForm(request.POST)
        if form.is_valid():
            track = form.save(commit=False)
            track.venue = venue
            track.save()
            messages.success(request, f"Track '{track.name}' added.")
            return redirect("venues:tracks", slug=venue.slug)
    else:
        form = TrackForm()

    tracks = venue.tracks.all()
    return render(request, "venues/venue_tracks.html", {"venue": venue, "tracks": tracks, "form": form})


@venue_role_required(check=can_manage_venue_settings)
def track_delete(request, slug, track_id):
    venue = request.venue
    track = get_object_or_404(Track, pk=track_id, venue=venue)
    if request.method == "POST":
        track.delete()
        messages.success(request, "Track removed.")
    return redirect("venues:tracks", slug=venue.slug)


@venue_role_required(check=can_manage_reviewers)
def venue_roles_manage(request, slug):
    venue = request.venue
    user_can_manage_cochairs = can_manage_cochairs(request.user, venue)
    user_is_chair = is_chair(request.user, venue)

    allowed_roles = [VenueRole.Role.REVIEWER, VenueRole.Role.AUTHOR]
    if user_can_manage_cochairs:
        allowed_roles = [VenueRole.Role.CO_CHAIR] + allowed_roles
    if user_is_chair:
        allowed_roles = [VenueRole.Role.CHAIR] + allowed_roles

    if request.method == "POST":
        form = InviteRoleForm(request.POST, allowed_roles=allowed_roles)
        if form.is_valid():
            role = form.cleaned_data["role"]
            if role == VenueRole.Role.CO_CHAIR and not user_can_manage_cochairs:
                raise PermissionDenied("Only the Chair can appoint Co-Chairs.")
            if role == VenueRole.Role.CHAIR and not user_is_chair:
                raise PermissionDenied("Only a Chair can appoint another Chair.")

            user, created = get_or_invite_user(
                form.cleaned_data["email"],
                request,
                extra_email_context={
                    "venue_name": str(venue),
                    "role_label": VenueRole.Role(role).label,
                    "inviter_name": request.user.display_name(),
                },
            )
            role_obj, role_created = VenueRole.objects.get_or_create(
                venue=venue, user=user, role=role, defaults={"invited_by": request.user}
            )
            if role_created:
                notify(
                    user,
                    "role_granted",
                    f"You are now a {VenueRole.Role(role).label} for {venue}",
                    f"{request.user.display_name()} appointed you as {VenueRole.Role(role).label} for {venue} on Paper Portal.",
                    venue=venue,
                    send_email=not created,
                )
                messages.success(request, f"{user.email} appointed as {VenueRole.Role(role).label}.")
            else:
                messages.info(request, f"{user.email} already has that role.")

            return redirect("venues:roles", slug=venue.slug)
    else:
        form = InviteRoleForm(allowed_roles=allowed_roles)

    roles = venue.roles.select_related("user").all()
    chair_count = sum(1 for r in roles if r.role == VenueRole.Role.CHAIR)
    return render(
        request,
        "venues/venue_roles.html",
        {
            "venue": venue, "roles": roles, "form": form,
            "can_manage_cochairs": user_can_manage_cochairs,
            "user_is_chair": user_is_chair,
            "chair_count": chair_count,
        },
    )


@venue_role_required(check=can_manage_reviewers)
def venue_role_remove(request, slug, role_id):
    venue = request.venue
    role = get_object_or_404(VenueRole, pk=role_id, venue=venue)

    if role.role == VenueRole.Role.CHAIR:
        if not is_chair(request.user, venue):
            raise PermissionDenied("Only a Chair can remove another Chair.")
        remaining_chairs = VenueRole.objects.filter(venue=venue, role=VenueRole.Role.CHAIR).exclude(pk=role.pk).count()
        if remaining_chairs == 0:
            raise PermissionDenied("A venue must always have at least one Chair - appoint another Chair first.")
    if role.role == VenueRole.Role.CO_CHAIR and not can_manage_cochairs(request.user, venue):
        raise PermissionDenied("Only the Chair can remove Co-Chairs.")

    if request.method == "POST":
        notify(
            role.user,
            "role_revoked",
            f"Your {role.get_role_display()} role for {venue} was removed",
            f"{request.user.display_name()} removed your {role.get_role_display()} role for {venue}.",
            venue=venue,
        )
        role.delete()
        messages.success(request, "Role removed.")

    return redirect("venues:roles", slug=venue.slug)
