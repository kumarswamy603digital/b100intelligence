"""
DRF Serializers for the public API.
"""
from rest_framework import serializers
from webapp.companies.models import (
    DimCompany, DimYear, DimSector, FactProfitLoss,
    FactBalanceSheet, FactCashFlow, FactAnalysis,
    FactMLScores, FactProsCons
)


class CompanyListSerializer(serializers.ModelSerializer):
    health_label = serializers.SerializerMethodField()
    overall_score = serializers.SerializerMethodField()

    class Meta:
        model = DimCompany
        fields = ['symbol', 'company_name', 'sector', 'roe', 'roce',
                  'market_cap', 'stock_pe', 'health_label', 'overall_score']

    def get_health_label(self, obj):
        score = obj.ml_scores.order_by('-computed_at').first()
        return score.health_label if score else None

    def get_overall_score(self, obj):
        score = obj.ml_scores.order_by('-computed_at').first()
        return float(score.overall_score) if score and score.overall_score else None


class CompanyDetailSerializer(serializers.ModelSerializer):
    health_score = serializers.SerializerMethodField()
    pros = serializers.SerializerMethodField()
    cons = serializers.SerializerMethodField()

    class Meta:
        model = DimCompany
        fields = '__all__'

    def get_health_score(self, obj):
        score = obj.ml_scores.order_by('-computed_at').first()
        if not score:
            return None
        return {
            'overall_score': float(score.overall_score) if score.overall_score else None,
            'health_label': score.health_label,
            'profitability_score': float(score.profitability_score) if score.profitability_score else None,
            'growth_score': float(score.growth_score) if score.growth_score else None,
            'leverage_score': float(score.leverage_score) if score.leverage_score else None,
            'cashflow_score': float(score.cashflow_score) if score.cashflow_score else None,
            'dividend_score': float(score.dividend_score) if score.dividend_score else None,
            'trend_score': float(score.trend_score) if score.trend_score else None,
            'computed_at': score.computed_at.isoformat() if score.computed_at else None,
        }

    def get_pros(self, obj):
        return list(obj.pros_cons.filter(is_pro=True).values_list('text', flat=True))

    def get_cons(self, obj):
        return list(obj.pros_cons.filter(is_pro=False).values_list('text', flat=True))



class ProfitLossSerializer(serializers.ModelSerializer):
    year_label = serializers.CharField(source='year.year_label')

    class Meta:
        model = FactProfitLoss
        exclude = ['id', 'company', 'year']


class BalanceSheetSerializer(serializers.ModelSerializer):
    year_label = serializers.CharField(source='year.year_label')

    class Meta:
        model = FactBalanceSheet
        exclude = ['id', 'company', 'year']


class CashFlowSerializer(serializers.ModelSerializer):
    year_label = serializers.CharField(source='year.year_label')

    class Meta:
        model = FactCashFlow
        exclude = ['id', 'company', 'year']


class AnalysisSerializer(serializers.ModelSerializer):
    class Meta:
        model = FactAnalysis
        fields = ['metric_name', 'period_label', 'value_pct']


class HealthScoreSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source='company.symbol')
    company_name = serializers.CharField(source='company.company_name')

    class Meta:
        model = FactMLScores
        fields = ['symbol', 'company_name', 'overall_score', 'health_label',
                  'profitability_score', 'growth_score', 'leverage_score',
                  'cashflow_score', 'dividend_score', 'trend_score', 'computed_at']


class SectorSerializer(serializers.ModelSerializer):
    class Meta:
        model = DimSector
        fields = ['sector_name', 'sector_code', 'description']
