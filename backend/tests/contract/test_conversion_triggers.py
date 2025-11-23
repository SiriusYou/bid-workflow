"""Contract tests for post-conversion triggers (FR-025).

Tests the PostConversionTriggerCoordinator that executes workflows after
opportunity → bid project conversion:
1. Calendar entry creation (T-3d, T-1d deadline reminders)
2. Default team assignment
3. Document checklist initialization

All triggers are NON-BLOCKING: conversion succeeds even if triggers fail.
"""

import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from unittest.mock import AsyncMock, patch, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.services.opportunity.conversion_triggers import (
    PostConversionTriggerCoordinator,
    PostConversionTriggerError,
)
from src.models.opportunity import Opportunity
from src.models.tender import Tender
from src.models.notification import Notification
from src.models.audit_log import AuditLog


pytestmark = pytest.mark.asyncio


class TestPostConversionTriggerCoordinator:
    """Contract tests for post-conversion trigger coordinator (T100A)."""

    async def test_all_triggers_succeed(self, db_session: AsyncSession):
        """Should execute all triggers successfully and return success=True (FR-025 AC#1-4)."""
        # Setup: Create opportunity and tender
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="测试招标项目",
            publishing_agency="测试采购中心",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/trigger-test",
            deduplication_hash="trigger_hash_001",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        # Capture IDs before they expire
        opportunity_id = opportunity.id

        tender = Tender.from_opportunity(opportunity, project_name="测试项目-001")
        tender.deadline = datetime(2025, 11, 15, 10, 0, tzinfo=timezone.utc)
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        # Execute all triggers
        coordinator = PostConversionTriggerCoordinator(
            db=db_session, actor="test_user@example.com"
        )
        result = await coordinator.execute_all_triggers(
            tender_id=tender_id,
            opportunity_id=opportunity_id,
            assigned_manager_email="manager@example.com",
        )

        # Verify all triggers succeeded
        assert result["success"] is True
        assert len(result["triggers_executed"]) == 3
        assert "calendar_entries" in result["triggers_executed"]
        assert "team_assignment" in result["triggers_executed"]
        assert "document_checklist" in result["triggers_executed"]
        assert len(result["triggers_failed"]) == 0
        assert len(result["errors"]) == 0

        # FR-025 AC#4: Verify execution time <5s (p95)
        assert result["execution_time_ms"] < 5000

    async def test_calendar_entries_created(self, db_session: AsyncSession):
        """Should create T-3d and T-1d deadline reminder notifications (FR-025 AC#1)."""
        # Setup
        opportunity = Opportunity(
            source_platform="shanghai_zfcg",
            tender_title="上海市软件采购",
            publishing_agency="上海市政府采购中心",
            publication_date=datetime(2025, 10, 5, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/calendar",
            deduplication_hash="calendar_hash_001",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        tender = Tender.from_opportunity(opportunity, project_name="上海软件-001")
        tender.deadline = datetime(2025, 11, 20, 15, 0, tzinfo=timezone.utc)
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        # Execute calendar trigger
        coordinator = PostConversionTriggerCoordinator(db=db_session)
        await coordinator._create_calendar_entries(
            tender_id=tender_id,
            opportunity_id=opportunity_id,
            recipient_email="manager@example.com",
        )

        # Verify 2 notifications created
        stmt = (
            select(Notification)
            .where(Notification.notification_type == "deadline_reminder")
            .order_by(Notification.queued_at)
        )
        result = await db_session.execute(stmt)
        notifications = result.scalars().all()

        assert len(notifications) == 2

        # Verify T-3 day reminder
        t3_notification = notifications[0]
        assert "文档准备提醒" in t3_notification.subject
        assert t3_notification.channel == "calendar"
        assert t3_notification.status == "queued"
        assert t3_notification.recipient_user_id is not None  # Placeholder UUID until User model exists
        assert t3_notification.context_metadata["tender_id"] == tender_id
        assert t3_notification.context_metadata["opportunity_id"] == str(opportunity_id)
        assert t3_notification.context_metadata["reminder_type"] == "document_preparation"
        assert t3_notification.context_metadata["trigger_source"] == "post_conversion"
        assert t3_notification.context_metadata["assigned_manager_email"] == "manager@example.com"

        # Verify T-1 day reminder
        t1_notification = notifications[1]
        assert "提交截止提醒" in t1_notification.subject
        assert t1_notification.channel == "calendar"
        assert t1_notification.status == "queued"
        assert t1_notification.recipient_user_id is not None  # Placeholder UUID until User model exists
        assert t1_notification.context_metadata["tender_id"] == tender_id
        assert t1_notification.context_metadata["reminder_type"] == "submission_deadline"
        assert t1_notification.context_metadata["assigned_manager_email"] == "manager@example.com"

    async def test_calendar_creation_no_deadline(self, db_session: AsyncSession):
        """Should skip calendar creation if tender has no deadline."""
        # Setup tender without deadline
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="无截止日期项目",
            publishing_agency="测试机构",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/no-deadline",
            deduplication_hash="no_deadline_hash",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        tender = Tender.from_opportunity(opportunity, project_name="无截止项目-001")
        tender.deadline = None  # No deadline
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        # Execute calendar trigger
        coordinator = PostConversionTriggerCoordinator(db=db_session)
        await coordinator._create_calendar_entries(
            tender_id=tender_id,
            opportunity_id=opportunity_id,
            recipient_email="manager@example.com",
        )

        # Verify no notifications created
        stmt = select(Notification).where(
            Notification.notification_type == "deadline_reminder"
        )
        result = await db_session.execute(stmt)
        notifications = result.scalars().all()
        assert len(notifications) == 0

    async def test_team_assignment_placeholder(self, db_session: AsyncSession):
        """Should log team assignment intent (placeholder until RBAC models exist) (FR-025 AC#2)."""
        # Setup
        opportunity = Opportunity(
            source_platform="beijing_ggzy",
            tender_title="北京市工程项目",
            publishing_agency="北京市公共资源交易中心",
            publication_date=datetime(2025, 10, 10, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/team",
            deduplication_hash="team_hash_001",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        tender = Tender.from_opportunity(opportunity, project_name="北京工程-001")
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        # Execute team assignment trigger
        coordinator = PostConversionTriggerCoordinator(
            db=db_session, actor="system:converter"
        )
        await coordinator._assign_default_team(
            tender_id=tender_id, bid_manager_email="manager@example.com"
        )

        # Verify audit log created
        stmt = (
            select(AuditLog)
            .where(AuditLog.action == "team_assignment_placeholder")
            .where(AuditLog.target == f"tender:{tender_id}")
        )
        result = await db_session.execute(stmt)
        audit_log = result.scalar_one_or_none()

        assert audit_log is not None
        assert audit_log.actor == "system:converter"

    async def test_document_checklist_initialization(self, db_session: AsyncSession):
        """Should extract document requirements from opportunity raw_content (FR-025 AC#3)."""
        # Setup with raw_content containing Chinese document keywords
        opportunity = Opportunity(
            source_platform="guangdong_zfcg",
            tender_title="广东省服务采购",
            publishing_agency="广东省政府采购中心",
            publication_date=datetime(2025, 10, 15, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/checklist",
            deduplication_hash="checklist_hash_001",
            status="active",
            raw_content={
                "requirements": "投标人需提供：1. 营业执照副本复印件；2. 资质证书；3. 法人授权书；4. 技术方案；5. 商务方案；6. 报价单"
            },
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        tender = Tender.from_opportunity(opportunity, project_name="广东服务-001")
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        # Execute checklist initialization trigger
        coordinator = PostConversionTriggerCoordinator(
            db=db_session, actor="system:converter"
        )
        await coordinator._initialize_document_checklist(
            tender_id=tender_id, opportunity_id=opportunity_id
        )

        # Verify audit log created
        stmt = (
            select(AuditLog)
            .where(AuditLog.action == "document_checklist_initialized")
            .where(AuditLog.target == f"tender:{tender_id}")
        )
        result = await db_session.execute(stmt)
        audit_log = result.scalar_one_or_none()

        assert audit_log is not None
        assert audit_log.actor == "system:converter"

    async def test_trigger_failure_is_non_blocking(self, db_session: AsyncSession):
        """Should continue execution when one trigger fails (FR-025 AC#5)."""
        # Setup
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="失败测试项目",
            publishing_agency="测试机构",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/failure",
            deduplication_hash="failure_hash_001",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        # Create REAL tender (so team_assignment and document_checklist can succeed)
        tender = Tender.from_opportunity(opportunity, project_name="失败测试-001")
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        coordinator = PostConversionTriggerCoordinator(db=db_session)

        # Patch _create_calendar_entries to raise exception
        with patch.object(
            coordinator,
            "_create_calendar_entries",
            side_effect=PostConversionTriggerError("Calendar creation failed"),
        ):
            result = await coordinator.execute_all_triggers(
                tender_id=tender_id,  # Use real tender ID
                opportunity_id=opportunity_id,
                assigned_manager_email="manager@example.com",
            )

        # Verify failure recorded but execution continued
        assert result["success"] is False
        assert "calendar_entries" in result["triggers_failed"]
        assert "team_assignment" in result["triggers_executed"]
        assert "document_checklist" in result["triggers_executed"]
        assert result["errors"]["calendar_entries"] == "Calendar creation failed"

        # Verify error logged to audit_log (FR-025 AC#5)
        stmt = select(AuditLog).where(
            AuditLog.action == "trigger_failure:calendar_entries"
        )
        result_log = await db_session.execute(stmt)
        error_log = result_log.scalar_one_or_none()
        assert error_log is not None

    async def test_all_triggers_fail_gracefully(self, db_session: AsyncSession):
        """Should record all failures when all triggers fail."""
        # Setup
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="全部失败测试",
            publishing_agency="测试机构",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/all-fail",
            deduplication_hash="all_fail_hash",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        coordinator = PostConversionTriggerCoordinator(db=db_session)

        # Patch all triggers to fail
        with patch.object(
            coordinator,
            "_create_calendar_entries",
            side_effect=Exception("Calendar failed"),
        ), patch.object(
            coordinator, "_assign_default_team", side_effect=Exception("Team failed")
        ), patch.object(
            coordinator,
            "_initialize_document_checklist",
            side_effect=Exception("Checklist failed"),
        ):
            result = await coordinator.execute_all_triggers(
                tender_id=999,
                opportunity_id=opportunity_id,
                assigned_manager_email="manager@example.com",
            )

        # Verify all failures recorded
        assert result["success"] is False
        assert len(result["triggers_failed"]) == 3
        assert "calendar_entries" in result["triggers_failed"]
        assert "team_assignment" in result["triggers_failed"]
        assert "document_checklist" in result["triggers_failed"]
        assert len(result["errors"]) == 3

    async def test_execution_time_tracking(self, db_session: AsyncSession):
        """Should track execution time in milliseconds (FR-025 AC#4)."""
        # Setup
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="性能测试项目",
            publishing_agency="测试机构",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/perf",
            deduplication_hash="perf_hash_001",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        tender = Tender.from_opportunity(opportunity, project_name="性能测试-001")
        tender.deadline = datetime(2025, 11, 30, tzinfo=timezone.utc)
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        # Execute triggers
        coordinator = PostConversionTriggerCoordinator(db=db_session)
        result = await coordinator.execute_all_triggers(
            tender_id=tender_id,
            opportunity_id=opportunity_id,
            assigned_manager_email="manager@example.com",
        )

        # Verify execution_time_ms is present and reasonable
        assert "execution_time_ms" in result
        assert isinstance(result["execution_time_ms"], (int, float))
        assert result["execution_time_ms"] > 0
        # Should be well under 5 second threshold for unit tests
        assert result["execution_time_ms"] < 1000  # <1s for unit tests

    async def test_tender_not_found_raises_error(self, db_session: AsyncSession):
        """Should raise PostConversionTriggerError when tender not found."""
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="不存在的项目",
            publishing_agency="测试机构",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/notfound",
            deduplication_hash="notfound_hash",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        coordinator = PostConversionTriggerCoordinator(db=db_session)

        # Attempt to create calendar entries for non-existent tender
        with pytest.raises(PostConversionTriggerError, match="Tender .* not found"):
            await coordinator._create_calendar_entries(
                tender_id=999999,  # Non-existent tender ID
                opportunity_id=opportunity_id,
                recipient_email="manager@example.com",
            )

    async def test_opportunity_not_found_raises_error(self, db_session: AsyncSession):
        """Should raise PostConversionTriggerError when opportunity not found."""
        # Create tender without corresponding opportunity
        from src.models.tender import Tender

        tender = Tender(
            source_opportunity_id=uuid4(),  # Non-existent opportunity
            title="孤立的项目",
            publishing_agency="测试机构",
            source_url="https://example.com/tender/orphan",
            status="active",  # Use valid status: 'active', 'documentation', 'budgeting', 'review', 'submission', 'archived', 'withdrawn'
        )
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        coordinator = PostConversionTriggerCoordinator(db=db_session)

        # Attempt to initialize checklist for non-existent opportunity
        with pytest.raises(PostConversionTriggerError, match="Opportunity .* not found"):
            await coordinator._initialize_document_checklist(
                tender_id=tender.id,
                opportunity_id=uuid4(),  # Non-existent opportunity ID
            )

    async def test_coordinator_actor_tracking(self, db_session: AsyncSession):
        """Should track actor in audit logs for all trigger operations."""
        # Setup
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="审计测试项目",
            publishing_agency="测试机构",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/audit",
            deduplication_hash="audit_hash_001",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        tender = Tender.from_opportunity(opportunity, project_name="审计测试-001")
        db_session.add(tender)
        await db_session.commit()
        await db_session.refresh(tender)

        tender_id = tender.id

        # Execute with specific actor
        coordinator = PostConversionTriggerCoordinator(
            db=db_session, actor="user:test_bidmanager@example.com"
        )
        await coordinator._assign_default_team(
            tender_id=tender_id, bid_manager_email="manager@example.com"
        )

        # Verify actor tracked in audit log
        stmt = (
            select(AuditLog)
            .where(AuditLog.action == "team_assignment_placeholder")
            .where(AuditLog.target == f"tender:{tender_id}")
        )
        result = await db_session.execute(stmt)
        audit_log = result.scalar_one_or_none()

        assert audit_log is not None
        assert audit_log.actor == "user:test_bidmanager@example.com"

    async def test_coordinator_catches_unexpected_exception(self, db_session: AsyncSession):
        """Should catch unexpected coordinator-level exceptions and return error structure (defensive path)."""
        # Setup minimal data
        opportunity = Opportunity(
            source_platform="ccgp_central",
            tender_title="异常测试项目",
            publishing_agency="测试机构",
            publication_date=datetime(2025, 10, 1, tzinfo=timezone.utc),
            opportunity_url="https://example.com/opp/unexpected",
            deduplication_hash="unexpected_hash_001",
            status="active",
        )
        db_session.add(opportunity)
        await db_session.commit()
        await db_session.refresh(opportunity)

        opportunity_id = opportunity.id

        coordinator = PostConversionTriggerCoordinator(db=db_session)

        # Force unexpected exception in coordinator by patching _log_trigger_failure
        # to raise RuntimeError AFTER the inner try/except has recorded the failure.
        # This simulates an unexpected error in the error-handling path itself,
        # which should be caught by the outer coordinator catch-all (lines 181-194).
        with patch.object(
            coordinator,
            "_log_trigger_failure",
            side_effect=RuntimeError("Unexpected error in audit logging"),
        ), patch.object(
            coordinator,
            "_create_calendar_entries",
            side_effect=PostConversionTriggerError("Calendar failed"),
        ):
            result = await coordinator.execute_all_triggers(
                tender_id=999999,  # Non-existent tender (will trigger error in first trigger)
                opportunity_id=opportunity_id,
                assigned_manager_email="manager@example.com",
            )

        # Verify coordinator caught the unexpected exception from _log_trigger_failure
        # and returned the coordinator catch-all error structure (lines 181-194)
        assert result["success"] is False
        assert result["triggers_failed"] == ["coordinator_error"]
        assert "coordinator_error" in result["errors"]
        assert "Unexpected error in audit logging" in result["errors"]["coordinator_error"]
        assert "execution_time_ms" in result
        assert result["execution_time_ms"] > 0

    async def test_assign_default_team_tender_not_found(self, db_session: AsyncSession):
        """Should raise PostConversionTriggerError when tender not found in _assign_default_team."""
        coordinator = PostConversionTriggerCoordinator(
            db=db_session, actor="system:converter"
        )

        # Attempt to assign team for non-existent tender
        # (covers lines 307-313: _assign_default_team tender not found branch)
        with pytest.raises(PostConversionTriggerError, match="Tender .* not found"):
            await coordinator._assign_default_team(
                tender_id=999999,  # Non-existent tender ID
                bid_manager_email="manager@example.com",
            )
