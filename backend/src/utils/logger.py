"""Structured logging utilities with security-aware configuration.

Provides centralized logger with:
- Structured JSON logging
- Sensitive data redaction
- Request context tracking
- Performance metrics

Per T130 Security Hardening (Phase 11).
"""

import logging
import sys
from typing import Any, Dict, Optional
import json
from datetime import datetime


class StructuredFormatter(logging.Formatter):
    """JSON formatter for structured logging with sensitive data redaction."""

    SENSITIVE_KEYS = {
        "password", "token", "secret", "api_key", "access_token",
        "refresh_token", "authorization", "cookie", "session_id"
    }

    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON with sensitive data redacted.

        Args:
            record: Log record to format

        Returns:
            JSON-formatted log string
        """
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # Add extra fields from record (with redaction)
        if hasattr(record, "extra") and isinstance(record.extra, dict):
            log_data.update(self._redact_sensitive(record.extra))

        return json.dumps(log_data, default=str)

    def _redact_sensitive(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively redact sensitive fields from data structure.

        Args:
            data: Dictionary potentially containing sensitive data

        Returns:
            Dictionary with sensitive values redacted
        """
        if not isinstance(data, dict):
            return data

        redacted = {}
        for key, value in data.items():
            key_lower = key.lower()

            # Check if key is sensitive
            if any(sensitive in key_lower for sensitive in self.SENSITIVE_KEYS):
                redacted[key] = "***REDACTED***"
            elif isinstance(value, dict):
                redacted[key] = self._redact_sensitive(value)
            elif isinstance(value, list):
                redacted[key] = [
                    self._redact_sensitive(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                redacted[key] = value

        return redacted


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """Get or create a structured logger with security-aware configuration.

    Args:
        name: Logger name (typically __name__)
        level: Logging level (default: INFO)

    Returns:
        Configured logger instance

    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("User logged in", extra={"user_id": "123", "ip": "1.2.3.4"})
    """
    logger = logging.getLogger(name)

    # Skip configuration if already configured
    if logger.hasHandlers():
        return logger

    logger.setLevel(level)

    # Console handler with structured formatter
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(StructuredFormatter())

    logger.addHandler(console_handler)

    # Prevent log propagation to root logger
    logger.propagate = False

    return logger


# Security-specific logger for audit trails
security_logger = get_logger("security", level=logging.INFO)


def log_security_event(
    event_type: str,
    user_id: Optional[str] = None,
    resource: Optional[str] = None,
    action: Optional[str] = None,
    status: str = "success",
    **kwargs
):
    """Log security-relevant events for audit trail.

    Args:
        event_type: Type of security event (login, permission_denied, etc.)
        user_id: User ID performing the action
        resource: Resource being accessed
        action: Action being performed
        status: Status of action (success, failure, denied)
        **kwargs: Additional context fields

    Example:
        >>> log_security_event(
        ...     "permission_denied",
        ...     user_id="user123",
        ...     resource="opportunity/456",
        ...     action="delete",
        ...     status="denied"
        ... )
    """
    extra_data = {
        "event_type": event_type,
        "user_id": user_id,
        "resource": resource,
        "action": action,
        "status": status,
        **kwargs
    }

    # Log at appropriate level based on status
    if status in ["failure", "denied", "error"]:
        security_logger.warning(f"Security event: {event_type}", extra=extra_data)
    else:
        security_logger.info(f"Security event: {event_type}", extra=extra_data)
