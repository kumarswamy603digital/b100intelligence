"""
Celery tasks for webhook delivery to channel partners.
Implements exponential backoff retry (1, 2, 4, 8, 16 minutes).
"""
import hmac
import hashlib
import json
import logging
import requests
from celery import shared_task
from django.utils import timezone

logger = logging.getLogger(__name__)

MAX_RETRIES = 5
RETRY_DELAYS = [60, 120, 240, 480, 960]  # 1, 2, 4, 8, 16 minutes


@shared_task(bind=True, max_retries=MAX_RETRIES)
def send_webhook_event(self, event_type: str, payload: dict):
    """
    Send webhook event to all subscribed partners.
    
    Args:
        event_type: 'score_updated' or 'anomaly_flagged'
        payload: Event data dict
    """
    from .models import WebhookEndpoint, WebhookEvent

    endpoints = WebhookEndpoint.objects.filter(
        is_active=True,
        events__contains=[event_type]
    ).select_related('partner')

    for endpoint in endpoints:
        deliver_webhook.delay(endpoint.id, event_type, payload)


@shared_task(bind=True, max_retries=MAX_RETRIES)
def deliver_webhook(self, endpoint_id: int, event_type: str, payload: dict):
    """
    Deliver a single webhook to an endpoint with retry logic.
    Signs the payload with HMAC-SHA256 for verification.
    """
    from .models import WebhookEndpoint, WebhookEvent

    try:
        endpoint = WebhookEndpoint.objects.get(id=endpoint_id)
    except WebhookEndpoint.DoesNotExist:
        logger.error(f"Webhook endpoint {endpoint_id} not found")
        return

    # Create event record
    event = WebhookEvent.objects.create(
        endpoint=endpoint,
        event_type=event_type,
        payload=payload,
        status='PENDING',
    )

    # Build request body
    body = json.dumps({
        'event': event_type,
        'data': payload,
        'timestamp': timezone.now().isoformat(),
    })

    # Sign the payload
    signature = hmac.new(
        endpoint.secret.encode('utf-8'),
        body.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()

    headers = {
        'Content-Type': 'application/json',
        'X-Bluestock-Signature': signature,
        'X-Bluestock-Event': event_type,
    }

    try:
        response = requests.post(
            endpoint.url,
            data=body,
            headers=headers,
            timeout=10,
        )

        event.attempts += 1
        event.last_attempt_at = timezone.now()
        event.response_status_code = response.status_code

        if 200 <= response.status_code < 300:
            event.status = 'SUCCESS'
            event.save()
            logger.info(f"Webhook delivered: {endpoint.url} ({event_type})")
        else:
            event.status = 'FAILED'
            event.response_body = response.text[:500]
            event.save()
            raise Exception(f"HTTP {response.status_code}")

    except Exception as exc:
        event.attempts += 1
        event.last_attempt_at = timezone.now()
        event.status = 'RETRYING' if self.request.retries < MAX_RETRIES else 'FAILED'
        event.error_message = str(exc)[:500]
        event.save()

        if self.request.retries < MAX_RETRIES:
            retry_delay = RETRY_DELAYS[self.request.retries]
            logger.warning(
                f"Webhook delivery failed, retrying in {retry_delay}s: "
                f"{endpoint.url} - {exc}"
            )
            raise self.retry(exc=exc, countdown=retry_delay)
        else:
            logger.error(
                f"Webhook delivery permanently failed after {MAX_RETRIES} retries: "
                f"{endpoint.url}"
            )
