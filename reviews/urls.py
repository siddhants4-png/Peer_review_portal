from django.urls import path

from . import views

app_name = "reviews"

urlpatterns = [
    path("venue/<slug:slug>/bids/", views.bid_list, name="bid_list"),
    path("venue/<slug:slug>/bids/<int:paper_id>/set/", views.bid_set, name="bid_set"),
    path("venue/<slug:slug>/bids/<int:paper_id>/coi/", views.coi_toggle, name="coi_toggle"),
    path("venue/<slug:slug>/assign/", views.assign_venue, name="assign"),
    path("venue/<slug:slug>/my-assignments/", views.my_assignments, name="my_assignments"),
    path("paper/<int:pk>/assign/", views.assign_paper, name="assign_paper"),
    path("paper/<int:pk>/assign/<int:reviewer_id>/toggle/", views.assign_toggle, name="assign_toggle"),
    path("assignment/<int:assignment_id>/", views.review_form, name="review_form"),
]
