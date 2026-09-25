from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from accounts.services import get_or_invite_user
from notifications.services import notify

from .forms import InviteRoleForm, TrackForm, VenueForm, VenueSettingsForm
from .models import Track, Venue, VenueRole
from .permissions import (
    can_manage_cochairs,
    can_manage_reviewers,
    can_manage_venue_settings,
    get_roles,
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
@superuser_required
def venue_create(request):
    if request.method == "POST":
        form = VenueForm(request.POST)
        if form.is_valid():
            venue = form.save(commit=False)
            venue.created_by = request.user
            venue.save()

            chair, created = get_or_invite_user(
                form.cleaned_data["chair_email"],
                request,
                extra_email_context={"venue_name": str(venue), "role_label": "Chair"},
            )
            VenueRole.objects.get_or_create(venue=venue, user=chair, role=VenueRole.Role.CHAIR)
            notify(
                chair,
                "role_granted",
                f"You are the Chair of {venue}",
                f"You have been made Chair of {venue} on Paper Portal.",
                venue=venue,
                send_email=not created,  # the invite email already told them; avoid double-send
            )

            messages.success(request, f"{venue} created and {chair.email} invited as Chair.")
            return redirect("venues:detail", slug=venue.slug)
    else:
        form = VenueForm()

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
        form = VenueSettingsForm(request.POST, instance=venue)
        if form.is_valid():
            form.save()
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

    allowed_roles = [VenueRole.Role.REVIEWER, VenueRole.Role.AUTHOR]
    if user_can_manage_cochairs:
        allowed_roles = [VenueRole.Role.CO_CHAIR] + allowed_roles

    if request.method == "POST":
        form = InviteRoleForm(request.POST, allowed_roles=allowed_roles)
        if form.is_valid():
            role = form.cleaned_data["role"]
            if role == VenueRole.Role.CO_CHAIR and not user_can_manage_cochairs:
                raise PermissionDenied("Only the Chair can appoint Co-Chairs.")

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
    return render(
        request,
        "venues/venue_roles.html",
        {"venue": venue, "roles": roles, "form": form, "can_manage_cochairs": user_can_manage_cochairs},
    )


@venue_role_required(check=can_manage_reviewers)
def venue_role_remove(request, slug, role_id):
    venue = request.venue
    role = get_object_or_404(VenueRole, pk=role_id, venue=venue)

    if role.role == VenueRole.Role.CHAIR:
        raise PermissionDenied("Remove the Chair role from the Django admin, not this screen.")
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
