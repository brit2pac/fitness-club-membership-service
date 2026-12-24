from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("users/", include("users.urls")),
    path("plans/", include("plans.urls")),
    path("memberships/", include("memberships.urls")),
    path("payments/", include("payments.urls")),
]
