"""
Models for the Channel Partner API system.
Includes: Partner profiles, API keys, rate limits, webhooks, usage logs.
"""
import uuid
from django.db import models
from django.utils import timezone


class ChannelPartner(models.Model):
    """A registered channel partner organization."""
    TIER_CHOICES = [
        ('BASIC', 'Basic - 10 req/min, 500/day'),
        ('PRO', 'Pro - 60 req/min, 10,000/day'),
        ('ENTERPRISE', 'Enterprise - 300 req/min, unlimited'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    organization = models.CharField(max_length=255, blank=True)
    tier = models.CharField(max_length=20, choices=TIER_CHOICES, default='BASIC')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Channel Partner'
        verbose_name_plural = 'Channel Partners'

    def __str__(self):
        return f"{self.name} ({self.tier})"

    @property
    def rate_limits(self):
        """Return rate limits based on tier."""
        limits = {
            'BASIC': {'per_minute': 10, 'per_hour': 100, 'per_day': 500},
            'PRO': {'per_minute': 60, 'per_hour': 1000, 'per_day': 10000},
            'ENTERPRISE': {'per_minute': 300, 'per_hour': 10000, 'per_day': None},
        }
        return limits.get(self.tier, limits['BASIC'])



class APIKey(models.Model):
    """API key pair for HMAC authentication."""
    key_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    partner = models.ForeignKey(ChannelPartner, on_delete=models.CASCADE,
                                related_name='api_keys')
    key_secret_hash = models.CharField(max_length=255)  # bcrypt hash
    label = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'API Key'
        verbose_name_plural = 'API Keys'

    def __str__(self):
        return f"{self.partner.name} - {self.key_id}"

    @property
    def is_expired(self):
        if self.expires_at:
            return timezone.now() > self.expires_at
        return False

    def update_last_used(self):
        self.last_used_at = timezone.now()
        self.save(update_fields=['last_used_at'])


class WebhookEndpoint(models.Model):
    """Webhook subscription for a channel partner."""
    EVENT_CHOICES = [
        ('score_updated', 'Health Score Updated'),
        ('anomaly_flagged', 'Anomaly Flagged'),
    ]

    id = models.AutoField(primary_key=True)
    partner = models.ForeignKey(ChannelPartner, on_delete=models.CASCADE,
                                related_name='webhooks')
    url = models.URLField(max_length=500)
    events = models.JSONField(default=list)  # List of event types subscribed to
    secret = models.CharField(max_length=255)  # For signing webhook payloads
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Webhook Endpoint'
        verbose_name_plural = 'Webhook Endpoints'

    def __str__(self):
        return f"{self.partner.name} -> {self.url}"


class WebhookEvent(models.Model):
    """Log of webhook delivery attempts."""
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('SUCCESS', 'Delivered'),
        ('FAILED', 'Failed'),
        ('RETRYING', 'Retrying'),
    ]

    id = models.AutoField(primary_key=True)
    endpoint = models.ForeignKey(WebhookEndpoint, on_delete=models.CASCADE,
                                 related_name='events')
    event_type = models.CharField(max_length=50)
    payload = models.JSONField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    attempts = models.IntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True)
    response_status_code = models.IntegerField(null=True)
    response_body = models.TextField(blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Webhook Event'
        verbose_name_plural = 'Webhook Events'

    def __str__(self):
        return f"{self.event_type} -> {self.endpoint.url} ({self.status})"



class APIUsageLog(models.Model):
    """Log of every API request for analytics and quota enforcement."""
    id = models.AutoField(primary_key=True)
    api_key = models.ForeignKey(APIKey, on_delete=models.SET_NULL, null=True,
                                related_name='usage_logs')
    partner = models.ForeignKey(ChannelPartner, on_delete=models.SET_NULL,
                                null=True, related_name='usage_logs')
    endpoint = models.CharField(max_length=255)
    method = models.CharField(max_length=10)
    status_code = models.IntegerField()
    response_time_ms = models.IntegerField()
    ip_address = models.GenericIPAddressField(null=True)
    request_size = models.IntegerField(default=0)
    response_size = models.IntegerField(default=0)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = 'API Usage Log'
        verbose_name_plural = 'API Usage Logs'
        indexes = [
            models.Index(fields=['partner', 'timestamp']),
            models.Index(fields=['endpoint', 'timestamp']),
            models.Index(fields=['api_key', 'timestamp']),
        ]

    def __str__(self):
        return f"{self.partner} - {self.method} {self.endpoint} ({self.status_code})"
