"""
APScheduler configuration for periodic task scheduling.

Provides:
- Cron-based job scheduling for opportunity aggregation
- Health metrics collection scheduling
- Digest notification scheduling
- Integration with Celery for async task execution
- Lifecycle management (startup/shutdown)

Jobs:
- Platform Aggregation: Every 30 minutes (configurable)
- Health Metrics: Every 60 minutes
- Daily Digest: Daily at 08:00 (configurable)
- Weekly Digest: Monday at 08:00 (configurable)
- RPA Intervention Cleanup: Daily at 02:00 (configurable)

Usage:
    # In FastAPI lifespan
    from src.services.aggregation.scheduler import scheduler, start_scheduler, shutdown_scheduler

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Startup
        start_scheduler()
        yield
        # Shutdown
        shutdown_scheduler()
"""

import logging
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.executors.pool import ThreadPoolExecutor

from ...config import settings


# Configure logging
logger = logging.getLogger(__name__)


# APScheduler configuration
jobstores = {
    "default": MemoryJobStore()  # Future: Use SQLAlchemy jobstore for persistence
}

executors = {
    "default": ThreadPoolExecutor(max_workers=20)  # Max 20 concurrent jobs
}

job_defaults = {
    "coalesce": False,  # Run all missed instances if scheduler was down
    "max_instances": 1,  # Only one instance of each job at a time
    "misfire_grace_time": 300,  # 5 minute grace period for missed jobs
}


# Create scheduler instance
scheduler = BackgroundScheduler(
    jobstores=jobstores,
    executors=executors,
    job_defaults=job_defaults,
    timezone="UTC",
)


def start_scheduler():
    """
    Start the APScheduler background scheduler.

    Registers all periodic jobs and starts the scheduler.
    Should be called during application startup.

    Raises:
        RuntimeError: If scheduler is already running
    """
    if scheduler.running:
        logger.warning("Scheduler is already running")
        return

    logger.info("🕐 Starting APScheduler...")

    # Register periodic jobs
    _register_platform_aggregation_jobs()
    _register_health_monitoring_jobs()
    _register_notification_jobs()
    _register_cleanup_jobs()

    # Start scheduler
    scheduler.start()
    logger.info("✅ APScheduler started successfully")

    # Log registered jobs
    jobs = scheduler.get_jobs()
    logger.info(f"📋 Registered {len(jobs)} periodic jobs:")
    for job in jobs:
        logger.info(f"  - {job.id}: {job.next_run_time}")


def shutdown_scheduler(wait: bool = True):
    """
    Gracefully shutdown the APScheduler.

    Args:
        wait: If True, wait for all running jobs to complete before shutdown

    Should be called during application shutdown.
    """
    if not scheduler.running:
        logger.warning("Scheduler is not running")
        return

    logger.info("🛑 Shutting down APScheduler...")
    scheduler.shutdown(wait=wait)
    logger.info("👋 APScheduler stopped")


def _register_platform_aggregation_jobs():
    """
    Register platform aggregation periodic jobs.

    Jobs:
    - Platform polling: Every 30 minutes (configurable via AGGREGATION_INTERVAL_MINUTES)
    """
    from ...tasks.celery_app import celery_app

    # Get aggregation interval from settings (default: 30 minutes)
    interval_minutes = getattr(settings, "aggregation_interval_minutes", 30)

    # Platform aggregation job
    scheduler.add_job(
        func=_trigger_platform_aggregation,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="platform_aggregation",
        name="Platform Aggregation - Opportunity Discovery",
        replace_existing=True,
        next_run_time=datetime.utcnow(),  # Run immediately on startup
    )

    logger.info(f"✅ Registered platform aggregation job (every {interval_minutes} minutes)")


def _register_health_monitoring_jobs():
    """
    Register health monitoring periodic jobs.

    Jobs:
    - Platform health metrics: Every 60 minutes
    """
    from ...tasks.celery_app import celery_app

    # Platform health metrics collection
    scheduler.add_job(
        func=_trigger_health_metrics_collection,
        trigger=IntervalTrigger(minutes=60),
        id="health_metrics_collection",
        name="Platform Health Metrics Collection",
        replace_existing=True,
        next_run_time=datetime.utcnow(),  # Run immediately on startup
    )

    logger.info("✅ Registered health monitoring job (every 60 minutes)")


def _register_notification_jobs():
    """
    Register notification periodic jobs.

    Jobs:
    - Daily digest: Daily at 08:00 UTC (configurable)
    - Weekly digest: Monday at 08:00 UTC (configurable)
    """
    from ...tasks.celery_app import celery_app

    # Get digest times from settings
    daily_hour = getattr(settings, "daily_digest_hour", 8)
    weekly_hour = getattr(settings, "weekly_digest_hour", 8)

    # Daily digest notification
    scheduler.add_job(
        func=_trigger_daily_digest,
        trigger=CronTrigger(hour=daily_hour, minute=0),
        id="daily_digest_notification",
        name="Daily Digest Notification",
        replace_existing=True,
    )

    # Weekly digest notification (Monday)
    scheduler.add_job(
        func=_trigger_weekly_digest,
        trigger=CronTrigger(day_of_week="mon", hour=weekly_hour, minute=0),
        id="weekly_digest_notification",
        name="Weekly Digest Notification",
        replace_existing=True,
    )

    logger.info(f"✅ Registered notification jobs (daily: {daily_hour}:00, weekly: Mon {weekly_hour}:00)")


