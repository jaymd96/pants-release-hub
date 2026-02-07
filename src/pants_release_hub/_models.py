"""Request and result models for release hub operations."""

from dataclasses import dataclass, field
from typing import Any, Optional

from pants_release_hub._version import (
    ReleaseType,
    default_channel_for_release_type,
    detect_release_type,
)


@dataclass(frozen=True)
class PublishRequest:
    """Request to publish a release to a release hub."""

    product_group: str
    product_name: str
    product_version: str
    product_type: str
    artifact_url: str
    manifest_yaml: str

    channel: Optional[str] = None
    release_type: Optional[ReleaseType] = None
    changelog: Optional[str] = None
    published_by: Optional[str] = None
    labels: dict[str, str] = field(default_factory=dict)
    dry_run: bool = False

    @property
    def product_id(self) -> str:
        return f"{self.product_group}:{self.product_name}"

    @property
    def resolved_release_type(self) -> ReleaseType:
        if self.release_type is not None:
            return self.release_type
        return detect_release_type(self.product_version)

    @property
    def resolved_channel(self) -> str:
        if self.channel is not None:
            return self.channel
        return default_channel_for_release_type(self.resolved_release_type)

    def to_api_payload(self) -> dict[str, Any]:
        """Build the API request payload for POST /api/v1/releases."""
        return {
            "product_id": self.product_id,
            "version": self.product_version,
            "artifact_url": self.artifact_url,
            "metadata": {
                "release_type": self.resolved_release_type.value,
                "manifest_yaml": self.manifest_yaml,
                "product_type": self.product_type,
                "channel": self.resolved_channel,
                **({"changelog": self.changelog} if self.changelog else {}),
                **({"published_by": self.published_by} if self.published_by else {}),
                **({"labels": self.labels} if self.labels else {}),
            },
        }


@dataclass(frozen=True)
class PublishResult:
    """Result of publishing to a release hub."""

    success: bool
    release_id: Optional[str] = None
    message: str = ""
    dry_run: bool = False
    api_response: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def dry_run_result(cls, request: PublishRequest) -> "PublishResult":
        return cls(
            success=True,
            message=(
                f"[DRY RUN] Would publish {request.product_id} "
                f"v{request.product_version} to channel {request.resolved_channel}"
            ),
            dry_run=True,
        )

    @classmethod
    def from_api_response(cls, response: dict[str, Any]) -> "PublishResult":
        return cls(
            success=True,
            release_id=str(response.get("id", "")),
            message=f"Published release {response.get('id', 'unknown')}",
            api_response=response,
        )

    @classmethod
    def failure(cls, message: str) -> "PublishResult":
        return cls(success=False, message=message)


@dataclass(frozen=True)
class Release:
    """A release record from the hub."""

    id: str
    product_id: str
    version: str
    channel: str
    state: str
    artifact_url: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Page:
    """A paginated page of results."""

    items: tuple[Release, ...]
    total: int
    page: int = 1
    page_size: int = 20
    has_next: bool = False


def build_artifact_url(
    *,
    registry: str,
    product_name: str,
    product_version: str,
) -> str:
    """Build an OCI artifact URL for a published Docker image."""
    if registry:
        return f"oci://{registry}/{product_name}:{product_version}"
    return f"oci://{product_name}:{product_version}"
