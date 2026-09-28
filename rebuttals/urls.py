from django.urls import path

from . import views

app_name = "rebuttals"

urlpatterns = [
    path("paper/<int:pk>/", views.rebuttal_edit, name="edit"),
]
