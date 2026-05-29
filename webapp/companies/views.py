"""
Views for the public-facing website.
Pages: Home, Company List, Company Detail, Compare, Screener, Sector Detail
"""
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.db.models import Q, Avg, Count, Max
from django.core.paginator import Paginator
from .models import (
    DimCompany, DimSector, DimYear,
    FactProfitLoss, FactBalanceSheet, FactCashFlow,
    FactMLScores, FactProsCons, FactAnalysis
)


def home(request):
    """
    Home page - entry point for the platform.
    Shows search bar, featured companies, sector overview, live insights.
    """
    # Featured companies (6 random with health scores)
    featured = DimCompany.objects.exclude(
        ml_scores__isnull=True
    ).order_by('?')[:6]

    # Sector overview
    sectors = (
        DimCompany.objects.values('sector')
        .annotate(count=Count('symbol'))
        .order_by('-count')
    )

    # Latest insights (recent pros/cons from ML)
    latest_insights = FactProsCons.objects.filter(
        source='ML'
    ).order_by('-generated_at')[:10]

    # If no ML insights, fall back to manual
    if not latest_insights.exists():
        latest_insights = FactProsCons.objects.order_by('-generated_at')[:10]

    # Summary stats
    total_companies = DimCompany.objects.count()
    avg_score = FactMLScores.objects.values('company').annotate(
        latest=Max('computed_at')
    ).count()

    context = {
        'featured_companies': featured,
        'sectors': sectors,
        'latest_insights': latest_insights,
        'total_companies': total_companies,
        'avg_score': avg_score,
    }
    return render(request, 'companies/home.html', context)



def company_list(request):
    """
    Company list page - all 100 companies sortable and filterable.
    Supports AJAX for dynamic filtering.
    """
    companies = DimCompany.objects.all()

    # Filter by sector
    sector_filter = request.GET.get('sector', '')
    if sector_filter:
        companies = companies.filter(sector=sector_filter)

    # Filter by health label
    health_filter = request.GET.get('health', '')
    if health_filter:
        # Get symbols with this health label
        scored_symbols = FactMLScores.objects.filter(
            health_label=health_filter
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=scored_symbols)

    # Search
    search = request.GET.get('q', '')
    if search:
        companies = companies.filter(
            Q(symbol__icontains=search) |
            Q(company_name__icontains=search)
        )

    # Sorting
    sort_by = request.GET.get('sort', 'symbol')
    valid_sorts = ['symbol', 'company_name', 'sector', '-roe', '-roce']
    if sort_by in valid_sorts:
        companies = companies.order_by(sort_by)

    # Pagination
    paginator = Paginator(companies, 20)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    # Get all sectors for filter sidebar
    all_sectors = DimCompany.objects.values_list(
        'sector', flat=True
    ).distinct().order_by('sector')

    # If AJAX request, return JSON
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        data = [{
            'symbol': c.symbol,
            'company_name': c.company_name,
            'sector': c.sector,
            'roe': float(c.roe) if c.roe else None,
            'health_label': c.health_label,
            'overall_score': c.overall_score,
        } for c in page_obj]
        return JsonResponse({
            'companies': data,
            'has_next': page_obj.has_next(),
            'total': paginator.count,
        })

    context = {
        'page_obj': page_obj,
        'all_sectors': all_sectors,
        'current_sector': sector_filter,
        'current_health': health_filter,
        'search_query': search,
        'sort_by': sort_by,
    }
    return render(request, 'companies/company_list.html', context)



