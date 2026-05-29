"""
Financial Health Scoring Engine
================================
Computes a 0-100 health score for each Nifty 100 company based on
six weighted sub-dimensions using percentile ranking.

Sub-dimensions and weights:
- Profitability (25%): OPM%, net profit margin, ROE
- Revenue Growth (20%): 3Y and 5Y sales CAGR
- Leverage (20%): D/E ratio (inverted), interest coverage
- Cash Flow Quality (15%): FCF trend, cash conversion ratio
- Dividend Track Record (10%): payout consistency, yield
- Growth Trend (10%): recent growth vs historical

Labels:
- EXCELLENT: 85-100
- GOOD: 70-84
- AVERAGE: 50-69
- WEAK: 35-49
- POOR: 0-34
"""
import logging
import numpy as np
import pandas as pd
from datetime import datetime
from scipy import stats

logger = logging.getLogger(__name__)

# Scoring weights
WEIGHTS = {
    'profitability': 0.25,
    'growth': 0.20,
    'leverage': 0.20,
    'cashflow': 0.15,
    'dividend': 0.10,
    'trend': 0.10,
}

HEALTH_LABELS = [
    (85, 100, 'EXCELLENT'),
    (70, 84.99, 'GOOD'),
    (50, 69.99, 'AVERAGE'),
    (35, 49.99, 'WEAK'),
    (0, 34.99, 'POOR'),
]



def get_health_label(score: float) -> str:
    """Map a numeric score to a health label."""
    for min_s, max_s, label in HEALTH_LABELS:
        if min_s <= score <= max_s:
            return label
    return 'POOR'


def percentile_rank(series: pd.Series) -> pd.Series:
    """Compute percentile rank (0-100) for a series."""
    return series.rank(pct=True, na_option='bottom') * 100


