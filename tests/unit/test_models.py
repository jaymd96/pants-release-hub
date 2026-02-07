"""Tests for request/result models."""

import pytest

from pants_release_hub._models import (
    PublishRequest,
    PublishResult,
    Release,
    Page,
    build_artifact_url,
)
from pants_release_hub._version import ReleaseType


def _make_request(**overrides) -> PublishRequest:
    defaults = dict(
        product_group="com.example",
        product_name="my-service",
        product_version="1.0.0",
        product_type="helm.v1",
        artifact_url="oci://registry.example.io/my-service:1.0.0",
        manifest_yaml="manifest-version: '1.0'\n",
    )
    defaults.update(overrides)
    return PublishRequest(**defaults)


class TestPublishRequest:
    def test_product_id(self):
        assert _make_request().product_id == "com.example:my-service"

    def test_resolved_release_type_auto(self):
        assert _make_request(product_version="1.0.0").resolved_release_type == ReleaseType.RELEASE

    def test_resolved_release_type_rc(self):
        assert _make_request(product_version="1.0.0-rc1").resolved_release_type == ReleaseType.RELEASE_CANDIDATE

    def test_resolved_release_type_override(self):
        assert _make_request(release_type=ReleaseType.SNAPSHOT).resolved_release_type == ReleaseType.SNAPSHOT

    def test_resolved_channel_auto(self):
        assert _make_request(product_version="1.0.0").resolved_channel == "stable"

    def test_resolved_channel_override(self):
        assert _make_request(channel="beta").resolved_channel == "beta"

    def test_to_api_payload(self):
        req = _make_request(product_version="2.0.0", changelog="Initial", published_by="ci")
        payload = req.to_api_payload()
        assert payload["product_id"] == "com.example:my-service"
        assert payload["version"] == "2.0.0"
        assert payload["metadata"]["release_type"] == "release"
        assert payload["metadata"]["channel"] == "stable"
        assert payload["metadata"]["changelog"] == "Initial"
        assert payload["metadata"]["published_by"] == "ci"

    def test_to_api_payload_minimal(self):
        payload = _make_request().to_api_payload()
        assert "changelog" not in payload["metadata"]
        assert "published_by" not in payload["metadata"]

    def test_to_api_payload_with_labels(self):
        payload = _make_request(labels={"team": "platform"}).to_api_payload()
        assert payload["metadata"]["labels"] == {"team": "platform"}

    def test_frozen(self):
        with pytest.raises(AttributeError):
            _make_request().product_group = "other"  # type: ignore[misc]


class TestPublishResult:
    def test_dry_run_result(self):
        result = PublishResult.dry_run_result(_make_request())
        assert result.success is True
        assert result.dry_run is True
        assert "DRY RUN" in result.message

    def test_from_api_response(self):
        result = PublishResult.from_api_response({"id": "42", "state": "ACTIVE"})
        assert result.success is True
        assert result.release_id == "42"

    def test_failure(self):
        result = PublishResult.failure("boom")
        assert result.success is False
        assert "boom" in result.message


class TestRelease:
    def test_frozen(self):
        r = Release(id="1", product_id="a:b", version="1.0", channel="stable", state="ACTIVE")
        with pytest.raises(AttributeError):
            r.id = "2"  # type: ignore[misc]


class TestPage:
    def test_basic(self):
        releases = (
            Release(id="1", product_id="a:b", version="1.0", channel="stable", state="ACTIVE"),
        )
        page = Page(items=releases, total=1)
        assert page.total == 1
        assert len(page.items) == 1


class TestBuildArtifactUrl:
    def test_with_registry(self):
        assert build_artifact_url(registry="reg.io", product_name="svc", product_version="1.0") == "oci://reg.io/svc:1.0"

    def test_without_registry(self):
        assert build_artifact_url(registry="", product_name="svc", product_version="1.0") == "oci://svc:1.0"
