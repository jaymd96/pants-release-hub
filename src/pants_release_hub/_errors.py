"""Error hierarchy for release hub operations."""


class ReleaseHubError(Exception):
    """Base error for all release hub operations."""


class AuthError(ReleaseHubError):
    """Authentication or authorization failure (401/403)."""


class ValidationError(ReleaseHubError):
    """Server-side validation failure (400)."""


class ConnectionError(ReleaseHubError):
    """Cannot reach the release hub."""


class NotFoundError(ReleaseHubError):
    """Resource not found (404)."""


class ConflictError(ReleaseHubError):
    """Resource conflict (409), e.g. duplicate release."""


class RetryExhaustedError(ReleaseHubError):
    """All retry attempts exhausted."""