class HealthScorer:
    """
    Computes financial health scores for all companies.
    Reads from PostgreSQL warehouse, computes scores, writes back.
    """

    def __init__(self):
        from django.conf import settings
        import os
        from sqlalchemy import create_engine

        db_url = (
            f"postgresql://{os.getenv('POSTGRES_USER', 'b100user')}:"
            f"{os.getenv('POSTGRES_PASSWORD', 'b100pass')}@"
            f"{os.getenv('POSTGRES_HOST', 'localhost')}:"
            f"{os.getenv('POSTGRES_PORT', '5432')}/"
            f"{os.getenv('POSTGRES_DB', 'b100intelligence')}"
        )
        self.engine = create_engine(db_url)

    def _load_data(self) -> dict:
        """Load latest financial data from warehouse."""
        data = {}

        # Latest P&L data (most recent year per company)
        data['pl'] = pd.read_sql("""
            SELECT fp.symbol, fp.sales, fp.net_profit, fp.opm_pct,
                   fp.net_profit_margin_pct, fp.interest_coverage,
                   fp.eps, fp.dividend_payout_pct
            FROM fact_profit_loss fp
            INNER JOIN dim_year dy ON fp.year_id = dy.year_id
            WHERE dy.is_ttm = FALSE
            ORDER BY dy.sort_order DESC
        """, self.engine)

        # Latest balance sheet
        data['bs'] = pd.read_sql("""
            SELECT fb.symbol, fb.debt_to_equity, fb.equity_ratio,
                   fb.borrowings, fb.total_assets
            FROM fact_balance_sheet fb
            INNER JOIN dim_year dy ON fb.year_id = dy.year_id
            WHERE dy.is_ttm = FALSE
            ORDER BY dy.sort_order DESC
        """, self.engine)

        # Latest cash flow
        data['cf'] = pd.read_sql("""
            SELECT fc.symbol, fc.free_cash_flow, fc.cash_conversion_ratio,
                   fc.operating_activity
            FROM fact_cash_flow fc
            INNER JOIN dim_year dy ON fc.year_id = dy.year_id
            WHERE dy.is_ttm = FALSE
            ORDER BY dy.sort_order DESC
        """, self.engine)

        # Growth metrics from analysis
        data['analysis'] = pd.read_sql("""
            SELECT symbol, metric_name, period_label, value_pct
            FROM fact_analysis
        """, self.engine)

        # Company list
        data['companies'] = pd.read_sql("""
            SELECT symbol, company_name, sector, roe, roce
            FROM dim_company
        """, self.engine)

        return data



    def _compute_profitability_score(self, df: pd.DataFrame) -> pd.Series:
        """Profitability sub-score based on OPM%, NPM%, ROE."""
        scores = pd.DataFrame(index=df.index)
        scores['opm'] = percentile_rank(df.get('opm_pct', pd.Series(dtype=float)))
        scores['npm'] = percentile_rank(df.get('net_profit_margin_pct', pd.Series(dtype=float)))
        scores['roe'] = percentile_rank(df.get('roe', pd.Series(dtype=float)))
        return scores.mean(axis=1)

    def _compute_growth_score(self, df: pd.DataFrame) -> pd.Series:
        """Growth sub-score based on sales and profit CAGR."""
        scores = pd.DataFrame(index=df.index)
        scores['sales_3y'] = percentile_rank(df.get('sales_growth_3y', pd.Series(dtype=float)))
        scores['sales_5y'] = percentile_rank(df.get('sales_growth_5y', pd.Series(dtype=float)))
        scores['profit_3y'] = percentile_rank(df.get('profit_growth_3y', pd.Series(dtype=float)))
        return scores.mean(axis=1)

    def _compute_leverage_score(self, df: pd.DataFrame) -> pd.Series:
        """Leverage sub-score (lower D/E = better score)."""
        scores = pd.DataFrame(index=df.index)
        # Invert D/E: lower is better
        de = df.get('debt_to_equity', pd.Series(dtype=float)).clip(upper=10)
        scores['de_inv'] = 100 - percentile_rank(de)
        scores['coverage'] = percentile_rank(
            df.get('interest_coverage', pd.Series(dtype=float)).clip(upper=50)
        )
        scores['equity_ratio'] = percentile_rank(df.get('equity_ratio', pd.Series(dtype=float)))
        return scores.mean(axis=1)

    def _compute_cashflow_score(self, df: pd.DataFrame) -> pd.Series:
        """Cash flow quality sub-score."""
        scores = pd.DataFrame(index=df.index)
        scores['fcf'] = percentile_rank(df.get('free_cash_flow', pd.Series(dtype=float)))
        ccr = df.get('cash_conversion_ratio', pd.Series(dtype=float)).clip(-5, 10)
        scores['ccr'] = percentile_rank(ccr)
        return scores.mean(axis=1)

    def _compute_dividend_score(self, df: pd.DataFrame) -> pd.Series:
        """Dividend track record sub-score."""
        payout = df.get('dividend_payout_pct', pd.Series(dtype=float)).clip(0, 100)
        return percentile_rank(payout)

    def _compute_trend_score(self, df: pd.DataFrame) -> pd.Series:
        """Growth trend sub-score (recent vs historical)."""
        # If recent growth > historical growth, positive trend
        recent = df.get('sales_growth_3y', pd.Series(0, index=df.index)).fillna(0)
        historical = df.get('sales_growth_5y', pd.Series(0, index=df.index)).fillna(0)
        trend = recent - historical  # Positive = accelerating
        return percentile_rank(trend)



    def compute_all_scores(self) -> dict:
        """
        Compute health scores for all companies and save to database.
        Returns summary dict.
        """
        logger.info("Loading data from warehouse...")
        data = self._load_data()

        companies = data['companies']
        if companies.empty:
            logger.warning("No companies found in warehouse")
            return {'total_scored': 0, 'significant_changes': []}

        # Build feature matrix - take latest record per company
        pl_latest = data['pl'].drop_duplicates(subset='symbol', keep='first')
        bs_latest = data['bs'].drop_duplicates(subset='symbol', keep='first')
        cf_latest = data['cf'].drop_duplicates(subset='symbol', keep='first')

        # Pivot analysis data for growth metrics
        analysis = data['analysis']
        growth_metrics = {}
        if not analysis.empty:
            for _, row in analysis.iterrows():
                symbol = row.get('symbol', '')
                metric = str(row.get('metric_name', '')).lower()
                period = str(row.get('period_label', ''))
                value = row.get('value_pct')

                if symbol not in growth_metrics:
                    growth_metrics[symbol] = {}
                if 'sales' in metric and period == '3Y':
                    growth_metrics[symbol]['sales_growth_3y'] = value
                elif 'sales' in metric and period == '5Y':
                    growth_metrics[symbol]['sales_growth_5y'] = value
                elif 'profit' in metric and period == '3Y':
                    growth_metrics[symbol]['profit_growth_3y'] = value

        growth_df = pd.DataFrame.from_dict(growth_metrics, orient='index')
        growth_df.index.name = 'symbol'
        growth_df = growth_df.reset_index()

        # Merge all data into one feature DataFrame
        features = companies[['symbol', 'roe', 'roce']].copy()
        features = features.merge(pl_latest, on='symbol', how='left')
        features = features.merge(bs_latest, on='symbol', how='left', suffixes=('', '_bs'))
        features = features.merge(cf_latest, on='symbol', how='left', suffixes=('', '_cf'))
        if not growth_df.empty:
            features = features.merge(growth_df, on='symbol', how='left')

        # Compute sub-scores
        features['profitability_score'] = self._compute_profitability_score(features)
        features['growth_score'] = self._compute_growth_score(features)
        features['leverage_score'] = self._compute_leverage_score(features)
        features['cashflow_score'] = self._compute_cashflow_score(features)
        features['dividend_score'] = self._compute_dividend_score(features)
        features['trend_score'] = self._compute_trend_score(features)

        # Weighted overall score
        features['overall_score'] = (
            features['profitability_score'] * WEIGHTS['profitability'] +
            features['growth_score'] * WEIGHTS['growth'] +
            features['leverage_score'] * WEIGHTS['leverage'] +
            features['cashflow_score'] * WEIGHTS['cashflow'] +
            features['dividend_score'] * WEIGHTS['dividend'] +
            features['trend_score'] * WEIGHTS['trend']
        )

        # Assign health labels
        features['health_label'] = features['overall_score'].apply(get_health_label)

        # Save to database
        significant_changes = self._save_scores(features)

        return {
            'total_scored': len(features),
            'significant_changes': significant_changes,
            'label_distribution': features['health_label'].value_counts().to_dict(),
        }



    def _save_scores(self, features: pd.DataFrame) -> list:
        """
        Save computed scores to fact_ml_scores table.
        Returns list of symbols with significant score changes (>2 points).
        """
        from sqlalchemy import text as sql_text

        significant_changes = []
        now = datetime.now()

        # Get previous scores for comparison
        try:
            prev_scores = pd.read_sql("""
                SELECT DISTINCT ON (symbol) symbol, overall_score
                FROM fact_ml_scores
                ORDER BY symbol, computed_at DESC
            """, self.engine)
            prev_map = dict(zip(prev_scores['symbol'], prev_scores['overall_score']))
        except Exception:
            prev_map = {}

        with self.engine.begin() as conn:
            for _, row in features.iterrows():
                symbol = row.get('symbol', '')
                if not symbol:
                    continue

                overall = float(row.get('overall_score', 0))

                # Check for significant change
                prev = prev_map.get(symbol)
                if prev is not None and abs(overall - prev) > 2.0:
                    significant_changes.append(symbol)

                conn.execute(sql_text("""
                    INSERT INTO fact_ml_scores (
                        symbol, computed_at, overall_score,
                        profitability_score, growth_score, leverage_score,
                        cashflow_score, dividend_score, trend_score, health_label
                    ) VALUES (
                        :symbol, :computed_at, :overall_score,
                        :profitability_score, :growth_score, :leverage_score,
                        :cashflow_score, :dividend_score, :trend_score, :health_label
                    )
                    ON CONFLICT (symbol, computed_at) DO UPDATE SET
                        overall_score = EXCLUDED.overall_score,
                        profitability_score = EXCLUDED.profitability_score,
                        growth_score = EXCLUDED.growth_score,
                        leverage_score = EXCLUDED.leverage_score,
                        cashflow_score = EXCLUDED.cashflow_score,
                        dividend_score = EXCLUDED.dividend_score,
                        trend_score = EXCLUDED.trend_score,
                        health_label = EXCLUDED.health_label
                """), {
                    'symbol': symbol,
                    'computed_at': now,
                    'overall_score': overall,
                    'profitability_score': float(row.get('profitability_score', 0)),
                    'growth_score': float(row.get('growth_score', 0)),
                    'leverage_score': float(row.get('leverage_score', 0)),
                    'cashflow_score': float(row.get('cashflow_score', 0)),
                    'dividend_score': float(row.get('dividend_score', 0)),
                    'trend_score': float(row.get('trend_score', 0)),
                    'health_label': row.get('health_label', 'AVERAGE'),
                })

        logger.info(f"Saved scores for {len(features)} companies, "
                    f"{len(significant_changes)} significant changes")
        return significant_changes
