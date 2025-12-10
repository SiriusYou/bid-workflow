"""Platform poll state model for tracking incremental aggregation.

This model tracks the polling state per platform to enable delta queries
and avoid full-scan overhead (FR-037: Reset poll state after 3 consecutive failures).

Schema matches: docs/03-architecture/data-model/schema.sql
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Index,
    Text,
    Integer,
    Numeric,
    DateTime,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base


class PlatformPollState(Base):
    """Poll state tracking for each platform adapter.

    Enables incremental polling by storing:
    - Last successful poll timestamp
    - Last new opportunity timestamp (for delta queries)
    - Health metrics (response time, success rate, HTML validation)
    - Failure tracking (24h count, consecutive failures)

    Health Status Determination (FR-029):
    - healthy: consecutive_failure_count == 0
    - degraded: 1 <= consecutive_failure_count < 3
    - failing: consecutive_failure_count >= 3

    Reset Logic (FR-037):
    - After 3 consecutive failures: reset last_new_opportunity_timestamp to NULL
    - Forces full poll on next successful attempt
    - Prevents permanent delta query failures

    Platform Coverage (FR-001):
    - ccgp_central: China Government Procurement Network
    - shanghai_zfcg: Shanghai ZFCG
    - guangdong_zfcg: Guangdong ZFCG
    - beijing_ggzy: Beijing GGZY
    """

    __tablename__ = "platform_poll_state"

    # Primary key (UUID with server-side generation)
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    # Platform identifier (unique, enum constraint)
    platform: Mapped[str] = mapped_column(
        Text,
        CheckConstraint(
            "platform IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy')",
            name="ck_platform_poll_state_platform",
        ),
        nullable=False,
        unique=True,
    )

    # Poll timestamps
    last_successful_poll_timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_poll_attempt_timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Poll status
    last_poll_status: Mapped[str] = mapped_column(
        Text,
        CheckConstraint(
            "last_poll_status IN ('success', 'failure', 'in_progress')",
            name="ck_platform_poll_state_last_poll_status",
        ),
        nullable=False,
        server_default="success",
    )
    last_poll_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Delta query timestamp (most recent opportunity publication_date)
    last_new_opportunity_timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Rolling metrics (24-hour window)
    poll_count_24h: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    failure_count_24h: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    consecutive_failure_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )

    # Health status (derived from consecutive failures)
    health_status: Mapped[str] = mapped_column(
        Text,
        CheckConstraint(
            "health_status IN ('healthy', 'degraded', 'failing')",
            name="ck_platform_poll_state_health_status",
        ),
        nullable=False,
        server_default="healthy",
    )

    # Performance metrics (FR-029, FR-036)
    response_time_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    extraction_success_rate: Mapped[Optional[float]] = mapped_column(
        Numeric,
        CheckConstraint(
            "extraction_success_rate >= 0.0 AND extraction_success_rate <= 1.0",
            name="ck_platform_poll_state_extraction_success_rate_range",
        ),
        nullable=True,
    )

    # HTML validation status
    html_validation_status: Mapped[str] = mapped_column(
        Text,
        CheckConstraint(
            "html_validation_status IN ('valid', 'partial', 'invalid')",
            name="ck_platform_poll_state_html_validation_status",
        ),
        nullable=False,
        server_default="valid",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Table constraints
    __table_args__ = (
        CheckConstraint(
            """last_successful_poll_timestamp IS NULL OR
            last_poll_attempt_timestamp IS NULL OR
            last_successful_poll_timestamp <= last_poll_attempt_timestamp""",
            name="ck_platform_poll_state_last_successful_before_attempt",
        ),
        # Unique index on platform
        Index("idx_platform_poll_state_platform", "platform", unique=True),
        # Index for status monitoring
        Index(
            "idx_platform_poll_state_status",
            "last_poll_status",
            "updated_at",
            postgresql_ops={"updated_at": "DESC"},
        ),
        # Index for health monitoring
        Index(
            "idx_platform_poll_state_health",
            "health_status",
            "updated_at",
            postgresql_ops={"updated_at": "DESC"},
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<PlatformPollState(platform='{self.platform}', "
            f"health_status='{self.health_status}', "
            f"consecutive_failures={self.consecutive_failure_count})>"
        )

    @property
    def is_healthy(self) -> bool:
        """Check if platform is in healthy state (no consecutive failures)."""
        return self.health_status == "healthy"

    @property
    def is_degraded(self) -> bool:
        """Check if platform is degraded (1-2 consecutive failures)."""
        return self.health_status == "degraded"

    @property
    def is_failing(self) -> bool:
        """Check if platform is failing (3+ consecutive failures)."""
        return self.health_status == "failing"

    @property
    def should_reset_delta_query(self) -> bool:
        """Check if delta query timestamp should be reset (FR-037).

        Returns True if consecutive_failure_count >= 3, triggering:
        - Set last_new_opportunity_timestamp = NULL
        - Forces full poll on next successful attempt
        """
        return self.consecutive_failure_count >= 3

    def update_health_status(self) -> None:
        """Update health_status based on consecutive_failure_count (FR-029).

        Rules:
        - healthy: consecutive_failure_count == 0
        - degraded: 1 <= consecutive_failure_count < 3
        - failing: consecutive_failure_count >= 3
        """
        if self.consecutive_failure_count == 0:
            self.health_status = "healthy"
        elif self.consecutive_failure_count < 3:
            self.health_status = "degraded"
        else:
            self.health_status = "failing"

    def record_poll_success(
        self,
        response_time_ms: int,
        latest_opportunity_timestamp: Optional[datetime] = None,
    ) -> None:
        """Record successful poll attempt and update state.

        Args:
            response_time_ms: Platform response time in milliseconds
            latest_opportunity_timestamp: Publication date of most recent opportunity

        Updates:
        - last_successful_poll_timestamp: current time
        - last_poll_attempt_timestamp: current time
        - last_poll_status: 'success'
        - consecutive_failure_count: reset to 0
        - health_status: updated via update_health_status()
        - response_time_ms: platform performance metric
        - last_new_opportunity_timestamp: if newer opportunity found
        """
        now = datetime.now(timezone.utc)
        self.last_successful_poll_timestamp = now
        self.last_poll_attempt_timestamp = now
        self.last_poll_status = "success"
        self.consecutive_failure_count = 0
        self.last_poll_error = None
        self.response_time_ms = response_time_ms
        self.poll_count_24h += 1

        # Update delta query timestamp if newer opportunity found
        if latest_opportunity_timestamp:
            if (
                self.last_new_opportunity_timestamp is None
                or latest_opportunity_timestamp > self.last_new_opportunity_timestamp
            ):
                self.last_new_opportunity_timestamp = latest_opportunity_timestamp

        self.update_health_status()

    def record_poll_failure(self, error_message: str, response_time_ms: Optional[int] = None) -> None:
        """Record failed poll attempt and update state.

        Args:
            error_message: Human-readable error description
            response_time_ms: Optional response time if partial failure

        Updates:
        - last_poll_attempt_timestamp: current time
        - last_poll_status: 'failure'
        - consecutive_failure_count: increment
        - health_status: updated via update_health_status()
        - last_poll_error: error message
        - failure_count_24h: increment

        Reset Logic (FR-037):
        - If consecutive_failure_count >= 3 after increment:
          - Set last_new_opportunity_timestamp = NULL
          - Forces full poll on next success
        """
        now = datetime.now(timezone.utc)
        self.last_poll_attempt_timestamp = now
        self.last_poll_status = "failure"
        self.consecutive_failure_count += 1
        self.failure_count_24h += 1
        self.last_poll_error = error_message
        self.poll_count_24h += 1

        if response_time_ms:
            self.response_time_ms = response_time_ms

        # Reset delta query after 3 consecutive failures (FR-037)
        if self.should_reset_delta_query:
            self.last_new_opportunity_timestamp = None

        self.update_health_status()
