"""URL configuration for B100 Intelligence project."""
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

urlpatterns = [
    # Django Admin
    path('admin/', admin.site.urls),

    # API Documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),

    # Public API (v1)
    path('api/v1/', include('webapp.api.urls')),

    # Channel Partner API
    path('api/partner/v1/', include('webapp.partners.urls')),

    # Custom Admin Dashboard
    path('admin-insights/', include('webapp.admin_insights.urls')),

    # Public Website
    path('', include('webapp.companies.urls')),
]
