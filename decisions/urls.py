from django.urls import path

from . import views

app_name = "decisions"

urlpatterns = [
    path("paper/<int:pk>/", views.paper_decision, name="paper_decision"),
]
