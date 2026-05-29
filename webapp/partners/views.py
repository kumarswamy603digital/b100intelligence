"""
Channel Partner REST API views.
Secured with HMAC-SHA256 authentication and tiered rate limiting.

Endpoints:
- GET /api/partner/v1/companies/{symbol}/full/
- GET /api/partner/v1/bulk-financials/?symbols=TCS,INFY
- GET /api/partner/v1/screener/
- GET /api/partner/v1/scores/
- GET/POST /api/partner/v1/keys/
- DELETE /api/partner/v1/keys/{key_id}/
- GET/POST/DELETE /api/partner/v1/webhooks/
"""
import uuid
import secrets
import hashlib
import logging
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, throttle_classes
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.db.models import Q, Avg
from drf_spectacular.utils import extend_schema

from webapp.companies.models import (
    DimCompany, FactProfitLoss, FactBalanceSheet,
    FactCashFlow, FactAnalysis, FactMLScores, FactProsCons
)
from webapp.api.serializers import (
    CompanyDetailSerializer, ProfitLossSerializer,
    BalanceSheetSerializer, CashFlowSerializer,
    AnalysisSerializer, HealthScoreSerializer
)
from .authentication import HMACAuthentication
from .throttling import PartnerRateThrottle
from .models import APIKey, WebhookEndpoint, ChannelPartner

logger = logging.getLogger(__name__)

# Common decorators for partner endpoints
PARTNER_AUTH = [HMACAuthentication]
PARTNER_THROTTLE = [PartnerRateThrottle]



