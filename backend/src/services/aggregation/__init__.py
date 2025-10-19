"""
Opportunity aggregation services.

This package contains services for:
- Platform polling and opportunity discovery
- APScheduler periodic job scheduling
- Platform health monitoring
- Deduplication logic
"""

from .scheduler import (
    scheduler,
    start_scheduler,
    shutdown_scheduler,
    list_jobs,
    pause_job,
    resume_job,
    trigger_job_now,
)

__all__ = [
    "scheduler",
    "start_scheduler",
    "shutdown_scheduler",
    "list_jobs",
    "pause_job",
    "resume_job",
    "trigger_job_now",
]
