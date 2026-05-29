"""Celery configuration for B100 Intelligence project."""
import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'webapp.config.settings')

app = Celery('b100intelligence')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

# Celery Beat Schedule
app.conf.beat_schedule = {
    'refresh-data-warehouse': {
        'task': 'webapp.ml_engine.tasks.refresh_data_warehouse',
        'schedule': crontab(hour=1, minute=0),  # Daily at 1:00 AM IST
    },
    'compute-health-scores': {
        'task': 'webapp.ml_engine.tasks.compute_health_scores',
        'schedule': crontab(hour=2, minute=0),  # Daily at 2:00 AM IST
    },
    'detect-anomalies': {
        'task': 'webapp.ml_engine.tasks.detect_anomalies',
        'schedule': crontab(hour=3, minute=0),  # Daily at 3:00 AM IST
    },
}
