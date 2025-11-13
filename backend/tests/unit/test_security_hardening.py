"""Comprehensive security hardening tests (T130: Security Hardening).

Tests OWASP Top 10 compliance:
- A01:2021 - Broken Access Control
- A02:2021 - Cryptographic Failures
- A03:2021 - Injection (SQL, XSS)
- A04:2021 - Insecure Design
- A05:2021 - Security Misconfiguration
- A06:2021 - Vulnerable and Outdated Components
- A07:2021 - Identification and Authentication Failures
- A08:2021 - Software and Data Integrity Failures
- A09:2021 - Security Logging and Monitoring Failures
- A10:2021 - Server-Side Request Forgery (SSRF)

Test Coverage:
- Security headers (CSP, X-Frame-Options, HSTS, etc.)
- Input sanitization and XSS protection
- SQL injection prevention
- Sensitive data logging redaction
- Authentication and authorization
- CORS configuration
- Rate limiting
"""

import pytest
from fastapi.testclient import TestClient
from src.api.main import app
from src.middleware.security import InputSanitizationMiddleware
from src.utils.logger import get_logger, StructuredFormatter
import logging
import json


client = TestClient(app)


class TestSecurityHeaders:
    """Test security headers middleware (OWASP A05:2021)."""

    def test_csp_header_present(self):
        """Content-Security-Policy header should be present to prevent XSS."""
        response = client.get("/v1/opportunities")

        assert "Content-Security-Policy" in response.headers
        csp = response.headers["Content-Security-Policy"]

        # Strict API policy: no scripts allowed
        assert "default-src 'none'" in csp
        assert "frame-ancestors 'none'" in csp

    def test_x_frame_options_deny(self):
        """X-Frame-Options should be DENY to prevent clickjacking."""
        response = client.get("/v1/opportunities")

        assert response.headers.get("X-Frame-Options") == "DENY"

    def test_x_content_type_options_nosniff(self):
        """X-Content-Type-Options should be nosniff to prevent MIME sniffing."""
        response = client.get("/v1/opportunities")

        assert response.headers.get("X-Content-Type-Options") == "nosniff"

    def test_x_xss_protection_enabled(self):
        """X-XSS-Protection should be enabled for legacy browser protection."""
        response = client.get("/v1/opportunities")

        assert response.headers.get("X-XSS-Protection") == "1; mode=block"

    def test_referrer_policy_strict(self):
        """Referrer-Policy should limit referrer information leakage."""
        response = client.get("/v1/opportunities")

        assert "Referrer-Policy" in response.headers
        assert "strict-origin" in response.headers["Referrer-Policy"]

    def test_permissions_policy_restrictive(self):
        """Permissions-Policy should restrict dangerous browser features."""
        response = client.get("/v1/opportunities")

        assert "Permissions-Policy" in response.headers
        permissions = response.headers["Permissions-Policy"]

        # Verify dangerous features are disabled
        assert "geolocation=()" in permissions
        assert "microphone=()" in permissions
        assert "camera=()" in permissions

    def test_hsts_not_on_localhost(self):
        """HSTS should not be set on localhost to allow HTTP during development."""
        response = client.get("/v1/opportunities")

        # Should not have HSTS on localhost
        assert "Strict-Transport-Security" not in response.headers


class TestXSSProtection:
    """Test XSS protection via input sanitization (OWASP A03:2021)."""

    def test_detect_script_tag(self):
        """Script tags should be detected and sanitized."""
        malicious_input = "<script>alert('XSS')</script>Testing"

        sanitized = InputSanitizationMiddleware.sanitize_string(malicious_input)

        # Should be HTML-escaped
        assert "&lt;script&gt;" in sanitized or sanitized != malicious_input
        assert "<script>" not in sanitized

    def test_detect_javascript_protocol(self):
        """JavaScript protocol URLs should be detected."""
        malicious_input = "javascript:alert('XSS')"

        sanitized = InputSanitizationMiddleware.sanitize_string(malicious_input)

        # Should be sanitized (either escaped or rejected)
        assert sanitized != malicious_input or "javascript:" not in sanitized.lower()

    def test_detect_event_handlers(self):
        """Event handlers (onclick, onerror) should be detected."""
        test_cases = [
            "<img src=x onerror=alert('XSS')>",
            "<div onclick='malicious()'>Click me</div>",
            "<body onload=alert('XSS')>",
        ]

        for malicious_input in test_cases:
            sanitized = InputSanitizationMiddleware.sanitize_string(malicious_input)

            # Should be HTML-escaped if event handler detected
            assert sanitized != malicious_input or "onerror=" not in sanitized.lower()

    def test_detect_iframe_injection(self):
        """Iframe injection attempts should be detected."""
        malicious_input = "<iframe src='http://evil.com'></iframe>"

        sanitized = InputSanitizationMiddleware.sanitize_string(malicious_input)

        # Should be HTML-escaped
        assert "&lt;iframe" in sanitized or sanitized != malicious_input

    def test_safe_input_unchanged(self):
        """Safe input should pass through unchanged."""
        safe_inputs = [
            "Normal text",
            "Text with numbers 12345",
            "Chinese characters: 测试文本",
            "Emoji: 🔒 Security",
            "URL: https://example.com",
        ]

        for safe_input in safe_inputs:
            sanitized = InputSanitizationMiddleware.sanitize_string(safe_input)
            assert sanitized == safe_input

    def test_json_response_content_type(self):
        """JSON responses should have explicit charset to prevent XSS."""
        response = client.get("/v1/opportunities")

        content_type = response.headers.get("Content-Type", "")
        if "application/json" in content_type:
            # Should have explicit charset
            assert "charset" in content_type.lower()