def company_detail(request, symbol):
    """
    Company detail page - comprehensive view of a single company.
    Shows health score, pros/cons, annual reports, Chart.js charts.
    """
    company = get_object_or_404(DimCompany, symbol=symbol.upper())

    # Latest health score
    latest_score = company.ml_scores.order_by('-computed_at').first()

    # Pros and cons
    pros = company.pros_cons.filter(is_pro=True).order_by('-confidence')
    cons = company.pros_cons.filter(is_pro=False).order_by('-confidence')

    # Analysis metrics (CAGR data)
    analysis = company.analysis.all()

    # Get years for this company
    pl_years = company.profit_loss.select_related('year').order_by('year__sort_order')
    bs_years = company.balance_sheets.select_related('year').order_by('year__sort_order')

    context = {
        'company': company,
        'latest_score': latest_score,
        'pros': pros,
        'cons': cons,
        'analysis': analysis,
        'pl_data': pl_years,
        'bs_data': bs_years,
    }
    return render(request, 'companies/company_detail.html', context)


def compare(request):
    """
    Compare page - side by side comparison of 2-4 companies.
    Company selection via AJAX autocomplete.
    """
    # Get selected symbols from query params
    symbols = request.GET.get('symbols', '').split(',')
    symbols = [s.strip().upper() for s in symbols if s.strip()][:4]

    companies = []
    if symbols:
        companies = DimCompany.objects.filter(symbol__in=symbols)

    # All companies for autocomplete
    all_companies = DimCompany.objects.values_list(
        'symbol', 'company_name'
    ).order_by('symbol')

    context = {
        'companies': companies,
        'selected_symbols': symbols,
        'all_companies': list(all_companies),
    }
    return render(request, 'companies/compare.html', context)



def screener(request):
    """
    Screener page - multi-filter form to find companies meeting criteria.
    Filters: ROE, D/E, growth, sector, health label, health score.
    """
    companies = DimCompany.objects.all()
    filters_applied = {}

    # Sector filter
    sector = request.GET.get('sector', '')
    if sector:
        companies = companies.filter(sector=sector)
        filters_applied['sector'] = sector

    # ROE filter
    min_roe = request.GET.get('min_roe', '')
    if min_roe:
        companies = companies.filter(roe__gte=float(min_roe))
        filters_applied['min_roe'] = min_roe

    max_roe = request.GET.get('max_roe', '')
    if max_roe:
        companies = companies.filter(roe__lte=float(max_roe))
        filters_applied['max_roe'] = max_roe

    # Health label filter
    health_label = request.GET.get('health_label', '')
    if health_label:
        scored_symbols = FactMLScores.objects.filter(
            health_label=health_label
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=scored_symbols)
        filters_applied['health_label'] = health_label

    # Min health score
    min_score = request.GET.get('min_score', '')
    if min_score:
        scored_symbols = FactMLScores.objects.filter(
            overall_score__gte=float(min_score)
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=scored_symbols)
        filters_applied['min_score'] = min_score

    # Max D/E ratio
    max_de = request.GET.get('max_de', '')
    if max_de:
        # Get symbols with D/E below threshold (latest year)
        low_de_symbols = FactBalanceSheet.objects.filter(
            debt_to_equity__lte=float(max_de)
        ).values_list('company_id', flat=True).distinct()
        companies = companies.filter(symbol__in=low_de_symbols)
        filters_applied['max_de'] = max_de

    # Pagination
    paginator = Paginator(companies, 20)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    # Sectors for dropdown
    all_sectors = DimCompany.objects.values_list(
        'sector', flat=True
    ).distinct().order_by('sector')

    context = {
        'page_obj': page_obj,
        'all_sectors': all_sectors,
        'filters_applied': filters_applied,
    }
    return render(request, 'companies/screener.html', context)


def sector_detail(request, name):
    """
    Sector detail page - all companies in a sector with stats.
    """
    companies = DimCompany.objects.filter(sector=name).order_by('symbol')

    if not companies.exists():
        # Try case-insensitive
        companies = DimCompany.objects.filter(
            sector__iexact=name
        ).order_by('symbol')

    # Sector averages
    sector_avg = companies.aggregate(
        avg_roe=Avg('roe'),
        avg_roce=Avg('roce'),
        company_count=Count('symbol'),
    )

    context = {
        'sector_name': name,
        'companies': companies,
        'sector_avg': sector_avg,
    }
    return render(request, 'companies/sector_detail.html', context)
