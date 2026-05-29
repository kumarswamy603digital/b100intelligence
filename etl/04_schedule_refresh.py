#!/usr/bin/env python3
"""
ETL Script 4 - Schedule Refresh (Celery Task Wrapper)
======================================================
Wraps ETL Scripts 2 and 3 as Celery tasks for automated or manual execution.

Scheduled: Daily at 1:00 AM IST (configured in webapp/config/celery.py)
Manual: Triggerable from Django admin or via Celery CLI

Usage (standalone):
    python etl/04_schedule_refresh.py

Usage (as Celery task - via webapp/ml_engine/tasks.py):
    from webapp.ml_engine.tasks import refresh_data_warehouse
    refresh_data_warehouse.delay()
"""

import os
import sys
import time
import logging
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

logger = logging.getLogger(__name__)


class PipelineResult:
    """Container for pipeline execution results."""

    def __init__(self):
        self.started_at = datetime.now()
        self.completed_at = None
        self.status = 'PENDING'
        self.steps_completed = []
        self.errors = []
        self.row_counts = {}

    def mark_complete(self):
        self.completed_at = datetime.now()
        self.status = 'SUCCESS'

    def mark_failed(self, error: str):
        self.completed_at = datetime.now()
        self.status = 'FAILURE'
        self.errors.append(error)

    @property
    def duration_seconds(self):
        if self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return (datetime.now() - self.started_at).total_seconds()

    def to_dict(self):
        return {
            'status': self.status,
            'started_at': self.started_at.isoformat(),
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'duration_seconds': self.duration_seconds,
            'steps_completed': self.steps_completed,
            'errors': self.errors,
            'row_counts': self.row_counts,
        }



def run_clean_and_transform() -> dict:
    """
    Execute ETL Step 2: Clean and Transform.
    Returns dict with status and row counts.
    """
    from etl.clean_and_transform_runner import run_transform
    logger.info("Starting ETL Step 2: Clean and Transform")
    start = time.time()

    try:
        result = run_transform()
        elapsed = time.time() - start
        logger.info(f"ETL Step 2 completed in {elapsed:.1f}s")
        return {'status': 'success', 'duration': elapsed, 'details': result}
    except Exception as e:
        elapsed = time.time() - start
        logger.error(f"ETL Step 2 failed after {elapsed:.1f}s: {e}")
        raise


def run_load_to_warehouse() -> dict:
    """
    Execute ETL Step 3: Load to Warehouse.
    Returns dict with status and row counts.
    """
    from etl.load_warehouse_runner import run_load
    logger.info("Starting ETL Step 3: Load to Warehouse")
    start = time.time()

    try:
        result = run_load()
        elapsed = time.time() - start
        logger.info(f"ETL Step 3 completed in {elapsed:.1f}s")
        return {'status': 'success', 'duration': elapsed, 'details': result}
    except Exception as e:
        elapsed = time.time() - start
        logger.error(f"ETL Step 3 failed after {elapsed:.1f}s: {e}")
        raise


def run_full_refresh() -> PipelineResult:
    """
    Execute the full data refresh pipeline:
    1. Clean and transform raw data
    2. Load transformed data into PostgreSQL warehouse

    This function is designed to be called both standalone and
    as a Celery task via the wrapper in webapp/ml_engine/tasks.py.
    """
    result = PipelineResult()
    logger.info("=" * 60)
    logger.info("STARTING FULL DATA WAREHOUSE REFRESH")
    logger.info(f"Time: {result.started_at.isoformat()}")
    logger.info("=" * 60)

    # Step 1: Clean and Transform
    try:
        logger.info("\n[Step 1/2] Running clean and transform...")
        from etl import clean_and_transform_runner
        step1_result = clean_and_transform_runner.run_transform()
        result.steps_completed.append('clean_and_transform')
        result.row_counts['transform'] = step1_result
        logger.info("[Step 1/2] Complete")
    except Exception as e:
        error_msg = f"Clean and transform failed: {str(e)}"
        logger.error(error_msg)
        result.mark_failed(error_msg)
        return result

    # Step 2: Load to Warehouse
    try:
        logger.info("\n[Step 2/2] Running load to warehouse...")
        from etl import load_warehouse_runner
        step2_result = load_warehouse_runner.run_load()
        result.steps_completed.append('load_to_warehouse')
        result.row_counts['load'] = step2_result
        logger.info("[Step 2/2] Complete")
    except Exception as e:
        error_msg = f"Load to warehouse failed: {str(e)}"
        logger.error(error_msg)
        result.mark_failed(error_msg)
        return result

    result.mark_complete()
    logger.info("=" * 60)
    logger.info(f"REFRESH COMPLETE in {result.duration_seconds:.1f}s")
    logger.info(f"Steps: {result.steps_completed}")
    logger.info("=" * 60)
    return result


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s'
    )
    result = run_full_refresh()
    print(f"\nFinal Status: {result.status}")
    print(f"Duration: {result.duration_seconds:.1f}s")
    if result.errors:
        print(f"Errors: {result.errors}")
        sys.exit(1)
