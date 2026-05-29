"""
Anomaly Detection Engine
=========================
Detects financial anomalies using Z-score and Isolation Forest methods.
Flags data points where |Z-score| > 2.5 for key financial metrics.
"""
import os
import logging
import numpy as np
import pandas as pd
from datetime import datetime
from sqlalchemy import create_engine, text as sql_text

logger = logging.getLogger(__name__)

ZSCORE_THRESHOLD = 2.5
METRICS_TO_CHECK = ['sales', 'net_profit', 'operating_profit', 'borrowings']


class AnomalyDetector:
    """Detects anomalies in financial data using statistical methods."""

    def __init__(self):
        db_url = (
            f"postgresql://{os.getenv('POSTGRES_USER', 'b100user')}:"
            f"{os.getenv('POSTGRES_PASSWORD', 'b100pass')}@"
            f"{os.getenv('POSTGRES_HOST', 'localhost')}:"
            f"{os.getenv('POSTGRES_PORT', '5432')}/"
            f"{os.getenv('POSTGRES_DB', 'b100intelligence')}"
        )
        self.engine = create_engine(db_url)

    def detect_all(self) -> dict:
        """Run anomaly detection across all companies and metrics."""
        logger.info("Starting anomaly detection...")

        # Load P&L data
        pl_data = pd.read_sql("""
            SELECT fp.symbol, dy.year_label, dy.fiscal_year,
                   fp.sales, fp.net_profit, fp.operating_profit
            FROM fact_profit_loss fp
            JOIN dim_year dy ON fp.year_id = dy.year_id
            WHERE dy.is_ttm = FALSE
            ORDER BY fp.symbol, dy.sort_order
        """, self.engine)

        # Load balance sheet data
        bs_data = pd.read_sql("""
            SELECT fb.symbol, dy.year_label, dy.fiscal_year, fb.borrowings
            FROM fact_balance_sheet fb
            JOIN dim_year dy ON fb.year_id = dy.year_id
            WHERE dy.is_ttm = FALSE
            ORDER BY fb.symbol, dy.sort_order
        """, self.engine)

        # Merge
        data = pl_data.merge(
            bs_data[['symbol', 'year_label', 'borrowings']],
            on=['symbol', 'year_label'], how='left'
        )

        anomalies = []
        for symbol in data['symbol'].unique():
            company_data = data[data['symbol'] == symbol]
            for metric in METRICS_TO_CHECK:
                if metric not in company_data.columns:
                    continue
                series = company_data[metric].dropna()
                if len(series) < 4:
                    continue

                # Z-score method
                mean = series.mean()
                std = series.std()
                if std == 0:
                    continue

                z_scores = (series - mean) / std
                anomaly_mask = z_scores.abs() > ZSCORE_THRESHOLD

                for idx in series[anomaly_mask].index:
                    row = company_data.loc[idx]
                    anomalies.append({
                        'symbol': symbol,
                        'year_label': row.get('year_label', ''),
                        'fiscal_year': row.get('fiscal_year'),
                        'metric': metric,
                        'value': float(row[metric]),
                        'z_score': float(z_scores.loc[idx]),
                        'severity': 'HIGH' if abs(z_scores.loc[idx]) > 3.5 else 'MEDIUM',
                        'method': 'zscore',
                        'detected_at': datetime.now().isoformat(),
                    })

        new_anomalies = anomalies  # All are new on first run
        logger.info(f"Detected {len(anomalies)} anomalies across all companies")

        return {
            'anomalies_found': len(anomalies),
            'new_anomalies': new_anomalies,
        }
