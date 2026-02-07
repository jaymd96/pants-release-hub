"""General-purpose release hub publishing client."""

from pants_release_hub._errors import (
    AuthError,
    ConflictError,
    ConnectionError,
    NotFoundError,
    ReleaseHubError,
    RetryExhaustedError,
    ValidationError,
)
from pants_release_hub._version import (
    ReleaseType,
    VersionFormat,
    VersionInfo,
    default_channel_for_release_type,
    detect_release_type,
    detect_version,
)
from pants_release_hub._models import (
    Page,
    PublishRequest,
    PublishResult,
    Release,
    build_artifact_url,
)
from pants_release_hub._client import ApolloHubClient
from pants_release_hub._retry import NO_RETRY, RetryPolicy

__all__ = [
    # Client
    "ApolloHubClient",
    # Models
    "Page",
    "PublishRequest",
    "PublishResult",
    "Release",
    "build_artifact_url",
    # Version
    "ReleaseType",
    "VersionFormat",
    "VersionInfo",
    "default_channel_for_release_type",
    "detect_release_type",
    "detect_version",
    # Retry
    "NO_RETRY",
    "RetryPolicy",
    # Errors
    "AuthError",
    "ConflictError",
    "ConnectionError",
    "NotFoundError",
    "ReleaseHubError",
    "RetryExhaustedError",
    "ValidationError",
]
