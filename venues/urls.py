from django.urls import path

from . import views

app_name = "venues"

urlpatterns = [
    path("", views.venue_list, name="list"),
    path("new/", views.venue_create, name="create"),
    path("<slug:slug>/", views.venue_detail, name="detail"),
    path("<slug:slug>/settings/", views.venue_settings, name="settings"),
    path("<slug:slug>/tracks/", views.venue_tracks, name="tracks"),
    path("<slug:slug>/tracks/<int:track_id>/delete/", views.track_delete, name="track_delete"),
    path("<slug:slug>/roles/", views.venue_roles_manage, name="roles"),
    path("<slug:slug>/roles/<int:role_id>/remove/", views.venue_role_remove, name="role_remove"),
]
