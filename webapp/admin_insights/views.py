"""
Custom Admin Dashboard views at /admin-insights/.
Accessible only to staff users. 9 pages covering operational picture.

Pages:
1. Executive Summary - KPIs, sector distribution
2. Health Monitor - Color-coded company health table
3. Anomalies - Flagged anomaly list
4. Data Quality - Company x Year completeness matrix
5. API Management - Partner management
6. API Usage Analytics - Call volume, endpoint breakdown
7. Webhooks - Delivery status and logs
8. Bulk Import - CSV upload for financial data
9. Celery Monitor - Task status and manual triggers
"""
from django.shortcuts import render, redirect
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Avg, Q, Max, Sum
from django.utils import timezone
from datetime import timedelta

from webapp.companies.models import (
    DimCompany, DimYear, DimSector, FactProfitLoss,
    FactBalanceSheet, FactCashFlow, FactMLScores, FactProsCons
)
from webapp.partners.models import (
    ChannelPartner, APIKey, WebhookEndpoint, WebhookEvent, APIUsageLog
)


@staff_member_required
def executive_summary(request):
    """
    Executive Summary page - KPI cards, sector distribution.
    """
    total_companies = DimCompany.objects.count()

    # Health distribution
    health_dist = {}
    latest_scores = FactMLScores.objects.values('company').annotate(
        latest=Max('computed_at')
    )
    for label in ['EXCELLENT', 'GOOD', 'AVERAGE', 'WEAK', 'POOR']:
        health_dist[label] = FactMLScores.objects.filter(
            health_label=label
        ).values('company').distinct().count()

    # Average health score
    avg_score = FactMLScores.objects.aggregate(avg=Avg('overall_score'))['avg']

    # Sector distribution
    sectors = (
        DimCompany.objects.values('sector')
        .annotate(count=Count('symbol'))
        .order_by('-count')
    )

    # Data coverage
    total_pl_rows = FactProfitLoss.objects.count()
    total_bs_rows = FactBalanceSheet.objects.count()
    total_cf_rows = FactCashFlow.objects.count()

    context = {
        'total_companies': total_companies,
        'health_dist': health_dist,
        'avg_score': avg_score,
        'sectors': sectors,
        'total_pl_rows': total_pl_rows,
        'total_bs_rows': total_bs_rows,
        'total_cf_rows': total_cf_rows,
    }
    return render(request, 'admin_insights/executive_summary.html', context)



@staff_member_required
def health_monitor(request):
    """Health Monitor - all companies with color-coded health status."""
    companies = DimCompany.objects.all().order_by('symbol')

    # Get latest score for each company
    company_scores = []
    for company in companies:
        score = company.ml_scores.order_by('-computed_at').first()
        company_scores.append({
            'company': company,
            'score': score,
            'label': score.health_label if score else 'N/A',
            'overall': float(score.overall_score) if score and score.overall_score else 0,
        })

    # Sort by score descending
    company_scores.sort(key=lambda x: x['overall'], reverse=True)

    context = {'company_scores': company_scores}
    return render(request, 'admin_insights/health_monitor.html', context)


@staff_member_required
def anomalies(request):
    """Anomalies page - flagged financial anomalies from ML engine."""
    # For now, show companies with extreme values
    # In production, this reads from an anomalies table
    anomaly_list = []

    # Find extreme D/E ratios
    extreme_de = FactBalanceSheet.objects.filter(
        debt_to_equity__gt=5
    ).select_related('company', 'year').order_by('-debt_to_equity')[:20]

    for item in extreme_de:
        anomaly_list.append({
            'company': item.company,
            'year': item.year.year_label,
            'metric': 'Debt-to-Equity',
            'value': float(item.debt_to_equity),
            'severity': 'HIGH' if item.debt_to_equity > 10 else 'MEDIUM',
            'reviewed': False,
        })

    # Find negative net profit for typically profitable companies
    negative_profit = FactProfitLoss.objects.filter(
        net_profit__lt=0,
        company__sector__in=['IT', 'FMCG', 'Banking']
    ).select_related('company', 'year').order_by('net_profit')[:20]

    for item in negative_profit:
        anomaly_list.append({
            'company': item.company,
            'year': item.year.year_label,
            'metric': 'Net Profit (Loss)',
            'value': float(item.net_profit),
            'severity': 'HIGH',
            'reviewed': False,
        })

    context = {'anomalies': anomaly_list}
    return render(request, 'admin_insights/anomalies.html', context)


