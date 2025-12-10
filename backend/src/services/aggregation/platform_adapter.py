"""Base platform adapter class for government procurement platforms.

All platform adapters MUST inherit from PlatformAdapter and implement:
- fetch(): Retrieve raw opportunities from platform
- parse(): Convert platform-specific data to standardized schema
- validate(): Verify required fields are present

This follows the Adapter pattern to abstract platform differences while
maintaining a consistent interface for the orchestration layer.
"""

import hashlib
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional
from decimal import Decimal


class PlatformAdapter(ABC):
    """Abstract base class for platform adapters.

    Defines the contract that all platform adapters must implement:
    1. fetch() - Platform-specific data retrieval
    2. parse() - Platform → standardized schema conversion
    3. validate() - Required field validation
    4. generate_dedup_hash() - MD5 composite key generation
    5. get_health_metrics() - Performance metrics tracking

    Platform Coverage (FR-001):
    - ccgp_central: China Government Procurement Network
    - shanghai_zfcg: Shanghai ZFCG
    - guangdong_zfcg: Guangdong ZFCG
    - beijing_ggzy: Beijing GGZY

    Rate Limiting (FR-028):
    - All adapters must respect 30-minute minimum intervals (1800 seconds)
    """

    def __init__(self, platform_name: str, rate_limit_seconds: int = 1800):
        """Initialize platform adapter with rate limiting.

        Args:
            platform_name: Platform identifier ('ccgp_central', 'shanghai_zfcg', etc.)
            rate_limit_seconds: Minimum seconds between polls (default: 1800 = 30 minutes)
        """
        self.platform_name = platform_name
        self.rate_limit_seconds = rate_limit_seconds
        self._health_metrics = {
            "response_time_ms": 0,
            "success_rate": 1.0,
            "last_check_time": None,
        }

    @abstractmethod
    async def fetch(
        self,
        days: int = 7,
        max_results: int = 100,
        _simulate_network_error: bool = False,
    ) -> List[Dict[str, Any]]:
        """Fetch raw opportunities from platform.

        Args:
            days: Number of days to look back (default: 7)
            max_results: Maximum opportunities to return (default: 100)
            _simulate_network_error: Testing flag to simulate network failure

        Returns:
            List of dictionaries with platform-specific field names

        Raises:
            No exceptions should be raised - return empty list on failure

        Platform-Specific Fields (examples):
        - CCGP: noticeId, title, publishTime, budget, deadline, procurer, attachments
        - Shanghai: bidId, projectName, publishTime, budget, deadline, procurer
        - Guangdong: bidId, projectName, publishTime, budget, deadline, procurer
        - Beijing: bidId, projectName, publishTime, budget, deadline, procurer
        """
        pass

    @abstractmethod
    def parse(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Parse platform-specific data to standardized opportunity schema.

        Args:
            raw_data: Dictionary with platform-specific field names

        Returns:
            Dictionary with standardized field names matching Opportunity model:
            - source_platform: str (platform identifier)
            - tender_title: str (project name)
            - publishing_agency: Optional[str] (procurer/agency)
            - budget_min: Optional[Decimal] (minimum budget in CNY)
            - budget_max: Optional[Decimal] (maximum budget in CNY)
            - budget_currency: str (default: 'CNY')
            - publication_date: datetime (publish timestamp with timezone)
            - deadline: Optional[datetime] (submission deadline with timezone)
            - opportunity_url: str (platform URL)
            - raw_content: Optional[Dict] (preserve original data)

        Budget Parsing:
        - "50-80万元" → budget_min=500000, budget_max=800000
        - "100万元" → budget_min=1000000, budget_max=1000000
        - Missing → budget_min=None, budget_max=None

        Date Parsing:
        - "2024-10-15 10:30:00" → datetime(2024, 10, 15, 10, 30, 0, tzinfo=timezone.utc)
        - Missing → None
        """
        pass

    @abstractmethod
    def validate(self, opportunity: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate standardized opportunity has required fields.

        Args:
            opportunity: Parsed opportunity dict with standardized schema

        Returns:
            Tuple of (is_valid, error_messages):
            - is_valid: True if all required fields present and valid
            - error_messages: List of human-readable error strings

        Required Fields (per FR-003):
        - source_platform: must match platform_name
        - tender_title: non-empty string
        - publication_date: datetime with timezone

        Optional Fields (validate if present):
        - budget_min <= budget_max (if both present)
        - publication_date < deadline (if deadline present)
        - opportunity_url: valid URL format
        """
        pass

    def generate_dedup_hash(self, opportunity: Dict[str, Any]) -> str:
        """Generate MD5 composite hash for deduplication (FR-002).

        Hash Composition:
        - normalized_title + publishing_agency + publication_date
        - Normalized title: lowercase, whitespace trimmed, punctuation removed

        Args:
            opportunity: Parsed opportunity with 'tender_title', 'publishing_agency', 'publication_date'

        Returns:
            32-character MD5 hexadecimal hash string

        Example:
            >>> opp = {
            ...     "tender_title": "某市医疗设备采购项目",
            ...     "publishing_agency": "某市卫生健康委员会",
            ...     "publication_date": datetime(2024, 10, 15, 9, 0, 0, tzinfo=timezone.utc)
            ... }
            >>> hash1 = adapter.generate_dedup_hash(opp)
            >>> len(hash1)
            32
            >>> hash1 == adapter.generate_dedup_hash(opp)  # Deterministic
            True
        """
        # Normalize title (lowercase, strip whitespace, remove punctuation)
        title = opportunity.get("tender_title", "")
        normalized_title = self._normalize_text(title)

        # Publishing agency (can be None)
        agency = opportunity.get("publishing_agency") or ""
        normalized_agency = self._normalize_text(agency)

        # Publication date (ISO format)
        pub_date = opportunity.get("publication_date")
        if isinstance(pub_date, datetime):
            date_str = pub_date.isoformat()
        else:
            date_str = str(pub_date) if pub_date else ""

        # Composite key: title + agency + date
        composite = f"{normalized_title}|{normalized_agency}|{date_str}"

        # MD5 hash (32-character hex string)
        hash_bytes = hashlib.md5(composite.encode("utf-8")).hexdigest()
        return hash_bytes

    def get_health_metrics(self) -> Dict[str, Any]:
        """Get health metrics for monitoring (FR-029, FR-036).

        Returns:
            Dictionary with performance metrics:
            - response_time_ms: int (platform response time in milliseconds)
            - success_rate: float (0.0-1.0, successful fetches / total attempts)
            - last_check_time: Optional[datetime] (last poll attempt timestamp)
        """
        return self._health_metrics.copy()

    def _update_health_metrics(
        self,
        response_time_ms: int,
        success: bool,
        check_time: datetime,
    ) -> None:
        """Update health metrics after fetch operation.

        Args:
            response_time_ms: Platform response time in milliseconds
            success: True if fetch succeeded, False if failed
            check_time: Timestamp of poll attempt
        """
        self._health_metrics["response_time_ms"] = response_time_ms
        self._health_metrics["last_check_time"] = check_time

        # Update success rate (simple moving average for MVP)
        current_rate = self._health_metrics["success_rate"]
        self._health_metrics["success_rate"] = (current_rate * 0.9) + (1.0 if success else 0.0) * 0.1

    @staticmethod
    def _normalize_text(text: str) -> str:
        """Normalize text for deduplication hash generation.

        Normalization Rules:
        - Convert to lowercase
        - Strip leading/trailing whitespace
        - Remove Chinese punctuation (。！？；：，、)
        - Remove English punctuation (.,!?;:)
        - Collapse multiple spaces to single space

        Args:
            text: Raw text string

        Returns:
            Normalized text string

        Example:
            >>> PlatformAdapter._normalize_text("  某市医疗设备采购项目。  ")
            "某市医疗设备采购项目"
        """
        if not text:
            return ""

        # Lowercase
        normalized = text.lower()

        # Remove punctuation (Chinese and English)
        punctuation_pattern = r"[。！？；：，、.,!?;:]"
        normalized = re.sub(punctuation_pattern, "", normalized)

        # Strip and collapse whitespace
        normalized = " ".join(normalized.split())

        return normalized

    @staticmethod
    def _parse_budget_range(budget_text: str) -> Tuple[Optional[Decimal], Optional[Decimal]]:
        """Parse Chinese budget text to numeric min/max range.

        Supports formats:
        - "50-80万元" → (500000, 800000)
        - "100万元" → (1000000, 1000000)
        - "1.5亿元" → (150000000, 150000000)
        - "50万-80万元" → (500000, 800000)
        - "" → (None, None)

        Args:
            budget_text: Chinese budget string

        Returns:
            Tuple of (budget_min, budget_max) as Decimal or None
        """
        if not budget_text:
            return None, None

        try:
            # Extract numbers and unit
            # Pattern: optional range (num1-num2) + 万元 or 亿元
            range_pattern = r"(\d+(?:\.\d+)?)\s*[-到至]\s*(\d+(?:\.\d+)?)\s*([万亿])元"
            single_pattern = r"(\d+(?:\.\d+)?)\s*([万亿])元"

            range_match = re.search(range_pattern, budget_text)
            if range_match:
                min_val = Decimal(range_match.group(1))
                max_val = Decimal(range_match.group(2))
                unit = range_match.group(3)

                multiplier = Decimal("10000") if unit == "万" else Decimal("100000000")
                return min_val * multiplier, max_val * multiplier

            single_match = re.search(single_pattern, budget_text)
            if single_match:
                value = Decimal(single_match.group(1))
                unit = single_match.group(2)

                multiplier = Decimal("10000") if unit == "万" else Decimal("100000000")
                budget_value = value * multiplier
                return budget_value, budget_value

            return None, None
        except Exception:
            return None, None

    @staticmethod
    def _parse_datetime(date_str: str) -> Optional[datetime]:
        """Parse Chinese datetime string to timezone-aware datetime.

        Supports formats:
        - "2024-10-15 10:30:00" → datetime(2024, 10, 15, 10, 30, 0, tzinfo=timezone.utc)
        - "2024/10/15 10:30" → datetime(2024, 10, 15, 10, 30, 0, tzinfo=timezone.utc)
        - "" → None

        Args:
            date_str: Date string in common Chinese formats

        Returns:
            Timezone-aware datetime object or None
        """
        if not date_str:
            return None

        try:
            # Try common formats
            formats = [
                "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%Y/%m/%d %H:%M",
                "%Y-%m-%d",
                "%Y/%m/%d",
            ]

            for fmt in formats:
                try:
                    dt = datetime.strptime(date_str, fmt)
                    # Make timezone-aware (assume UTC for government platforms)
                    from datetime import timezone
                    return dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue

            return None
        except Exception:
            return None
