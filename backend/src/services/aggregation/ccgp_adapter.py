"""CCGP (中国政府采购网) platform adapter implementation.

Platform: China Government Procurement Network (ccgp_central)
Source: https://www.ccgp.gov.cn
Playbook: docs/05-automation/rpa/platform_playbooks/ccgp_central.md

Data Fields (platform-specific):
- noticeId: 公告编号 (primary key component)
- title: 项目名称
- publishTime: 发布时间
- budget: 预算金额
- deadline: 截止时间
- procurer: 采购人
- attachments: 附件列表
- url: 公告链接
"""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Tuple, Optional
from decimal import Decimal

from src.services.aggregation.platform_adapter import PlatformAdapter

logger = logging.getLogger(__name__)


class CCGPAdapter(PlatformAdapter):
    """Adapter for CCGP (China Government Procurement Network).

    Implementation Notes:
    - Access Method: Official API preferred, web scraping fallback
    - Rate Limiting: 30-minute intervals (1800 seconds) per FR-028
    - Polling Window: Avoid 00:00-02:00 maintenance window
    - Authentication: Read-only service account (minimum privilege)
    - Attachments: Download PDF/ZIP, calculate SHA256, preserve original filename

    Deduplication:
    - Primary Key: noticeId + source_platform
    - Composite Hash: normalized_title + agency + publication_date (MD5)
    """

    def __init__(self):
        """Initialize CCGP adapter with platform-specific configuration."""
        super().__init__(
            platform_name="ccgp_central",
            rate_limit_seconds=1800,  # 30 minutes
        )

    async def fetch(
        self,
        days: int = 7,
        max_results: int = 100,
        _simulate_network_error: bool = False,
    ) -> List[Dict[str, Any]]:
        """Fetch raw opportunities from CCGP platform.

        Args:
            days: Look back period (default: 7 days)
            max_results: Maximum opportunities to return (default: 100)
            _simulate_network_error: Testing flag to simulate network failure

        Returns:
            List of dictionaries with CCGP-specific field names

        Platform Fields:
        - noticeId: str (required) - 公告编号
        - title: str (required) - 项目名称
        - publishTime: str (required) - 发布时间
        - budget: str (optional) - 预算金额
        - deadline: str (optional) - 截止时间
        - procurer: str (optional) - 采购人
        - attachments: List[Dict] (optional) - 附件列表
        - url: str (required) - 公告链接
        """
        start_time = datetime.now(timezone.utc)

        # Simulate network error for testing (FR-037)
        if _simulate_network_error:
            logger.error(f"[{self.platform_name}] Simulated network error")
            self._update_health_metrics(
                response_time_ms=0,
                success=False,
                check_time=start_time,
            )
            return []

        try:
            # TODO: Implement actual CCGP API/scraping logic
            # For now, return empty list (will fail contract tests in RED phase)
            logger.warning(f"[{self.platform_name}] fetch() not yet implemented - returning empty list")

            end_time = datetime.now(timezone.utc)
            response_time_ms = int((end_time - start_time).total_seconds() * 1000)

            self._update_health_metrics(
                response_time_ms=response_time_ms,
                success=True,
                check_time=end_time,
            )

            return []

        except Exception as e:
            logger.exception(f"[{self.platform_name}] Fetch failed: {e}")

            end_time = datetime.now(timezone.utc)
            response_time_ms = int((end_time - start_time).total_seconds() * 1000)

            self._update_health_metrics(
                response_time_ms=response_time_ms,
                success=False,
                check_time=end_time,
            )

            # Never raise exceptions (FR-037: graceful degradation)
            return []

    def parse(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Parse CCGP-specific data to standardized opportunity schema.

        Args:
            raw_data: Dictionary with CCGP field names

        Returns:
            Dictionary with standardized Opportunity model fields

        Field Mapping:
        - noticeId → (used for dedup hash, not stored in Opportunity)
        - title → tender_title
        - publishTime → publication_date (parsed to datetime)
        - budget → budget_min/budget_max (parsed from "50-80万元")
        - deadline → deadline (parsed to datetime)
        - procurer → publishing_agency
        - url → opportunity_url
        - attachments → raw_content['attachments']
        """
        # Extract required fields
        tender_title = raw_data.get("title", "")
        publish_time_str = raw_data.get("publishTime", "")
        opportunity_url = raw_data.get("url", "")

        # Extract optional fields
        budget_text = raw_data.get("budget", "")
        deadline_str = raw_data.get("deadline", "")
        procurer = raw_data.get("procurer", "")
        attachments = raw_data.get("attachments", [])

        # Parse budget range
        budget_min, budget_max = self._parse_budget_range(budget_text)

        # Parse dates
        publication_date = self._parse_datetime(publish_time_str)
        deadline = self._parse_datetime(deadline_str)

        # Build standardized opportunity
        standardized = {
            "source_platform": self.platform_name,
            "tender_title": tender_title,
            "publishing_agency": procurer if procurer else None,
            "budget_min": budget_min,
            "budget_max": budget_max,
            "budget_currency": "CNY",
            "publication_date": publication_date,
            "deadline": deadline,
            "opportunity_url": opportunity_url,
            "attachments": attachments,  # Keep attachments at top level for contract tests
            "raw_content": {
                "noticeId": raw_data.get("noticeId"),
                "attachments": attachments,
            },
        }

        return standardized

    def validate(self, opportunity: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate standardized opportunity has required fields.

        Args:
            opportunity: Parsed opportunity with standardized schema

        Returns:
            Tuple of (is_valid, error_messages)

        Required Fields (FR-003):
        - source_platform: must equal 'ccgp_central'
        - tender_title: non-empty string
        - publication_date: datetime object

        Optional Validation:
        - budget_min <= budget_max (if both present)
        - opportunity_url: non-empty string
        """
        errors = []

        # Validate source platform
        if opportunity.get("source_platform") != self.platform_name:
            errors.append(
                f"Invalid source_platform: expected '{self.platform_name}', "
                f"got '{opportunity.get('source_platform')}'"
            )

        # Validate tender title
        tender_title = opportunity.get("tender_title")
        if not tender_title or not isinstance(tender_title, str) or not tender_title.strip():
            errors.append("Missing or empty tender_title")

        # Validate publication date
        publication_date = opportunity.get("publication_date")
        if not publication_date or not isinstance(publication_date, datetime):
            errors.append("Missing or invalid publication_date (must be datetime object)")

        # Validate budget range
        budget_min = opportunity.get("budget_min")
        budget_max = opportunity.get("budget_max")
        if budget_min is not None and budget_max is not None:
            if budget_min > budget_max:
                errors.append(f"Invalid budget range: min={budget_min} > max={budget_max}")

        # Validate opportunity URL
        opportunity_url = opportunity.get("opportunity_url")
        if not opportunity_url or not isinstance(opportunity_url, str) or not opportunity_url.strip():
            errors.append("Missing or empty opportunity_url")

        is_valid = len(errors) == 0
        return is_valid, errors
