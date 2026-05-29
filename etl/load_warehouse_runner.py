"""
Runner module for ETL Script 3 (Load to Warehouse).
Provides a callable function for use by the scheduler and Celery tasks.
"""
import sys
import importlib.util
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def run_load() -> dict:
    """
    Execute the warehouse load pipeline.
    Returns dict with status and table row counts.
    """
    spec = importlib.util.spec_from_file_location(
        "load_warehouse", PROJECT_ROOT / "etl" / "03_load_to_warehouse.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    # Run the main function
    module.main()

    # Return confirmation
    return {'status': 'loaded'}
