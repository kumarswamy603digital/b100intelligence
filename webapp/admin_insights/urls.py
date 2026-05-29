"""URL configuration for the custom admin dashboard."""
from django.urls import path
from . import views

app_name = 'admin_insights'

urlpatterns = [
    path('', views.executive_summary, name='executive_summary'),
    path('health-monitor/', views.health_monitor, name='health_monitor'),
    path('anomalies/', views.anomalies, name='anomalies'),
    path('data-quality/', views.data_quality, name='data_quality'),
    path('api-management/', views.api_management, name='api_management'),
    path('api-usage/', views.api_usage, name='api_usage'),
    path('webhooks/', views.webhooks_admin, name='webhooks'),
    path('bulk-import/', views.bulk_import, name='bulk_import'),
    path('celery-monitor/', views.celery_monitor, name='celery_monitor'),
]
