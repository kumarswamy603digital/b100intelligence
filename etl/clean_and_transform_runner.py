"""
Runner module for ETL Script 2 (Clean and Transform).
Provides a callable function for use by the scheduler and Celery tasks.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def run_transform() -> dict:
    """
    Execute the clean and transform pipeline.
    Returns dict with row counts per table.
    """
    from etl import _02_clean_and_transform as transform_module

    # Import and run the main logic
    import importlib
    spec = importlib.util.spec_from_file_location(
        "transform", PROJECT_ROOT / "etl" / "02_clean_and_transform.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    # Run the main function (it saves CSVs to data/clean/)
    module.main()

    # Return row counts from the clean directory
    clean_dir = PROJECT_ROOT / 'data' / 'clean'
    row_counts = {}
    if clean_dir.exists():
        import pandas as pd
        for csv_file in clean_dir.glob('*.csv'):
            try:
                df = pd.read_csv(csv_file, nrows=0)
                import subprocess
                result = subprocess.run(
                    ['wc', '-l', str(csv_file)],
                    capture_output=True, text=True
                )
                count = int(result.stdout.strip().split()[0]) - 1
                row_counts[csv_file.stem] = count
            except Exception:
                row_counts[csv_file.stem] = -1

    return row_counts
