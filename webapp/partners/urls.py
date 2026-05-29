"""URL configuration for the Channel Partner API."""
from django.urls import path
from . import views

app_name = 'partners'

urlpatterns = [
    # Company data endpoints
    path('companies/<str:symbol>/full/', views.company_full, name='company_full'),
    path('bulk-financials/', views.bulk_financials, name='bulk_financials'),
    path('screener/', views.partner_screener, name='screener'),
    path('scores/', views.partner_scores, name='scores'),

    # API key management
    path('keys/', views.api_keys_list, name='api_keys_list'),
    path('keys/<str:key_id>/', views.api_key_detail, name='api_key_detail'),

    # Webhook management
    path('webhooks/', views.webhooks_list, name='webhooks_list'),
    path('webhooks/<int:webhook_id>/', views.webhook_detail, name='webhook_detail'),
]