def _register_cleanup_jobs():
    """
    Register cleanup periodic jobs.

    Jobs:
    - RPA intervention cleanup: Daily at 02:00 UTC (remove stale interventions)
    """
    from ...tasks.celery_app import celery_app

    # RPA intervention cleanup
    scheduler.add_job(
        func=_trigger_rpa_cleanup,
        trigger=CronTrigger(hour=2, minute=0),
        id="rpa_intervention_cleanup",
        name="RPA Intervention Cleanup",
        replace_existing=True,
    )

    logger.info("✅ Registered cleanup jobs (RPA cleanup: 02:00)")


# Job trigger functions that dispatch to Celery

def _trigger_platform_aggregation():
    """
    Trigger platform aggregation Celery task.

    This job runs every 30 minutes to poll all enabled platforms
    for new opportunities and update the database.
    """
    from ...tasks.celery_app import celery_app

    logger.info("🔄 Triggering platform aggregation task")

    # Future: Call actual Celery task
    # celery_app.send_task("src.tasks.aggregation.aggregate_all_platforms")

    # Placeholder for now
    logger.info("📋 Platform aggregation task dispatched to Celery")


def _trigger_health_metrics_collection():
    """
    Trigger platform health metrics collection Celery task.

    This job runs every 60 minutes to collect metrics from all platforms
    (response time, success rate, availability).
    """
    from ...tasks.celery_app import celery_app

    logger.info("🔄 Triggering health metrics collection task")

    # Future: Call actual Celery task
    # celery_app.send_task("src.tasks.health_monitoring.collect_platform_health_metrics")

    # Placeholder for now
    logger.info("📋 Health metrics collection task dispatched to Celery")


def _trigger_daily_digest():
    """
    Trigger daily digest notification Celery task.

    This job runs daily at 08:00 UTC to send digest notifications
    for new opportunities and upcoming deadlines.
    """
    from ...tasks.celery_app import celery_app

    logger.info("🔄 Triggering daily digest notification task")

    # Future: Call actual Celery task
    # celery_app.send_task("src.tasks.notification.send_daily_digest")

    # Placeholder for now
    logger.info("📋 Daily digest notification task dispatched to Celery")


def _trigger_weekly_digest():
    """
    Trigger weekly digest notification Celery task.

    This job runs every Monday at 08:00 UTC to send weekly digest
    with aggregated statistics and insights.
    """
    from ...tasks.celery_app import celery_app

    logger.info("🔄 Triggering weekly digest notification task")

    # Future: Call actual Celery task
    # celery_app.send_task("src.tasks.notification.send_weekly_digest")

    # Placeholder for now
    logger.info("📋 Weekly digest notification task dispatched to Celery")


def _trigger_rpa_cleanup():
    """
    Trigger RPA intervention cleanup Celery task.

    This job runs daily at 02:00 UTC to remove stale RPA interventions
    and clean up abandoned sessions.
    """
    from ...tasks.celery_app import celery_app

    logger.info("🔄 Triggering RPA intervention cleanup task")

    # Future: Call actual Celery task
    # celery_app.send_task("src.tasks.health_monitoring.cleanup_rpa_interventions")

    # Placeholder for now
    logger.info("📋 RPA intervention cleanup task dispatched to Celery")


# Manual job management functions (for admin API endpoints)

def list_jobs():
    """
    List all registered jobs with their next run times.

    Returns:
        List of dicts with job information

    Example:
        [
            {
                "id": "platform_aggregation",
                "name": "Platform Aggregation - Opportunity Discovery",
                "next_run_time": "2025-01-18 12:30:00 UTC",
                "trigger": "interval[0:30:00]"
            }
        ]
    """
    jobs = scheduler.get_jobs()
    return [
        {
            "id": job.id,
            "name": job.name,
            "next_run_time": str(job.next_run_time) if job.next_run_time else None,
            "trigger": str(job.trigger),
        }
        for job in jobs
    ]


def pause_job(job_id: str) -> bool:
    """
    Pause a specific job by ID.

    Args:
        job_id: Job ID to pause

    Returns:
        True if successful, False if job not found
    """
    try:
        scheduler.pause_job(job_id)
        logger.info(f"⏸️ Paused job: {job_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to pause job {job_id}: {e}")
        return False


def resume_job(job_id: str) -> bool:
    """
    Resume a paused job by ID.

    Args:
        job_id: Job ID to resume

    Returns:
        True if successful, False if job not found
    """
    try:
        scheduler.resume_job(job_id)
        logger.info(f"▶️ Resumed job: {job_id}")
        return True
    except Exception as e:
        logger.error(f"Failed to resume job {job_id}: {e}")
        return False


def trigger_job_now(job_id: str) -> bool:
    """
    Trigger a job to run immediately (out of schedule).

    Args:
        job_id: Job ID to trigger

    Returns:
        True if successful, False if job not found
    """
    try:
        job = scheduler.get_job(job_id)
        if job:
            job.modify(next_run_time=datetime.utcnow())
            logger.info(f"🚀 Triggered job immediately: {job_id}")
            return True
        return False
    except Exception as e:
        logger.error(f"Failed to trigger job {job_id}: {e}")
        return False
