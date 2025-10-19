"""
Celery application configuration for background task processing.

Provides:
- Celery app instance configured with Redis broker
- Task routing and queue configuration
- Worker monitoring and error handling
- Integration with FastAPI for async task execution

Tasks:
- Aggregation: Platform polling and opportunity discovery
- Matching: Subscription matching engine
- Notification: Email, DingTalk, calendar delivery
- Health Monitoring: Platform metrics collection

Usage:
    # Start worker
    celery -A src.tasks.celery_app worker --loglevel=info

    # Start beat scheduler (for periodic tasks)
    celery -A src.tasks.celery_app beat --loglevel=info
"""

from celery import Celery
from celery.schedules import crontab

from ..config import settings


# Create Celery application instance
celery_app = Celery(
    "bid_workflow",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

# Celery configuration
celery_app.conf.update(
    # Task execution settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,

    # Task result backend settings
    result_expires=3600,  # Results expire after 1 hour
    result_extended=True,  # Store task name, args, kwargs in result

    # Worker settings
    worker_prefetch_multiplier=4,  # Number of tasks to prefetch per worker
    worker_max_tasks_per_child=1000,  # Restart worker after 1000 tasks (memory leak prevention)

    # Task routing (future enhancement)
    task_routes={
        "src.tasks.aggregation.*": {"queue": "aggregation"},
        "src.tasks.matching.*": {"queue": "matching"},
        "src.tasks.notification.*": {"queue": "notification"},
        "src.tasks.health_monitoring.*": {"queue": "monitoring"},
    },

    # Task time limits
    task_soft_time_limit=300,  # 5 minute soft limit (SoftTimeLimitExceeded)
    task_time_limit=600,  # 10 minute hard limit (TimeLimitExceeded)

    # Task retries
    task_acks_late=True,  # Acknowledge task after completion (not on start)
    task_reject_on_worker_lost=True,  # Reject task if worker crashes

    # Monitoring
    worker_send_task_events=True,  # Enable task event monitoring
    task_send_sent_event=True,  # Send event when task is sent to broker

    # Beat schedule (periodic tasks) - will be populated in T014
    beat_schedule={
        # Placeholder for APScheduler integration
        # Tasks will be added in respective service modules
    },
)


# Auto-discover tasks from all service modules
# This will find all @celery_app.task() decorated functions
celery_app.autodiscover_tasks(
    [
        "src.tasks.aggregation",
        "src.tasks.matching",
        "src.tasks.notification",
        "src.tasks.health_monitoring",
    ],
    force=True,
)


# Optional: Add startup/shutdown hooks
@celery_app.on_after_configure.connect
def setup_periodic_tasks(sender, **kwargs):
    """
    Configure periodic tasks after Celery is initialized.

    This is where we'll add scheduled tasks for:
    - Platform aggregation (every 30 minutes)
    - Health metrics collection (every 60 minutes)
    - Digest notifications (daily/weekly)
    - RPA intervention cleanup (daily)
    """
    # Example: Platform health metrics collection every 60 minutes
    # sender.add_periodic_task(
    #     crontab(minute=0),  # Every hour on the hour
    #     collect_platform_health_metrics.s(),
    #     name="Collect platform health metrics",
    # )
    pass


# Health check task for worker monitoring
@celery_app.task(name="tasks.health_check")
def health_check():
    """
    Simple health check task for worker monitoring.

    Returns:
        dict: Worker status information
    """
    return {
        "status": "healthy",
        "worker": "active",
        "broker": settings.celery_broker_url.split("@")[-1],  # Hide credentials
    }