@extend_schema(description="Get complete data dump for a single company")
@api_view(['GET'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def company_full(request, symbol):
    """
    Full company data endpoint.
    Returns all financial history, ML scores, pros/cons, and document links.
    """
    company = get_object_or_404(DimCompany, symbol=symbol.upper())

    # Financial data
    pl = FactProfitLoss.objects.filter(company=company).select_related('year').order_by('year__sort_order')
    bs = FactBalanceSheet.objects.filter(company=company).select_related('year').order_by('year__sort_order')
    cf = FactCashFlow.objects.filter(company=company).select_related('year').order_by('year__sort_order')
    analysis = FactAnalysis.objects.filter(company=company)

    # Health scores
    scores = FactMLScores.objects.filter(company=company).order_by('-computed_at')[:5]

    # Pros and cons
    pros = list(company.pros_cons.filter(is_pro=True).values('text', 'source', 'confidence'))
    cons = list(company.pros_cons.filter(is_pro=False).values('text', 'source', 'confidence'))

    return Response({
        'symbol': company.symbol,
        'company_name': company.company_name,
        'sector': company.sector,
        'about': company.about_company,
        'website': company.website,
        'nse_url': company.nse_url,
        'bse_url': company.bse_url,
        'face_value': float(company.face_value) if company.face_value else None,
        'book_value': float(company.book_value) if company.book_value else None,
        'roe': float(company.roe) if company.roe else None,
        'roce': float(company.roce) if company.roce else None,
        'financials': {
            'profit_loss': ProfitLossSerializer(pl, many=True).data,
            'balance_sheet': BalanceSheetSerializer(bs, many=True).data,
            'cash_flow': CashFlowSerializer(cf, many=True).data,
            'analysis': AnalysisSerializer(analysis, many=True).data,
        },
        'health_scores': HealthScoreSerializer(scores, many=True).data,
        'pros': pros,
        'cons': cons,
    })


@extend_schema(description="Get financial data for up to 10 companies in bulk")
@api_view(['GET'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def bulk_financials(request):
    """
    Bulk financials endpoint.
    Accepts ?symbols=TCS,INFY,WIPRO (max 10).
    """
    symbols_param = request.query_params.get('symbols', '')
    symbol_list = [s.strip().upper() for s in symbols_param.split(',') if s.strip()]

    if not symbol_list:
        return Response(
            {'error': 'symbols parameter required (comma-separated)'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if len(symbol_list) > 10:
        return Response(
            {'error': 'Maximum 10 symbols per request'},
            status=status.HTTP_400_BAD_REQUEST
        )

    results = []
    for symbol in symbol_list:
        try:
            company = DimCompany.objects.get(symbol=symbol)
            pl = FactProfitLoss.objects.filter(
                company=company
            ).select_related('year').order_by('year__sort_order')

            results.append({
                'symbol': company.symbol,
                'company_name': company.company_name,
                'sector': company.sector,
                'profit_loss': ProfitLossSerializer(pl, many=True).data,
            })
        except DimCompany.DoesNotExist:
            results.append({'symbol': symbol, 'error': 'Not found'})

    return Response({'count': len(results), 'results': results})



@extend_schema(description="Screener with financial filters (returns JSON)")
@api_view(['GET'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def partner_screener(request):
    """Partner screener endpoint - same filters as website, JSON response."""
    companies = DimCompany.objects.all()

    # Apply filters
    sector = request.query_params.get('sector')
    if sector:
        companies = companies.filter(sector__iexact=sector)

    min_roe = request.query_params.get('min_roe')
    if min_roe:
        companies = companies.filter(roe__gte=float(min_roe))

    max_de = request.query_params.get('max_de')
    if max_de:
        low_de = FactBalanceSheet.objects.filter(
            debt_to_equity__lte=float(max_de)
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=low_de)

    min_score = request.query_params.get('min_score')
    if min_score:
        scored = FactMLScores.objects.filter(
            overall_score__gte=float(min_score)
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=scored)

    health_label = request.query_params.get('health_label')
    if health_label:
        labeled = FactMLScores.objects.filter(
            health_label=health_label.upper()
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=labeled)

    from webapp.api.serializers import CompanyListSerializer
    serializer = CompanyListSerializer(companies, many=True)
    return Response({'count': companies.count(), 'results': serializer.data})


@extend_schema(description="Get latest ML health scores")
@api_view(['GET'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def partner_scores(request):
    """Get latest health scores for all or specified companies."""
    symbols_param = request.query_params.get('symbols', '')

    if symbols_param:
        symbol_list = [s.strip().upper() for s in symbols_param.split(',') if s.strip()]
        scores = FactMLScores.objects.filter(
            company__symbol__in=symbol_list
        ).select_related('company').order_by('-computed_at')
    else:
        scores = FactMLScores.objects.select_related('company').order_by('-computed_at')

    # Deduplicate to latest per company
    seen = set()
    unique = []
    for s in scores:
        if s.company_id not in seen:
            seen.add(s.company_id)
            unique.append(s)

    data = HealthScoreSerializer(unique, many=True).data
    return Response({'count': len(data), 'results': data})



# ============================================================
# API KEY MANAGEMENT
# ============================================================

@api_view(['GET', 'POST'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def api_keys_list(request):
    """
    GET: List all API keys for the authenticated partner.
    POST: Create a new API key (secret shown once).
    """
    partner = getattr(request, 'partner', None)
    if not partner:
        return Response({'error': 'Authentication required'}, status=401)

    if request.method == 'GET':
        keys = partner.api_keys.all()
        data = [{
            'key_id': str(k.key_id),
            'label': k.label,
            'is_active': k.is_active,
            'created_at': k.created_at.isoformat(),
            'last_used_at': k.last_used_at.isoformat() if k.last_used_at else None,
        } for k in keys]
        return Response({'keys': data})

    elif request.method == 'POST':
        label = request.data.get('label', 'Default Key')

        # Generate new key secret
        raw_secret = secrets.token_urlsafe(48)
        secret_hash = hashlib.sha256(raw_secret.encode()).hexdigest()

        api_key = APIKey.objects.create(
            partner=partner,
            key_secret_hash=secret_hash,
            label=label,
        )

        return Response({
            'key_id': str(api_key.key_id),
            'key_secret': raw_secret,  # Shown ONCE only
            'label': label,
            'message': 'Save the key_secret now. It will never be shown again.',
        }, status=status.HTTP_201_CREATED)


@api_view(['DELETE'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def api_key_detail(request, key_id):
    """Delete (deactivate) an API key."""
    partner = getattr(request, 'partner', None)
    if not partner:
        return Response({'error': 'Authentication required'}, status=401)

    try:
        api_key = APIKey.objects.get(key_id=key_id, partner=partner)
    except APIKey.DoesNotExist:
        return Response({'error': 'Key not found'}, status=404)

    api_key.is_active = False
    api_key.save()
    return Response({'message': f'Key {key_id} deactivated'})


# ============================================================
# WEBHOOK MANAGEMENT
# ============================================================

@api_view(['GET', 'POST'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def webhooks_list(request):
    """
    GET: List all webhook subscriptions.
    POST: Create a new webhook subscription.
    """
    partner = getattr(request, 'partner', None)
    if not partner:
        return Response({'error': 'Authentication required'}, status=401)

    if request.method == 'GET':
        webhooks = partner.webhooks.all()
        data = [{
            'id': w.id,
            'url': w.url,
            'events': w.events,
            'is_active': w.is_active,
            'created_at': w.created_at.isoformat(),
        } for w in webhooks]
        return Response({'webhooks': data})

    elif request.method == 'POST':
        url = request.data.get('url')
        events = request.data.get('events', ['score_updated'])

        if not url:
            return Response({'error': 'url is required'}, status=400)

        valid_events = ['score_updated', 'anomaly_flagged']
        events = [e for e in events if e in valid_events]

        webhook_secret = secrets.token_urlsafe(32)

        webhook = WebhookEndpoint.objects.create(
            partner=partner,
            url=url,
            events=events,
            secret=webhook_secret,
        )

        return Response({
            'id': webhook.id,
            'url': webhook.url,
            'events': webhook.events,
            'secret': webhook_secret,
            'message': 'Save the webhook secret. Use it to verify incoming payloads.',
        }, status=status.HTTP_201_CREATED)


@api_view(['DELETE'])
@authentication_classes(PARTNER_AUTH)
@throttle_classes(PARTNER_THROTTLE)
def webhook_detail(request, webhook_id):
    """Delete a webhook subscription."""
    partner = getattr(request, 'partner', None)
    if not partner:
        return Response({'error': 'Authentication required'}, status=401)

    try:
        webhook = WebhookEndpoint.objects.get(id=webhook_id, partner=partner)
    except WebhookEndpoint.DoesNotExist:
        return Response({'error': 'Webhook not found'}, status=404)

    webhook.delete()
    return Response({'message': f'Webhook {webhook_id} deleted'})
