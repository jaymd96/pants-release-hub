"""Tests for release hub publishing client (pure functions, no Pants engine)."""

from __future__ import annotations

import json
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading

import pytest

from pants_release_hub._publish import (
    ApolloHubClient,
    PublishAuthError,
    PublishConnectionError,
    PublishError,
    PublishRequest,
    PublishResult,
    PublishValidationError,
    ReleaseType,
    build_artifact_url,
    default_channel_for_release_type,
    detect_release_type,
)


# =============================================================================
# Release type detection
# =============================================================================


class TestDetectReleaseType:
    """Test release type detection from SLS version strings."""

    @pytest.mark.parametrize(
        "version,expected",
        [
            ("1.0.0", ReleaseType.RELEASE),
            ("0.0.1", ReleaseType.RELEASE),
            ("10.20.30", ReleaseType.RELEASE),
        ],
    )
    def test_release_versions(self, version: str, expected: ReleaseType):
        assert detect_release_type(version) == expected

    @pytest.mark.parametrize(
        "version,expected",
        [
            ("1.0.0-rc1", ReleaseType.RELEASE_CANDIDATE),
            ("2.5.0-rc42", ReleaseType.RELEASE_CANDIDATE),
        ],
    )
    def test_release_candidate_versions(self, version: str, expected: ReleaseType):
        assert detect_release_type(version) == expected

    @pytest.mark.parametrize(
        "version,expected",
        [
            ("1.0.0-5-gabcdef", ReleaseType.SNAPSHOT),
            ("2.0.0-1-g0000000", ReleaseType.SNAPSHOT),
        ],
    )
    def test_snapshot_versions(self, version: str, expected: ReleaseType):
        assert detect_release_type(version) == expected

    @pytest.mark.parametrize(
        "version,expected",
        [
            ("1.0.0-rc1-5-gabcdef", ReleaseType.RC_SNAPSHOT),
            ("2.0.0-rc2-1-g0000000", ReleaseType.RC_SNAPSHOT),
        ],
    )
    def test_rc_snapshot_versions(self, version: str, expected: ReleaseType):
        assert detect_release_type(version) == expected

    def test_invalid_version_raises(self):
        with pytest.raises(ValueError, match="Cannot detect"):
            detect_release_type("invalid")

    def test_invalid_prefixed_version(self):
        with pytest.raises(ValueError):
            detect_release_type("v1.0.0")


# =============================================================================
# Default channel mapping
# =============================================================================


class TestDefaultChannel:
    """Test default channel mapping from release type."""

    def test_release_maps_to_stable(self):
        assert default_channel_for_release_type(ReleaseType.RELEASE) == "stable"

    def test_rc_maps_to_beta(self):
        assert default_channel_for_release_type(ReleaseType.RELEASE_CANDIDATE) == "beta"

    def test_snapshot_maps_to_dev(self):
        assert default_channel_for_release_type(ReleaseType.SNAPSHOT) == "dev"

    def test_rc_snapshot_maps_to_dev(self):
        assert default_channel_for_release_type(ReleaseType.RC_SNAPSHOT) == "dev"


# =============================================================================
# PublishRequest
# =============================================================================


class TestPublishRequest:
    """Test PublishRequest dataclass."""

    def _make_request(self, **overrides) -> PublishRequest:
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

    def test_product_id(self):
        req = self._make_request()
        assert req.product_id == "com.example:my-service"

    def test_resolved_release_type_auto(self):
        req = self._make_request(product_version="1.0.0")
        assert req.resolved_release_type == ReleaseType.RELEASE

    def test_resolved_release_type_rc(self):
        req = self._make_request(product_version="1.0.0-rc1")
        assert req.resolved_release_type == ReleaseType.RELEASE_CANDIDATE

    def test_resolved_release_type_override(self):
        req = self._make_request(release_type=ReleaseType.SNAPSHOT)
        assert req.resolved_release_type == ReleaseType.SNAPSHOT

    def test_resolved_channel_auto(self):
        req = self._make_request(product_version="1.0.0")
        assert req.resolved_channel == "stable"

    def test_resolved_channel_override(self):
        req = self._make_request(channel="beta")
        assert req.resolved_channel == "beta"

    def test_to_api_payload(self):
        req = self._make_request(
            product_version="2.0.0",
            changelog="Initial release",
            published_by="ci-bot",
        )
        payload = req.to_api_payload()
        assert payload["product_id"] == "com.example:my-service"
        assert payload["version"] == "2.0.0"
        assert payload["artifact_url"] == "oci://registry.example.io/my-service:1.0.0"
        assert payload["metadata"]["release_type"] == "release"
        assert payload["metadata"]["manifest_yaml"] == "manifest-version: '1.0'\n"
        assert payload["metadata"]["product_type"] == "helm.v1"
        assert payload["metadata"]["channel"] == "stable"
        assert payload["metadata"]["changelog"] == "Initial release"
        assert payload["metadata"]["published_by"] == "ci-bot"

    def test_to_api_payload_minimal(self):
        req = self._make_request()
        payload = req.to_api_payload()
        assert "changelog" not in payload["metadata"]
        assert "published_by" not in payload["metadata"]

    def test_to_api_payload_with_labels(self):
        req = self._make_request(labels={"team": "platform"})
        payload = req.to_api_payload()
        assert payload["metadata"]["labels"] == {"team": "platform"}

    def test_frozen(self):
        req = self._make_request()
        with pytest.raises(AttributeError):
            req.product_group = "other"  # type: ignore[misc]


