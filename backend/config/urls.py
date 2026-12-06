from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls_auth")),
    path("api/organizations/", include("apps.organizations.urls")),
    path("api/users/", include("apps.accounts.urls")),
    path("api/sources/", include("apps.sources.urls")),
    path("api/catalog/", include("apps.catalog.urls")),
    path("api/profiling/", include("apps.profiling.urls")),
    path("api/quality/", include("apps.quality.urls")),
    path("api/lineage/", include("apps.lineage.urls")),
    path("api/pipelines/", include("apps.pipelines.urls")),
    path("api/governance/", include("apps.governance.urls")),
    path("api/alerts/", include("apps.alerts.urls")),
    path("api/audit/", include("apps.audit.urls")),
    path("api/analytics/", include("apps.analytics.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
