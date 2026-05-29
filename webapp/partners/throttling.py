"""
Custom rate limiting for Channel Partner API.
Implements tiered rate limits using Redis counters.

Tiers:
- BASIC: 10 req/min, 100/hour, 500/day
- PRO: 60 req/min, 1000/hour, 10,000/day
- ENTERPRISE: 300 req/min, 10,000/hour, unlimited/day
"""
import time
import logging
from rest_framework.throttling import BaseThrottle
from django.core.cache import cache

logger = logging.getLogger(__name__)

# Rate limits per tier
TIER_LIMITS = {
    'BASIC': {
        'per_minute': 10,
        'per_hour': 100,
        'per_day': 500,
    },
    'PRO': {
        'per_minute': 60,
        'per_hour': 1000,
        'per_day': 10000,
    },
    'ENTERPRISE': {
        'per_minute': 300,
        'per_hour': 10000,
        'per_day': None,  # Unlimited
    },
}

# Window durations in seconds
WINDOWS = {
    'per_minute': 60,
    'per_hour': 3600,
    'per_day': 86400,
}


class PartnerRateThrottle(BaseThrottle):
    """
    Custom throttle class that enforces tiered rate limits.
    Uses Redis sliding window counters.
    """

    def allow_request(self, request, view):
        # Only throttle authenticated partner requests
        partner = getattr(request, 'partner', None)
        if not partner:
            return True  # No partner = no throttle (shouldn't reach here)

        tier = partner.tier
        limits = TIER_LIMITS.get(tier, TIER_LIMITS['BASIC'])

        partner_id = str(partner.id)
        now = int(time.time())

        # Check each window
        for window_name, limit in limits.items():
            if limit is None:
                continue  # Unlimited for this window

            window_seconds = WINDOWS[window_name]
            cache_key = f"ratelimit:{partner_id}:{window_name}:{now // window_seconds}"

            # Get current count
            current_count = cache.get(cache_key, 0)

            if current_count >= limit:
                # Rate limited
                self.wait_time = window_seconds - (now % window_seconds)
                self.limit = limit
                self.window = window_name
                self.remaining = 0
                logger.warning(
                    f"Rate limit exceeded: partner={partner.name}, "
                    f"tier={tier}, window={window_name}, "
                    f"count={current_count}/{limit}"
                )
                return False

        # All windows OK - increment counters
        for window_name, limit in limits.items():
            if limit is None:
                continue
            window_seconds = WINDOWS[window_name]
            cache_key = f"ratelimit:{partner_id}:{window_name}:{now // window_seconds}"
            try:
                new_count = cache.get(cache_key, 0) + 1
                cache.set(cache_key, new_count, timeout=window_seconds)
            except Exception as e:
                logger.error(f"Rate limit cache error: {e}")

        return True

    def wait(self):
        """Return seconds to wait before next request is allowed."""
        return getattr(self, 'wait_time', 60)

    def get_headers(self, request):
        """Return rate limit headers for the response."""
        partner = getattr(request, 'partner', None)
        if not partner:
            return {}

        tier = partner.tier
        limits = TIER_LIMITS.get(tier, TIER_LIMITS['BASIC'])
        partner_id = str(partner.id)
        now = int(time.time())

        headers = {'X-RateLimit-Tier': tier}

        for window_name, limit in limits.items():
            if limit is None:
                continue
            window_seconds = WINDOWS[window_name]
            cache_key = f"ratelimit:{partner_id}:{window_name}:{now // window_seconds}"
            current = cache.get(cache_key, 0)
            remaining = max(0, limit - current)
            headers[f'X-RateLimit-{window_name.replace("_", "-").title()}'] = str(limit)
            headers[f'X-RateLimit-Remaining-{window_name.replace("_", "-").title()}'] = str(remaining)

        return headers
