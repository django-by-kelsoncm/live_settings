from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/settings/", include("django_runtime_settings.urls")),
]
