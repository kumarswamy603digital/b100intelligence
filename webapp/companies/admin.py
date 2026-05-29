"""Django admin configuration for company models."""
from django.contrib import admin
from .models import (
    DimCompany, DimYear, DimSector, DimHealthLabel,
    FactProfitLoss, FactBalanceSheet, FactCashFlow,
    FactAnalysis, FactMLScores, FactProsCons
)


@admin.register(DimCompany)
class DimCompanyAdmin(admin.ModelAdmin):
    list_display = ['symbol', 'company_name', 'sector', 'roe', 'roce']
    list_filter = ['sector']
    search_fields = ['symbol', 'company_name']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(DimYear)
class DimYearAdmin(admin.ModelAdmin):
    list_display = ['year_label', 'fiscal_year', 'is_ttm', 'sort_order']
    list_filter = ['is_ttm', 'is_half_year']


@admin.register(DimSector)
class DimSectorAdmin(admin.ModelAdmin):
    list_display = ['sector_name', 'sector_code']


@admin.register(DimHealthLabel)
class DimHealthLabelAdmin(admin.ModelAdmin):
    list_display = ['label_name', 'min_score', 'max_score', 'color_hex']


@admin.register(FactProfitLoss)
class FactProfitLossAdmin(admin.ModelAdmin):
    list_display = ['company', 'year', 'sales', 'net_profit', 'opm_pct', 'eps']
    list_filter = ['company__sector']
    search_fields = ['company__symbol', 'company__company_name']


@admin.register(FactBalanceSheet)
class FactBalanceSheetAdmin(admin.ModelAdmin):
    list_display = ['company', 'year', 'total_assets', 'borrowings', 'debt_to_equity']
    list_filter = ['company__sector']
    search_fields = ['company__symbol']


@admin.register(FactCashFlow)
class FactCashFlowAdmin(admin.ModelAdmin):
    list_display = ['company', 'year', 'operating_activity', 'free_cash_flow']
    search_fields = ['company__symbol']


@admin.register(FactMLScores)
class FactMLScoresAdmin(admin.ModelAdmin):
    list_display = ['company', 'computed_at', 'overall_score', 'health_label']
    list_filter = ['health_label']
    search_fields = ['company__symbol']


@admin.register(FactProsCons)
class FactProsConsAdmin(admin.ModelAdmin):
    list_display = ['company', 'is_pro', 'source', 'text_short']
    list_filter = ['is_pro', 'source']
    search_fields = ['company__symbol', 'text']

    def text_short(self, obj):
        return obj.text[:80]
    text_short.short_description = 'Text'
