from django.contrib import admin
from django.urls import include, path
from talent import website_analytics
from talent.admin import protected_admin_login

urlpatterns = [
    path(
        "admin/website-analytics/",
        admin.site.admin_view(website_analytics.dashboard),
        name="website-analytics",
    ),
    path(
        "admin/website-analytics/data/",
        admin.site.admin_view(website_analytics.data),
        name="website-analytics-data",
    ),
    path("admin/login/", protected_admin_login),
    path("admin/", admin.site.urls),
    path("api/v1/", include("talent.urls")),
]
