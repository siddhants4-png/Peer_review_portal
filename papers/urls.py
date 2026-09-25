from django.urls import path

from . import views

app_name = "papers"

urlpatterns = [
    path("venue/<slug:slug>/submit/", views.paper_submit, name="submit"),
    path("venue/<slug:slug>/", views.venue_paper_list, name="venue_list"),
    path("<int:pk>/", views.paper_detail, name="detail"),
]
