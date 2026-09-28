from django.urls import path

from . import views

app_name = "discussions"

urlpatterns = [
    path("paper/<int:pk>/comment/", views.add_comment, name="add_comment"),
]
