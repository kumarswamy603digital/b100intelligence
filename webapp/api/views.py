"""
Public API views (v1).
Serves data for the website charts and public consumption.
"""
from rest_framework import viewsets, status
from rest_framework.decorators import api_view, action
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django.db.models import Q, Avg, Max
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter

from webapp.companies.models import (
    DimCompany, DimSector, DimYear,
    FactProfitLoss, FactBalanceSheet, FactCashFlow,
    FactAnalysis, FactMLScores, FactProsCons
)
from .serializers import (
    CompanyListSerializer, CompanyDetailSerializer,
    ProfitLossSerializer, BalanceSheetSerializer,
    CashFlowSerializer, AnalysisSerializer,
    HealthScoreSerializer, SectorSerializer
)


class CompanyViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for company data - list and retrieve."""
    queryset = DimCompany.objects.all()
    lookup_field = 'symbol'

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return CompanyDetailSerializer
        return CompanyListSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        # Filter by sector
        sector = self.request.query_params.get('sector')
        if sector:
            qs = qs.filter(sector__iexact=sector)
        # Search
        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(symbol__icontains=search) |
                Q(company_name__icontains=search)
            )
        return qs

    @action(detail=True, methods=['get'])
    def financials(self, request, symbol=None):
        """Get all financial data for a company."""
        company = self.get_object()
        pl = FactProfitLoss.objects.filter(
            company=company
        ).select_related('year').order_by('year__sort_order')
        bs = FactBalanceSheet.objects.filter(
            company=company
        ).select_related('year').order_by('year__sort_order')
        cf = FactCashFlow.objects.filter(
            company=company
        ).select_related('year').order_by('year__sort_order')

        return Response({
            'symbol': company.symbol,
            'profit_loss': ProfitLossSerializer(pl, many=True).data,
            'balance_sheet': BalanceSheetSerializer(bs, many=True).data,
            'cash_flow': CashFlowSerializer(cf, many=True).data,
        })



@extend_schema(
    description="Get chart data for a company (used by Chart.js on the detail page)",
    parameters=[OpenApiParameter('symbol', str, description='Company symbol')]
)
@api_view(['GET'])
def company_charts(request, symbol):
    """
    Return pre-formatted chart data for a company.
    Used by Chart.js on the company detail page.
    """
    company = get_object_or_404(DimCompany, symbol=symbol.upper())

    # P&L chart data
    pl_data = FactProfitLoss.objects.filter(
        company=company, year__is_ttm=False
    ).select_related('year').order_by('year__sort_order')

    # Balance sheet chart data
    bs_data = FactBalanceSheet.objects.filter(
        company=company, year__is_ttm=False
    ).select_related('year').order_by('year__sort_order')

    # Cash flow chart data
    cf_data = FactCashFlow.objects.filter(
        company=company, year__is_ttm=False
    ).select_related('year').order_by('year__sort_order')

    response = {}

    # Revenue & Profit
    if pl_data.exists():
        response['revenue_profit'] = {
            'labels': [d.year.year_label for d in pl_data],
            'sales': [float(d.sales) if d.sales else 0 for d in pl_data],
            'net_profit': [float(d.net_profit) if d.net_profit else 0 for d in pl_data],
            'opm_pct': [float(d.opm_pct) if d.opm_pct else 0 for d in pl_data],
        }

    # Balance Sheet
    if bs_data.exists():
        response['balance_sheet'] = {
            'labels': [d.year.year_label for d in bs_data],
            'equity': [
                float((d.equity_capital or 0) + (d.reserves or 0))
                for d in bs_data
            ],
            'borrowings': [float(d.borrowings) if d.borrowings else 0 for d in bs_data],
            'other': [float(d.other_liabilities) if d.other_liabilities else 0 for d in bs_data],
        }

    # Cash Flow
    if cf_data.exists():
        response['cash_flow'] = {
            'labels': [d.year.year_label for d in cf_data],
            'operating': [float(d.operating_activity) if d.operating_activity else 0 for d in cf_data],
            'investing': [float(d.investing_activity) if d.investing_activity else 0 for d in cf_data],
            'financing': [float(d.financing_activity) if d.financing_activity else 0 for d in cf_data],
        }

    # EPS & Dividend
    if pl_data.exists():
        response['eps_dividend'] = {
            'labels': [d.year.year_label for d in pl_data],
            'eps': [float(d.eps) if d.eps else 0 for d in pl_data],
            'dividend': [float(d.dividend_payout_pct) if d.dividend_payout_pct else 0 for d in pl_data],
        }

    return Response(response)


@api_view(['GET'])
def company_financials(request, symbol):
    """Get complete financial data for a company."""
    company = get_object_or_404(DimCompany, symbol=symbol.upper())

    pl = FactProfitLoss.objects.filter(company=company).select_related('year').order_by('year__sort_order')
    bs = FactBalanceSheet.objects.filter(company=company).select_related('year').order_by('year__sort_order')
    cf = FactCashFlow.objects.filter(company=company).select_related('year').order_by('year__sort_order')
    analysis = FactAnalysis.objects.filter(company=company)

    return Response({
        'symbol': company.symbol,
        'company_name': company.company_name,
        'sector': company.sector,
        'profit_loss': ProfitLossSerializer(pl, many=True).data,
        'balance_sheet': BalanceSheetSerializer(bs, many=True).data,
        'cash_flow': CashFlowSerializer(cf, many=True).data,
        'analysis': AnalysisSerializer(analysis, many=True).data,
    })



@extend_schema(
    description="Screen companies by financial criteria",
    parameters=[
        OpenApiParameter('sector', str, required=False),
        OpenApiParameter('min_roe', float, required=False),
        OpenApiParameter('max_de', float, required=False),
        OpenApiParameter('min_score', float, required=False),
        OpenApiParameter('health_label', str, required=False),
    ]
)
@api_view(['GET'])
def screener_api(request):
    """
    Screener endpoint - filter companies by financial criteria.
    Returns paginated results.
    """
    companies = DimCompany.objects.all()

    # Apply filters using Q objects
    sector = request.query_params.get('sector')
    if sector:
        companies = companies.filter(sector__iexact=sector)

    min_roe = request.query_params.get('min_roe')
    if min_roe:
        companies = companies.filter(roe__gte=float(min_roe))

    max_roe = request.query_params.get('max_roe')
    if max_roe:
        companies = companies.filter(roe__lte=float(max_roe))

    max_de = request.query_params.get('max_de')
    if max_de:
        low_de_symbols = FactBalanceSheet.objects.filter(
            debt_to_equity__lte=float(max_de)
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=low_de_symbols)

    min_score = request.query_params.get('min_score')
    if min_score:
        scored_symbols = FactMLScores.objects.filter(
            overall_score__gte=float(min_score)
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=scored_symbols)

    health_label = request.query_params.get('health_label')
    if health_label:
        labeled_symbols = FactMLScores.objects.filter(
            health_label=health_label.upper()
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=labeled_symbols)

    serializer = CompanyListSerializer(companies, many=True)
    return Response({
        'count': companies.count(),
        'results': serializer.data,
    })


@api_view(['GET'])
def sector_list(request):
    """List all sectors with company count."""
    sectors = DimSector.objects.all()
    data = []
    for sector in sectors:
        count = DimCompany.objects.filter(sector=sector.sector_name).count()
        data.append({
            'sector_name': sector.sector_name,
            'sector_code': sector.sector_code,
            'company_count': count,
        })
    return Response(data)


@api_view(['GET'])
def sector_detail_api(request, name):
    """Get sector details with all companies."""
    companies = DimCompany.objects.filter(sector__iexact=name)
    if not companies.exists():
        return Response({'error': 'Sector not found'}, status=404)

    avg_metrics = companies.aggregate(
        avg_roe=Avg('roe'), avg_roce=Avg('roce')
    )

    return Response({
        'sector_name': name,
        'company_count': companies.count(),
        'avg_roe': float(avg_metrics['avg_roe']) if avg_metrics['avg_roe'] else None,
        'avg_roce': float(avg_metrics['avg_roce']) if avg_metrics['avg_roce'] else None,
        'companies': CompanyListSerializer(companies, many=True).data,
    })


@api_view(['GET'])
def health_scores(request):
    """Get latest health scores for all or specified companies."""
    symbols = request.query_params.get('symbols')

    if symbols:
        symbol_list = [s.strip().upper() for s in symbols.split(',')]
        scores = FactMLScores.objects.filter(
            company__symbol__in=symbol_list
        ).select_related('company').order_by('company', '-computed_at').distinct('company')
    else:
        scores = FactMLScores.objects.select_related('company').order_by(
            'company', '-computed_at'
        ).distinct('company')

    # Fallback if distinct on field not supported (SQLite)
    try:
        data = HealthScoreSerializer(scores, many=True).data
    except Exception:
        # Manual dedup
        seen = set()
        unique_scores = []
        for s in FactMLScores.objects.select_related('company').order_by('-computed_at'):
            if s.company_id not in seen:
                seen.add(s.company_id)
                unique_scores.append(s)
        data = HealthScoreSerializer(unique_scores, many=True).data

    return Response({'count': len(data), 'results': data})


@api_view(['GET'])
def compare_api(request):
    """Compare multiple companies side by side."""
    symbols = request.query_params.get('symbols', '')
    symbol_list = [s.strip().upper() for s in symbols.split(',') if s.strip()][:4]

    if not symbol_list:
        return Response({'error': 'Provide symbols parameter (comma-separated, max 4)'},
                        status=status.HTTP_400_BAD_REQUEST)

    companies = DimCompany.objects.filter(symbol__in=symbol_list)
    return Response({
        'companies': CompanyDetailSerializer(companies, many=True).data,
    })