# =============================================================================
# PublishResult
# =============================================================================


class TestPublishResult:
    """Test PublishResult dataclass."""

    def test_dry_run_result(self):
        req = PublishRequest(
            product_group="com.example",
            product_name="my-service",
            product_version="1.0.0",
            product_type="helm.v1",
            artifact_url="oci://example.io/svc:1.0.0",
            manifest_yaml="m",
        )
        result = PublishResult.dry_run_result(req)
        assert result.success is True
        assert result.dry_run is True
        assert "DRY RUN" in result.message
        assert "com.example:my-service" in result.message
        assert "1.0.0" in result.message
        assert "stable" in result.message

    def test_from_api_response(self):
        response = {"id": "42", "version": "1.0.0", "state": "ACTIVE"}
        result = PublishResult.from_api_response(response)
        assert result.success is True
        assert result.release_id == "42"
        assert result.api_response == response

    def test_failure(self):
        result = PublishResult.failure("something went wrong")
        assert result.success is False
        assert "something went wrong" in result.message


# =============================================================================
# build_artifact_url
# =============================================================================


class TestBuildArtifactUrl:
    """Test OCI artifact URL building."""

    def test_with_registry(self):
        url = build_artifact_url(
            registry="registry.example.io",
            product_name="my-service",
            product_version="1.0.0",
        )
        assert url == "oci://registry.example.io/my-service:1.0.0"

    def test_without_registry(self):
        url = build_artifact_url(
            registry="",
            product_name="my-service",
            product_version="1.0.0",
        )
        assert url == "oci://my-service:1.0.0"

    def test_with_rc_version(self):
        url = build_artifact_url(
            registry="ghcr.io/myorg",
            product_name="api-svc",
            product_version="2.0.0-rc1",
        )
        assert url == "oci://ghcr.io/myorg/api-svc:2.0.0-rc1"


# =============================================================================
# ApolloHubClient
# =============================================================================


class TestApolloHubClient:
    """Test ApolloHubClient configuration."""

    def test_base_url_trailing_slash_stripped(self):
        client = ApolloHubClient("http://localhost:8000/")
        assert client.base_url == "http://localhost:8000"

    def test_headers_without_auth(self):
        client = ApolloHubClient("http://localhost:8000")
        headers = client._headers
        assert headers["Content-Type"] == "application/json"
        assert headers["Accept"] == "application/json"
        assert "Authorization" not in headers

    def test_headers_with_auth(self):
        client = ApolloHubClient("http://localhost:8000", auth_token="my-token")
        headers = client._headers
        assert headers["Authorization"] == "Bearer my-token"

    def test_url_construction(self):
        client = ApolloHubClient("http://localhost:8000")
        assert client._url("/api/v1/releases") == "http://localhost:8000/api/v1/releases"

    def test_dry_run_skips_http(self):
        client = ApolloHubClient("http://unreachable:9999")
        req = PublishRequest(
            product_group="com.example",
            product_name="my-service",
            product_version="1.0.0",
            product_type="helm.v1",
            artifact_url="oci://example.io/svc:1.0.0",
            manifest_yaml="m",
            dry_run=True,
        )
        result = client.publish_release(req)
        assert result.success is True
        assert result.dry_run is True

    def test_connection_error_on_unreachable(self):
        client = ApolloHubClient("http://192.0.2.1:1", timeout=1)  # RFC 5737 TEST-NET
        req = PublishRequest(
            product_group="com.example",
            product_name="svc",
            product_version="1.0.0",
            product_type="helm.v1",
            artifact_url="oci://x/svc:1.0.0",
            manifest_yaml="m",
        )
        with pytest.raises(PublishConnectionError, match="Cannot reach"):
            client.publish_release(req)


# =============================================================================
# ApolloHubClient with mock server
# =============================================================================


