"""
Celery tasks for ML Engine and data pipeline operations.

Scheduled tasks:
- refresh_data_warehouse: Daily at 1:00 AM IST
- compute_health_scores: Daily at 2:00 AM IST
- detect_anomalies: Daily at 3:00 AM IST
"""
import sys
import logging
from pathlib import Path
from celery import shared_task
from django.conf import settings

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(settings.BASE_DIR)
sys.path.insert(0, str(PROJECT_ROOT))


@shared_task(
    bind=True,
    name='webapp.ml_engine.tasks.refresh_data_warehouse',
    max_retries=2,
    default_retry_delay=300,
    soft_time_limit=1800,
    time_limit=2400,
)
def refresh_data_warehouse(self):
    """
    Full data warehouse refresh task.
    Runs ETL Scripts 2 (clean/transform) and 3 (load to warehouse).
    Scheduled: Daily at 1:00 AM IST.
    Can be triggered manually from admin dashboard.
    """
    logger.info(f"Task {self.request.id}: Starting data warehouse refresh")

    try:
        from etl.load_warehouse_runner import run_load
        from etl.clean_and_transform_runner import run_transform

        # Step 1: Clean and transform
        logger.info("Step 1: Running clean and transform...")
        transform_result = run_transform()
        logger.info(f"Transform complete: {transform_result}")

        # Step 2: Load to warehouse
        logger.info("Step 2: Loading to warehouse...")
        load_result = run_load()
        logger.info(f"Load complete: {load_result}")

        return {
            'status': 'success',
            'transform': transform_result,
            'load': load_result,
        }

    except Exception as exc:
        logger.error(f"Data warehouse refresh failed: {exc}")
        # Retry on failure
        raise self.retry(exc=exc)



@shared_task(
    bind=True,
    name='webapp.ml_engine.tasks.compute_health_scores',
    max_retries=2,
    default_retry_delay=300,
    soft_time_limit=900,
    time_limit=1200,
)
def compute_health_scores(self):
    """
    Compute financial health scores for all Nifty 100 companies.
    
    Scoring model (6 sub-dimensions):
    - Profitability (25%): OPM%, NPM%, ROE
    - Revenue Growth (20%): 3Y and 5Y CAGR
    - Leverage (20%): D/E ratio, interest coverage
    - Cash Flow Quality (15%): FCF, cash conversion ratio
    - Dividend Track Record (10%): payout consistency
    - Growth Trend (10%): recent vs historical growth
    
    Labels: EXCELLENT (85-100), GOOD (70-84), AVERAGE (50-69),
            WEAK (35-49), POOR (0-34)
    
    Scheduled: Daily at 2:00 AM IST.
    """
    logger.info(f"Task {self.request.id}: Starting health score computation")

    try:
        from webapp.ml_engine.health_scorer import HealthScorer
        scorer = HealthScorer()
        results = scorer.compute_all_scores()

        # Invalidate cache for companies with significant score changes
        from django.core.cache import cache
        changed_companies = results.get('significant_changes', [])
        for symbol in changed_companies:
            cache.delete(f'company_detail_{symbol}')
            cache.delete(f'health_score_{symbol}')
        
        logger.info(
            f"Health scores computed: {results.get('total_scored', 0)} companies, "
            f"{len(changed_companies)} significant changes"
        )

        return {
            'status': 'success',
            'total_scored': results.get('total_scored', 0),
            'significant_changes': changed_companies,
        }

    except Exception as exc:
        logger.error(f"Health score computation failed: {exc}")
        raise self.retry(exc=exc)


@shared_task(
    bind=True,
    name='webapp.ml_engine.tasks.detect_anomalies',
    max_retries=1,
    default_retry_delay=600,
    soft_time_limit=600,
    time_limit=900,
)
def detect_anomalies(self):
    """
    Run anomaly detection on financial metrics.
    Uses Z-score (|z| > 2.5) and Isolation Forest.
    
    Scheduled: Daily at 3:00 AM IST.
    """
    logger.info(f"Task {self.request.id}: Starting anomaly detection")

    try:
        from webapp.ml_engine.anomaly_detector import AnomalyDetector
        detector = AnomalyDetector()
        results = detector.detect_all()

        logger.info(
            f"Anomaly detection complete: {results.get('anomalies_found', 0)} anomalies"
        )

        # Trigger webhooks for new anomalies
        new_anomalies = results.get('new_anomalies', [])
        if new_anomalies:
            from webapp.partners.tasks import send_webhook_event
            for anomaly in new_anomalies:
                send_webhook_event.delay(
                    event_type='anomaly_flagged',
                    payload=anomaly
                )

        return {
            'status': 'success',
            'anomalies_found': results.get('anomalies_found', 0),
            'new_anomalies': len(new_anomalies),
        }

    except Exception as exc:
        logger.error(f"Anomaly detection failed: {exc}")
        raise self.retry(exc=exc)