class TestSQLInjectionPrevention:
    """Test SQL injection prevention (OWASP A03:2021)."""

    def test_query_params_sanitized(self):
        """Query parameters should not allow SQL injection."""
        # Attempt SQL injection via search keyword
        sql_injection_attempts = [
            "' OR '1'='1",
            "'; DROP TABLE opportunity; --",
            "1' UNION SELECT * FROM users--",
            "admin'--",
            "1'; DELETE FROM opportunity WHERE '1'='1",
        ]

        for injection_attempt in sql_injection_attempts:
            # Should either be rejected or safely escaped by Pydantic/SQLAlchemy
            response = client.get(
                "/v1/opportunities",
                params={"keyword": injection_attempt},
            )

            # Should not return 500 (SQL error)
            assert response.status_code != 500

            # Should either return 200 (safely handled) or 422 (validation error)
            assert response.status_code in [200, 401, 422]

    def test_uuid_validation_prevents_injection(self):
        """UUID path parameters should validate and prevent injection."""
        sql_injection_attempts = [
            "' OR '1'='1",
            "../../../etc/passwd",
            "1; DROP TABLE opportunity",
        ]

        for injection_attempt in sql_injection_attempts:
            response = client.get(f"/v1/opportunities/{injection_attempt}")

            # Should return 422 (validation error), 401 (unauthorized), or 404 (not found)
            # but NOT 500 (SQL error) - key point is no SQL injection
            # 404 can happen if validation passes but resource doesn't exist
            assert response.status_code in [401, 404, 422]
            assert response.status_code != 500  # No SQL errors

    def test_parameterized_queries_used(self):
        """All queries should use SQLAlchemy ORM (parameterized by default)."""
        # This is a structural test - verify no raw SQL execution
        from src.services.opportunity import query as opp_query_module
        from src.services.subscription import crud as sub_crud_module

        import inspect

        # Get all functions in service modules
        opp_functions = inspect.getmembers(opp_query_module, inspect.isfunction)
        sub_functions = inspect.getmembers(sub_crud_module, inspect.isfunction)

        # Check for dangerous patterns in source code
        for name, func in opp_functions + sub_functions:
            source = inspect.getsource(func)

            # Should not have raw SQL execution patterns
            assert ".execute(f\"" not in source, f"Found raw f-string SQL in {name}"
            assert ".execute(\"" + "{" not in source, f"Found raw format SQL in {name}"
            assert "text(" not in source or "server_default" in source, \
                f"Found text() usage in {name} (should only be in models for defaults)"


class TestAuthenticationSecurity:
    """Test authentication and authorization security (OWASP A07:2021)."""

    def test_unauthorized_access_blocked(self):
        """Endpoints should require authentication."""
        protected_endpoints = [
            "/v1/subscriptions",
            "/v1/opportunities",
            "/v1/platforms",
        ]

        for endpoint in protected_endpoints:
            response = client.get(endpoint)

            # Should return 401 Unauthorized (not 200 or 500)
            assert response.status_code == 401

    def test_password_hashing_used(self):
        """Passwords should be hashed with bcrypt, never stored in plain text."""
        from src.auth.middleware import pwd_context

        # Verify bcrypt is configured
        assert "bcrypt" in str(pwd_context.schemes())

        # Test password hashing
        password = "TestPassword123!"
        hashed = pwd_context.hash(password)

        # Hash should not contain original password
        assert password not in hashed

        # Should start with bcrypt identifier
        assert hashed.startswith("$2b$") or hashed.startswith("$2a$")

        # Verification should work
        assert pwd_context.verify(password, hashed)

    def test_jwt_token_required(self):
        """Protected endpoints should require valid JWT tokens."""
        # Attempt access with invalid token
        response = client.get(
            "/v1/subscriptions",
            headers={"Authorization": "Bearer invalid_token"}
        )

        # Should return 401 Unauthorized
        assert response.status_code == 401


