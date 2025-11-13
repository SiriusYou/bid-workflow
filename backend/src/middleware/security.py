"""Security middleware for OWASP Top 10 compliance.

Implements:
- Security headers (CSP, X-Frame-Options, X-Content-Type-Options, HSTS)
- Input sanitization for XSS protection
- Content-Type enforcement
- Security logging and monitoring

Per T130 Security Hardening (Phase 11).
"""

from typing import Callable
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from fastapi import status
import re
import html
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses (OWASP A05:2021 Security Misconfiguration)."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Add security headers to response."""
        response = await call_next(request)

        # Content Security Policy (CSP) - Strict policy for API
        # Prevents XSS by restricting script sources
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; "
            "frame-ancestors 'none'; "
            "base-uri 'none'; "
            "form-action 'none'"
        )

        # X-Frame-Options - Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"

        # X-Content-Type-Options - Prevent MIME sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"

        # X-XSS-Protection - Legacy XSS protection (still good for older browsers)
        response.headers["X-XSS-Protection"] = "1; mode=block"

        # Referrer-Policy - Control referrer information
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions-Policy - Restrict browser features
        response.headers["Permissions-Policy"] = (
            "geolocation=(), "
            "microphone=(), "
            "camera=(), "
            "payment=(), "
            "usb=(), "
            "magnetometer=(), "
            "gyroscope=(), "
            "accelerometer=()"
        )

        # Strict-Transport-Security (HSTS) - Only add in production with HTTPS
        # Note: Disabled in development to avoid forcing HTTPS on localhost
        if not request.url.hostname in ["localhost", "127.0.0.1", "test", "testserver"]:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains; preload"
            )

        return response


class InputSanitizationMiddleware(BaseHTTPMiddleware):
    """Sanitize user inputs to prevent XSS attacks (OWASP A03:2021 Injection).

    Note: This is defense-in-depth. Pydantic validation is primary defense,
    but this catches edge cases and provides additional protection.
    """

    # Patterns for detecting potential XSS payloads
    XSS_PATTERNS = [
        re.compile(r"<script[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL),
        re.compile(r"javascript:", re.IGNORECASE),
        re.compile(r"on\w+\s*=", re.IGNORECASE),  # Event handlers: onclick, onerror, etc.
        re.compile(r"<iframe", re.IGNORECASE),
        re.compile(r"<embed", re.IGNORECASE),
        re.compile(r"<object", re.IGNORECASE),
    ]

    @classmethod
    def sanitize_string(cls, value: str) -> str:
        """Sanitize string input by HTML-escaping dangerous patterns.

        Args:
            value: Input string to sanitize

        Returns:
            Sanitized string with HTML entities escaped
        """
        if not isinstance(value, str):
            return value

        # Check for suspicious patterns
        for pattern in cls.XSS_PATTERNS:
            if pattern.search(value):
                logger.warning(
                    "Potential XSS pattern detected",
                    extra={"pattern": pattern.pattern, "value_length": len(value)},
                )
                # HTML-escape the entire value if suspicious patterns found
                return html.escape(value, quote=True)

        return value

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Sanitize request body for JSON payloads."""
        # Only process JSON payloads
        if request.headers.get("content-type", "").startswith("application/json"):
            try:
                # Get request body
                body = await request.body()
                if body:
                    # Parse JSON
                    import json
                    data = json.loads(body)

                    # Sanitize recursively
                    sanitized_data = self._sanitize_recursive(data)

                    # Replace request body with sanitized version
                    # Note: This modifies the request for downstream handlers
                    from starlette.requests import Request as StarletteRequest

                    async def receive():
                        return {
                            "type": "http.request",
                            "body": json.dumps(sanitized_data).encode(),
                        }

                    # Create new request with sanitized body
                    request = StarletteRequest(request.scope, receive)

            except (json.JSONDecodeError, UnicodeDecodeError):
                # Invalid JSON - let FastAPI validation handle it
                pass

        response = await call_next(request)

        # Ensure JSON responses have explicit charset
        if response.headers.get("content-type", "").startswith("application/json"):
            response.headers["Content-Type"] = "application/json; charset=utf-8"

        return response

    def _sanitize_recursive(self, data):
        """Recursively sanitize dict/list/string data structures."""
        if isinstance(data, dict):
            return {k: self._sanitize_recursive(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._sanitize_recursive(item) for item in data]
        elif isinstance(data, str):
            return self.sanitize_string(data)
        else:
            return data


class SecureLoggingMiddleware(BaseHTTPMiddleware):
    """Ensure sensitive data is not logged (OWASP A09:2021 Security Logging).

    Redacts:
    - Authorization headers
    - Password fields
    - Token fields
    - API keys
    """

    SENSITIVE_HEADERS = {"authorization", "x-api-key", "cookie"}
    SENSITIVE_FIELDS = {"password", "token", "secret", "api_key", "access_token", "refresh_token"}

    @classmethod
    def redact_sensitive_data(cls, data: dict) -> dict:
        """Redact sensitive fields from data structure.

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
            if any(sensitive in key_lower for sensitive in cls.SENSITIVE_FIELDS):
                redacted[key] = "***REDACTED***"
            elif isinstance(value, dict):
                redacted[key] = cls.redact_sensitive_data(value)
            elif isinstance(value, list):
                redacted[key] = [
                    cls.redact_sensitive_data(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                redacted[key] = value

        return redacted

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Log request/response with sensitive data redacted."""
        # Redact sensitive headers
        safe_headers = {
            k: v for k, v in request.headers.items()
            if k.lower() not in self.SENSITIVE_HEADERS
        }

        # Log request (excluding sensitive data)
        logger.info(
            "HTTP Request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "client_ip": request.client.host if request.client else None,
                "headers": safe_headers,
            },
        )

        # Process request
        response = await call_next(request)

        # Log response status
        logger.info(
            "HTTP Response",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
            },
        )

        return response
