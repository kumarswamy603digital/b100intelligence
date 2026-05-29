"""Django admin for partner models."""
from django.contrib import admin
from .models import ChannelPartner, APIKey, WebhookEndpoint, WebhookEvent, APIUsageLog


@admin.register(ChannelPartner)
class ChannelPartnerAdmin(admin.ModelAdmin):
    list_display = ['name', 'email', 'tier', 'is_active', 'created_at']
    list_filter = ['tier', 'is_active']
    search_fields = ['name', 'email', 'organization']


@admin.register(APIKey)
class APIKeyAdmin(admin.ModelAdmin):
    list_display = ['key_id', 'partner', 'label', 'is_active', 'last_used_at']
    list_filter = ['is_active']
    search_fields = ['partner__name', 'label']


@admin.register(WebhookEndpoint)
class WebhookEndpointAdmin(admin.ModelAdmin):
    list_display = ['partner', 'url', 'is_active', 'created_at']
    list_filter = ['is_active']


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ['endpoint', 'event_type', 'status', 'attempts', 'created_at']
    list_filter = ['status', 'event_type']


@admin.register(APIUsageLog)
class APIUsageLogAdmin(admin.ModelAdmin):
    list_display = ['partner', 'method', 'endpoint', 'status_code',
                    'response_time_ms', 'timestamp']
    list_filter = ['method', 'status_code']
    search_fields = ['partner__name', 'endpoint']