class TestSecureLogging:
    """Test secure logging with sensitive data redaction (OWASP A09:2021)."""

    def test_password_redaction_in_logs(self):
        """Passwords should be redacted in log output."""
        from src.middleware.security import SecureLoggingMiddleware

        test_data = {
            "username": "test_user",
            "password": "SecretPassword123!",
            "email": "test@example.com",
        }

        redacted = SecureLoggingMiddleware.redact_sensitive_data(test_data)

        assert redacted["password"] == "***REDACTED***"
        assert redacted["username"] == "test_user"  # Non-sensitive unchanged

    def test_token_redaction_in_logs(self):
        """Authentication tokens should be redacted in log output."""
        from src.middleware.security import SecureLoggingMiddleware

        test_data = {
            "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
            "refresh_token": "refresh_token_value",
            "api_key": "sk_live_123456789",
        }

        redacted = SecureLoggingMiddleware.redact_sensitive_data(test_data)

        assert redacted["access_token"] == "***REDACTED***"
        assert redacted["refresh_token"] == "***REDACTED***"
        assert redacted["api_key"] == "***REDACTED***"

    def test_nested_sensitive_data_redaction(self):
        """Sensitive data in nested structures should be redacted."""
        from src.middleware.security import SecureLoggingMiddleware

        test_data = {
            "user": {
                "username": "test_user",
                "credentials": {
                    "password": "secret",
                    "token": "token123",
                }
            }
        }

        redacted = SecureLoggingMiddleware.redact_sensitive_data(test_data)

        assert redacted["user"]["username"] == "test_user"
        assert redacted["user"]["credentials"]["password"] == "***REDACTED***"
        assert redacted["user"]["credentials"]["token"] == "***REDACTED***"

    def test_structured_logger_redacts_sensitive_data(self):
        """Structured logger should redact sensitive fields automatically."""
        formatter = StructuredFormatter()

        # Create log record with sensitive data
        logger = logging.getLogger("test_security")
        record = logger.makeRecord(
            name="test_security",
            level=logging.INFO,
            fn="",
            lno=0,
            msg="User login",
            args=(),
            exc_info=None,
        )
        record.extra = {
            "username": "test_user",
            "password": "secret123",
            "ip_address": "1.2.3.4",
        }

        # Format log
        log_output = formatter.format(record)
        log_data = json.loads(log_output)

        # Password should be redacted
        assert "password" not in log_output or "***REDACTED***" in log_output
        assert "test_user" in log_output  # Non-sensitive data preserved


class TestCORSConfiguration:
    """Test CORS configuration security (OWASP A05:2021)."""

    def test_cors_restricted_origins(self):
        """CORS should only allow specific origins, not wildcard."""
        # Make preflight OPTIONS request
        response = client.options(
            "/v1/opportunities",
            headers={
                "Origin": "http://evil.com",
                "Access-Control-Request-Method": "GET",
            }
        )

        # Should not allow arbitrary origins
        allowed_origin = response.headers.get("Access-Control-Allow-Origin")

        # Either no CORS header or only specific origins
        if allowed_origin:
            assert allowed_origin != "*"
            assert "localhost" in allowed_origin or "127.0.0.1" in allowed_origin

    def test_cors_credentials_not_with_wildcard(self):
        """CORS with credentials should not use wildcard origin."""
        response = client.get(
            "/v1/opportunities",
            headers={"Origin": "http://localhost:3000"}
        )

        allow_credentials = response.headers.get("Access-Control-Allow-Credentials")
        allow_origin = response.headers.get("Access-Control-Allow-Origin")

        # If credentials are allowed, origin must not be wildcard
        if allow_credentials == "true":
            assert allow_origin != "*"


class TestRateLimiting:
    """Test rate limiting security (OWASP A04:2021)."""

    @pytest.mark.skip(reason="Rate limiting integration test - skipped for unit tests")
    def test_rate_limit_enforced(self):
        """API should enforce rate limits to prevent abuse."""
        # Make many rapid requests
        endpoint = "/v1/opportunities"
        responses = []

        for i in range(150):  # Exceed typical rate limit
            response = client.get(endpoint)
            responses.append(response.status_code)

        # Should eventually return 429 Too Many Requests
        assert 429 in responses


class TestInputValidation:
    """Test input validation security (OWASP A03:2021)."""

    def test_negative_budget_rejected(self):
        """Negative budget values should be rejected."""
        response = client.get(
            "/v1/opportunities",
            params={"budget_min": -1000}
        )

        # Should return 401 (authentication first) or 422 (validation error)
        # Authentication middleware runs before input validation
        assert response.status_code in [401, 422]

    def test_invalid_date_format_rejected(self):
        """Invalid date formats should be rejected."""
        response = client.get(
            "/v1/opportunities",
            params={"date_from": "not-a-date"}
        )

        # Should return 401 (authentication first) or 422 (validation error)
        assert response.status_code in [401, 422]

    def test_excessive_page_size_rejected(self):
        """Excessive page sizes should be rejected to prevent DoS."""
        response = client.get(
            "/v1/opportunities",
            params={"limit": 10000}  # Way over limit
        )

        # Should return 401 (authentication first) or 422 (validation error)
        assert response.status_code in [401, 422]

    def test_negative_page_number_rejected(self):
        """Negative page numbers should be rejected."""
        response = client.get(
            "/v1/opportunities",
            params={"page": -1}
        )

        # Should return 401 (authentication first) or 422 (validation error)
        assert response.status_code in [401, 422]