class _MockHandler(BaseHTTPRequestHandler):
    """Simple mock HTTP handler for testing."""

    # Class-level state for test configuration
    response_code = 201
    response_body: dict = {"id": "99", "version": "1.0.0", "state": "ACTIVE"}

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)

        # Store the request for assertions
        _MockHandler.last_request_path = self.path
        _MockHandler.last_request_body = json.loads(body) if body else {}
        _MockHandler.last_request_headers = dict(self.headers)

        self.send_response(self.response_code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(self.response_body).encode("utf-8"))

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"status": "ok"}).encode("utf-8"))

    def log_message(self, format, *args):
        pass  # Suppress log output


@pytest.fixture
def mock_hub():
    """Start a mock HTTP server for release hub API testing."""
    # Reset state
    _MockHandler.response_code = 201
    _MockHandler.response_body = {"id": "99", "version": "1.0.0", "state": "ACTIVE"}
    _MockHandler.last_request_path = None
    _MockHandler.last_request_body = {}
    _MockHandler.last_request_headers = {}

    server = HTTPServer(("127.0.0.1", 0), _MockHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever)
    thread.daemon = True
    thread.start()

    yield f"http://127.0.0.1:{port}"

    server.shutdown()


class TestApolloHubClientIntegration:
    """Integration tests with mock HTTP server."""

    def test_successful_publish(self, mock_hub):
        client = ApolloHubClient(mock_hub, auth_token="test-token")
        req = PublishRequest(
            product_group="com.example",
            product_name="my-service",
            product_version="1.0.0",
            product_type="helm.v1",
            artifact_url="oci://registry.io/my-service:1.0.0",
            manifest_yaml="manifest content",
        )

        result = client.publish_release(req)
        assert result.success is True
        assert result.release_id == "99"

    def test_publish_sends_correct_path(self, mock_hub):
        client = ApolloHubClient(mock_hub)
        req = PublishRequest(
            product_group="com.example",
            product_name="svc",
            product_version="1.0.0",
            product_type="helm.v1",
            artifact_url="oci://x/svc:1.0.0",
            manifest_yaml="m",
        )
        client.publish_release(req)
        assert _MockHandler.last_request_path == "/api/v1/releases"

    def test_publish_sends_correct_payload(self, mock_hub):
        client = ApolloHubClient(mock_hub)
        req = PublishRequest(
            product_group="com.example",
            product_name="my-svc",
            product_version="2.0.0-rc1",
            product_type="helm.v1",
            artifact_url="oci://reg/my-svc:2.0.0-rc1",
            manifest_yaml="yaml content",
        )
        client.publish_release(req)

        body = _MockHandler.last_request_body
        assert body["product_id"] == "com.example:my-svc"
        assert body["version"] == "2.0.0-rc1"
        assert body["metadata"]["release_type"] == "release_candidate"
        assert body["metadata"]["channel"] == "beta"

    def test_publish_sends_auth_header(self, mock_hub):
        client = ApolloHubClient(mock_hub, auth_token="secret-token")
        req = PublishRequest(
            product_group="com.example",
            product_name="svc",
            product_version="1.0.0",
            product_type="helm.v1",
            artifact_url="oci://x/svc:1.0.0",
            manifest_yaml="m",
        )
        client.publish_release(req)
        assert _MockHandler.last_request_headers.get("Authorization") == "Bearer secret-token"

    def test_health_check_success(self, mock_hub):
        client = ApolloHubClient(mock_hub)
        assert client.check_health() is True

    def test_health_check_unreachable(self):
        client = ApolloHubClient("http://192.0.2.1:1", timeout=1)
        assert client.check_health() is False


# =============================================================================
# Error types
# =============================================================================


class TestErrorTypes:
    """Test error type hierarchy."""

    def test_publish_error_is_exception(self):
        assert issubclass(PublishError, Exception)

    def test_auth_error_is_publish_error(self):
        assert issubclass(PublishAuthError, PublishError)

    def test_validation_error_is_publish_error(self):
        assert issubclass(PublishValidationError, PublishError)

    def test_connection_error_is_publish_error(self):
        assert issubclass(PublishConnectionError, PublishError)

    def test_error_messages(self):
        e = PublishAuthError("token expired")
        assert str(e) == "token expired"


# =============================================================================
# ReleaseType enum
# =============================================================================


class TestReleaseType:
    """Test ReleaseType enum values."""

    def test_values(self):
        assert ReleaseType.RELEASE == "release"
        assert ReleaseType.RELEASE_CANDIDATE == "release_candidate"
        assert ReleaseType.SNAPSHOT == "snapshot"
        assert ReleaseType.RC_SNAPSHOT == "rc_snapshot"

    def test_all_members(self):
        assert len(ReleaseType) == 4