@staff_member_required
def data_quality(request):
    """Data Quality page - company x year completeness matrix."""
    companies = DimCompany.objects.all().order_by('symbol')[:50]  # Limit for display
    years = DimYear.objects.filter(is_ttm=False).order_by('sort_order')

    # Build matrix: which companies have data for which years
    matrix = []
    for company in companies:
        row = {'company': company, 'years': []}
        pl_years = set(
            FactProfitLoss.objects.filter(company=company)
            .values_list('year__year_label', flat=True)
        )
        for year in years:
            row['years'].append({
                'year': year,
                'has_data': year.year_label in pl_years,
            })
        matrix.append(row)

    context = {'matrix': matrix, 'years': years}
    return render(request, 'admin_insights/data_quality.html', context)



@staff_member_required
def api_management(request):
    """API Management - partner list, keys, tiers."""
    partners = ChannelPartner.objects.annotate(
        key_count=Count('api_keys', filter=Q(api_keys__is_active=True)),
    ).order_by('-created_at')

    # Monthly usage per partner
    thirty_days_ago = timezone.now() - timedelta(days=30)
    for partner in partners:
        partner.monthly_usage = APIUsageLog.objects.filter(
            partner=partner, timestamp__gte=thirty_days_ago
        ).count()

    context = {'partners': partners}
    return render(request, 'admin_insights/api_management.html', context)


@staff_member_required
def api_usage(request):
    """API Usage Analytics - call volume, endpoint breakdown, response times."""
    thirty_days_ago = timezone.now() - timedelta(days=30)

    # Total calls last 30 days
    total_calls = APIUsageLog.objects.filter(timestamp__gte=thirty_days_ago).count()

    # Daily breakdown (last 30 days)
    daily_calls = (
        APIUsageLog.objects.filter(timestamp__gte=thirty_days_ago)
        .extra({'day': "date(timestamp)"})
        .values('day')
        .annotate(count=Count('id'))
        .order_by('day')
    ) if total_calls > 0 else []

    # Endpoint breakdown
    endpoint_breakdown = (
        APIUsageLog.objects.filter(timestamp__gte=thirty_days_ago)
        .values('endpoint')
        .annotate(count=Count('id'))
        .order_by('-count')[:10]
    )

    # Partner breakdown
    partner_breakdown = (
        APIUsageLog.objects.filter(timestamp__gte=thirty_days_ago)
        .values('partner__name')
        .annotate(count=Count('id'))
        .order_by('-count')[:10]
    )

    # Response time stats
    avg_response = APIUsageLog.objects.filter(
        timestamp__gte=thirty_days_ago
    ).aggregate(
        avg_ms=Avg('response_time_ms'),
    )

    context = {
        'total_calls': total_calls,
        'daily_calls': list(daily_calls),
        'endpoint_breakdown': endpoint_breakdown,
        'partner_breakdown': partner_breakdown,
        'avg_response_ms': avg_response.get('avg_ms'),
    }
    return render(request, 'admin_insights/api_usage.html', context)


@staff_member_required
def webhooks_admin(request):
    """Webhooks admin - all endpoints, delivery status, logs."""
    endpoints = WebhookEndpoint.objects.select_related('partner').all()

    # Recent events
    recent_events = WebhookEvent.objects.select_related(
        'endpoint', 'endpoint__partner'
    ).order_by('-created_at')[:50]

    # Success rate last 7 days
    seven_days_ago = timezone.now() - timedelta(days=7)
    total_events = WebhookEvent.objects.filter(created_at__gte=seven_days_ago).count()
    successful_events = WebhookEvent.objects.filter(
        created_at__gte=seven_days_ago, status='SUCCESS'
    ).count()
    success_rate = (successful_events / total_events * 100) if total_events > 0 else 0

    context = {
        'endpoints': endpoints,
        'recent_events': recent_events,
        'success_rate': success_rate,
        'total_events_7d': total_events,
    }
    return render(request, 'admin_insights/webhooks.html', context)



