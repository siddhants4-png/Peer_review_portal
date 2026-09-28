from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("core.urls")),
    path("venues/", include("venues.urls")),
    path("papers/", include("papers.urls")),
    path("reviews/", include("reviews.urls")),
    path("decisions/", include("decisions.urls")),
    path("notifications/", include("notifications.urls")),
    path("rebuttals/", include("rebuttals.urls")),
    path("discussions/", include("discussions.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
