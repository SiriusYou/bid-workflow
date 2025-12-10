"""Guangdong ZFCG (广东省政府采购/公共资源) platform adapter implementation.

Platform: Guangdong Government Procurement/Public Resources (guangdong_zfcg)
Source: https://gdggzy.gov.cn
Playbook: docs/05-automation/rpa/platform_playbooks/guangdong_zfcg.md

Data Fields (platform-specific):
- bidId: 项目编号 (primary key component)
- projectName: 项目名称
- publishTime: 发布时间
- budget: 预算金额
- deadline: 截止时间
- procurer: 采购人
- url: 公告链接
- region: 地区 (广东省)
- useCA: CA证书认证要求
"""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Tuple, Optional
from decimal import Decimal

from src.services.aggregation.platform_adapter import PlatformAdapter

logger = logging.getLogger(__name__)


class GuangdongAdapter(PlatformAdapter):
    """Adapter for Guangdong ZFCG (Guangdong Government Procurement/Public Resources).

    Implementation Notes:
    - Access Method: Official API preferred, web scraping fallback
    - Rate Limiting: 30-minute intervals (1800 seconds) per FR-028
    - Authentication: May require CA certificate verification
    - Regional Focus: Guangdong-specific opportunities

    Deduplication:
    - Primary Key: bidId + source_platform
    - Composite Hash: normalized_title + agency + publication_date (MD5)
    """

    def __init__(self):
        """Initialize Guangdong adapter with platform-specific configuration."""
        super().__init__(
            platform_name="guangdong_zfcg",
            rate_limit_seconds=1800,  # 30 minutes
        )

    async def fetch(
        self,
        days: int = 7,
        max_results: int = 100,
        region: Optional[str] = None,
        _simulate_network_error: bool = False,
    ) -> List[Dict[str, Any]]:
        """Fetch raw opportunities from Guangdong ZFCG platform.

        Args:
            days: Look back period (default: 7 days)
            max_results: Maximum opportunities to return (default: 100)
            region: Regional filter (e.g., "广东省")
            _simulate_network_error: Testing flag to simulate network failure

        Returns:
            List of dictionaries with Guangdong-specific field names

        Platform Fields:
        - bidId: str (required) - 项目编号
        - projectName: str (required) - 项目名称
        - publishTime: str (required) - 发布时间
        - budget: str (optional) - 预算金额
        - deadline: str (optional) - 截止时间
        - procurer: str (optional) - 采购人
        - url: str (required) - 公告链接
        - region: str (optional) - 地区
        - useCA: bool (optional) - CA证书要求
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
            # TODO: Implement actual Guangdong API/scraping logic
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

            return []

    def parse(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Parse Guangdong-specific data to standardized opportunity schema.

        Args:
            raw_data: Dictionary with Guangdong field names

        Returns:
            Dictionary with standardized Opportunity model fields

        Field Mapping:
        - bidId → (used for dedup hash, not stored in Opportunity)
        - projectName → tender_title
        - publishTime → publication_date (parsed to datetime)
        - budget → budget_min/budget_max (parsed from "300万元")
        - deadline → deadline (parsed to datetime)
        - procurer → publishing_agency
        - url → opportunity_url
        - region → raw_content['region']
        - useCA → raw_content['useCA']
        """
        # Extract required fields
        tender_title = raw_data.get("projectName", "")
        publish_time_str = raw_data.get("publishTime", "")
        opportunity_url = raw_data.get("url", "")

        # Extract optional fields
        budget_text = raw_data.get("budget", "")
        deadline_str = raw_data.get("deadline", "")
        procurer = raw_data.get("procurer", "")
        region = raw_data.get("region", "")
        use_ca = raw_data.get("useCA", False)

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
            "region": region if region else None,
            "raw_content": {
                "bidId": raw_data.get("bidId"),
                "region": region,
                "useCA": use_ca,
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
        - source_platform: must equal 'guangdong_zfcg'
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