@staff_member_required
def bulk_import(request):
    """Bulk Import page - upload CSV to update financial tables."""
    message = None
    errors = []

    if request.method == 'POST':
        csv_file = request.FILES.get('csv_file')
        table_type = request.POST.get('table_type', 'profitandloss')
        symbol = request.POST.get('symbol', '').strip().upper()

        if not csv_file:
            errors.append('No file uploaded')
        elif not symbol:
            errors.append('Company symbol is required')
        elif not csv_file.name.endswith('.csv'):
            errors.append('File must be a CSV')
        else:
            import pandas as pd
            import io

            try:
                content = csv_file.read().decode('utf-8')
                df = pd.read_csv(io.StringIO(content))
                message = f"CSV parsed successfully: {len(df)} rows, {len(df.columns)} columns"
                message += f"\nColumns: {', '.join(df.columns.tolist())}"
                message += f"\nTarget: {table_type} for {symbol}"
                message += "\n\nNote: Actual import to be confirmed via ETL pipeline."
            except Exception as e:
                errors.append(f'Error parsing CSV: {str(e)}')

    # Available tables for import
    table_choices = [
        ('profitandloss', 'Profit & Loss'),
        ('balancesheet', 'Balance Sheet'),
        ('cashflow', 'Cash Flow'),
    ]

    context = {
        'table_choices': table_choices,
        'message': message,
        'errors': errors,
    }
    return render(request, 'admin_insights/bulk_import.html', context)


@staff_member_required
def celery_monitor(request):
    """Celery Monitor - task status, last run times, manual triggers."""
    from django_celery_results.models import TaskResult

    # Get recent task results
    recent_tasks = TaskResult.objects.order_by('-date_done')[:20]

    # Scheduled tasks info
    scheduled_tasks = [
        {
            'name': 'refresh_data_warehouse',
            'schedule': 'Daily at 1:00 AM IST',
            'description': 'Clean and load data to warehouse',
        },
        {
            'name': 'compute_health_scores',
            'schedule': 'Daily at 2:00 AM IST',
            'description': 'Compute ML health scores for all companies',
        },
        {
            'name': 'detect_anomalies',
            'schedule': 'Daily at 3:00 AM IST',
            'description': 'Run anomaly detection on financial data',
        },
    ]

    # Get last run for each task
    for task in scheduled_tasks:
        last_run = TaskResult.objects.filter(
            task_name__contains=task['name']
        ).order_by('-date_done').first()
        task['last_run'] = last_run

    # Handle manual trigger
    if request.method == 'POST':
        task_name = request.POST.get('task_name')
        if task_name == 'refresh_data_warehouse':
            from webapp.ml_engine.tasks import refresh_data_warehouse
            refresh_data_warehouse.delay()
            task_triggered = 'refresh_data_warehouse'
        elif task_name == 'compute_health_scores':
            from webapp.ml_engine.tasks import compute_health_scores
            compute_health_scores.delay()
            task_triggered = 'compute_health_scores'
        elif task_name == 'detect_anomalies':
            from webapp.ml_engine.tasks import detect_anomalies
            detect_anomalies.delay()
            task_triggered = 'detect_anomalies'
        else:
            task_triggered = None

        if task_triggered:
            return render(request, 'admin_insights/celery_monitor.html', {
                'scheduled_tasks': scheduled_tasks,
                'recent_tasks': recent_tasks,
                'task_triggered': task_triggered,
            })

    context = {
        'scheduled_tasks': scheduled_tasks,
        'recent_tasks': recent_tasks,
    }
    return render(request, 'admin_insights/celery_monitor.html', context)
