"""Opportunity model for discovered tender opportunities.

This model represents opportunities discovered through platform aggregation
(FR-001) and stored after deduplication (FR-002) and validation (FR-003).

Schema matches: docs/03-architecture/data-model/schema.sql (lines 59-86)
"""

from datetime import datetime, timezone
from typing import Optional, List
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Index,
    String,
    Numeric,
    DateTime,
    Text,
    Integer,
    ForeignKey,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base


class Opportunity(Base):
    """Discovered tender opportunity from government procurement platforms.

    Represents opportunities aggregated from 4 platforms (FR-001):
    - ccgp_central: China Government Procurement Network
    - shanghai_zfcg: Shanghai ZFCG
    - guangdong_zfcg: Guangdong ZFCG
    - beijing_ggzy: Beijing GGZY

    Lifecycle:
    1. Discovered via platform adapter (fetch → parse)
    2. Validated against required schema (FR-003)
    3. Deduplicated via composite hash (FR-002)
    4. Inserted with status='active'
    5. Evaluated against subscriptions (FR-009)
    6. Converted to tender (status='converted') or marked inactive

    Deduplication:
    - deduplication_hash = md5(normalized_title + publishing_agency + publication_date)
    - Normalized title: lowercase, whitespace trimmed, punctuation removed

    Validation Failures:
    - status='validation_failed' with human-readable errors in validation_errors array
    - Logged but not inserted into opportunity table
    """

    __tablename__ = "opportunity"

    # Primary key (UUID with server-side generation)
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    # Source platform (enum constraint)
    source_platform: Mapped[str] = mapped_column(
        Text,
        CheckConstraint(
            "source_platform IN ('ccgp_central', 'shanghai_zfcg', 'guangdong_zfcg', 'beijing_ggzy')",
            name="ck_opportunity_source_platform",
        ),
        nullable=False,
        index=True,
    )

    # Core tender information
    tender_title: Mapped[str] = mapped_column(Text, nullable=False)
    publishing_agency: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Budget information (CNY default)
    budget_min: Mapped[Optional[Decimal]] = mapped_column(Numeric, nullable=True)
    budget_max: Mapped[Optional[Decimal]] = mapped_column(Numeric, nullable=True)
    budget_currency: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="CNY"
    )

    # Temporal information
    publication_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Platform URL
    opportunity_url: Mapped[str] = mapped_column(Text, nullable=False)

    # Subscription matching (FR-009)
    match_score: Mapped[Optional[float]] = mapped_column(
        Numeric,
        CheckConstraint(
            "match_score >= 0.0 AND match_score <= 1.0",
            name="ck_opportunity_match_score_range",
        ),
        nullable=True,
    )

    # Lifecycle status
    status: Mapped[str] = mapped_column(
        Text,
        CheckConstraint(
            "status IN ('active', 'inactive', 'converted', 'validation_failed')",
            name="ck_opportunity_status",
        ),
        nullable=False,
        server_default="active",
        index=True,
    )

    # Validation errors (for status='validation_failed')
    validation_errors: Mapped[Optional[List[str]]] = mapped_column(
        ARRAY(Text), nullable=True
    )

    # Raw content preservation
    raw_content: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Deduplication hash (FR-002)
    deduplication_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Conversion tracking (when opportunity → tender)
    converted_to_tender_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("tender.id"), nullable=True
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
            "budget_min IS NULL OR budget_max IS NULL OR budget_min <= budget_max",
            name="ck_opportunity_budget_min_lte_max",
        ),
        # Index for publication date descending (recent first)
        Index("idx_opportunity_publication_date", "publication_date", postgresql_ops={"publication_date": "DESC"}),
        # Index for match score descending (high scores first), partial index
        Index(
            "idx_opportunity_match_score",
            "match_score",
            postgresql_where=text("match_score IS NOT NULL"),
            postgresql_ops={"match_score": "DESC"},
        ),
        # Index for deduplication hash, partial index
        Index(
            "idx_opportunity_dedup_hash",
            "deduplication_hash",
            postgresql_where=text("deduplication_hash IS NOT NULL"),
        ),
        # Full-text search index (GIN)
        Index(
            "idx_opportunity_fulltext",
            func.to_tsvector("simple", text("tender_title || ' ' || COALESCE(publishing_agency, '')")),
            postgresql_using="gin",
        ),
    )

    # Relationships
    # converted_to_tender: Mapped[Optional["Tender"]] = relationship(
    #     "Tender", back_populates="opportunities", foreign_keys=[converted_to_tender_id]
    # )

    def __repr__(self) -> str:
        return (
            f"<Opportunity(id={self.id}, "
            f"source_platform='{self.source_platform}', "
            f"title='{self.tender_title[:50]}...', "
            f"status='{self.status}')>"
        )

    @property
    def is_active(self) -> bool:
        """Check if opportunity is in active state (not converted/inactive/failed)."""
        return self.status == "active"

    @property
    def is_validated(self) -> bool:
        """Check if opportunity passed validation (no validation errors)."""
        return self.status != "validation_failed"

    @property
    def has_budget_range(self) -> bool:
        """Check if opportunity has budget information."""
        return self.budget_min is not None or self.budget_max is not None

    @property
    def has_deadline(self) -> bool:
        """Check if opportunity has a submission deadline."""
        return self.deadline is not None

    @classmethod
    def from_platform_data(cls, platform_data: dict, dedup_hash: str) -> "Opportunity":
        """Create Opportunity instance from parsed platform data.

        Args:
            platform_data: Parsed opportunity data from platform adapter
            dedup_hash: Pre-computed deduplication hash (md5 composite key)

        Returns:
            Opportunity instance ready for insertion

        Example:
            >>> parsed = adapter.parse(raw_data)
            >>> dedup_hash = deduplicator.generate_hash(parsed)
            >>> opportunity = Opportunity.from_platform_data(parsed, dedup_hash)
        """
        return cls(
            source_platform=platform_data["source_platform"],
            tender_title=platform_data["tender_title"],
            publishing_agency=platform_data.get("publishing_agency"),
            budget_min=platform_data.get("budget_min"),
            budget_max=platform_data.get("budget_max"),
            budget_currency=platform_data.get("budget_currency", "CNY"),
            publication_date=platform_data["publication_date"],
            deadline=platform_data.get("deadline"),
            opportunity_url=platform_data["opportunity_url"],
            raw_content=platform_data.get("raw_content"),
            deduplication_hash=dedup_hash,
            status="active",
        )
