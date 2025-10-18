"""Celery application configuration for background tasks."""
from celery import Celery
from .config import settings

# Create Celery instance
celery_app = Celery(
    "bid_workflow",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "src.tasks.aggregation",
        "src.tasks.matching",
        "src.tasks.notification",
    ],
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,  # 10 minutes hard limit
    task_soft_time_limit=540,  # 9 minutes soft limit
    worker_prefetch_multiplier=4,
    worker_max_tasks_per_child=1000,
)

# Task routing (optional - for advanced Celery setups)
celery_app.conf.task_routes = {
    "src.tasks.aggregation.*": {"queue": "aggregation"},
    "src.tasks.matching.*": {"queue": "matching"},
    "src.tasks.notification.*": {"queue": "notification"},
}
