"""Tests for ApolloHubClient."""

import json
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading

import pytest

from pants_release_hub._client import ApolloHubClient
from pants_release_hub._errors import AuthError, ConnectionError, ReleaseHubError
from pants_release_hub._models import PublishRequest, PublishResult
from pants_release_hub._retry import NO_RETRY


class TestApolloHubClientConfig:
    def test_base_url_trailing_slash_stripped(self):
        client = ApolloHubClient("http://localhost:8000/", retry_policy=NO_RETRY)
        assert client.base_url == "http://localhost:8000"

    def test_headers_without_auth(self):
        client = ApolloHubClient("http://localhost:8000", retry_policy=NO_RETRY)
        assert "Authorization" not in client._headers

    def test_headers_with_auth(self):
        client = ApolloHubClient("http://localhost:8000", auth_token="tok", retry_policy=NO_RETRY)
        assert client._headers["Authorization"] == "Bearer tok"

    def test_url_construction(self):
        client = ApolloHubClient("http://localhost:8000", retry_policy=NO_RETRY)
        assert client._url("/api/v1/releases") == "http://localhost:8000/api/v1/releases"

    def test_dry_run_skips_http(self):
        client = ApolloHubClient("http://unreachable:9999", retry_policy=NO_RETRY)
        req = PublishRequest(
            product_group="com.example", product_name="svc",
            product_version="1.0.0", product_type="helm.v1",
            artifact_url="oci://x/svc:1.0.0", manifest_yaml="m",
            dry_run=True,
        )
        result = client.publish_release(req)
        assert result.success is True
        assert result.dry_run is True

    def test_connection_error_on_unreachable(self):
        client = ApolloHubClient("http://192.0.2.1:1", timeout=1, retry_policy=NO_RETRY)
        req = PublishRequest(
            product_group="com.example", product_name="svc",
            product_version="1.0.0", product_type="helm.v1",
            artifact_url="oci://x/svc:1.0.0", manifest_yaml="m",
        )
        with pytest.raises(ConnectionError, match="Cannot reach"):
            client.publish_release(req)


# Mock HTTP server

class _MockHandler(BaseHTTPRequestHandler):
    response_code = 201
    response_body: dict = {"id": "99", "version": "1.0.0", "state": "ACTIVE"}
    last_request_path = None
    last_request_body: dict = {}
    last_request_headers: dict = {}

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)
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
        pass


@pytest.fixture
def mock_hub():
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
    def test_successful_publish(self, mock_hub):
        client = ApolloHubClient(mock_hub, auth_token="test-token", retry_policy=NO_RETRY)
        req = PublishRequest(
            product_group="com.example", product_name="my-service",
            product_version="1.0.0", product_type="helm.v1",
            artifact_url="oci://registry.io/my-service:1.0.0",
            manifest_yaml="manifest content",
        )
        result = client.publish_release(req)
        assert result.success is True
        assert result.release_id == "99"

    def test_publish_sends_correct_path(self, mock_hub):
        client = ApolloHubClient(mock_hub, retry_policy=NO_RETRY)
        req = PublishRequest(
            product_group="com.example", product_name="svc",
            product_version="1.0.0", product_type="helm.v1",
            artifact_url="oci://x/svc:1.0.0", manifest_yaml="m",
        )
        client.publish_release(req)
        assert _MockHandler.last_request_path == "/api/v1/releases"

    def test_publish_sends_correct_payload(self, mock_hub):
        client = ApolloHubClient(mock_hub, retry_policy=NO_RETRY)
        req = PublishRequest(
            product_group="com.example", product_name="my-svc",
            product_version="2.0.0-rc1", product_type="helm.v1",
            artifact_url="oci://reg/my-svc:2.0.0-rc1",
            manifest_yaml="yaml content",
        )
        client.publish_release(req)
        body = _MockHandler.last_request_body
        assert body["product_id"] == "com.example:my-svc"
        assert body["metadata"]["release_type"] == "release_candidate"
        assert body["metadata"]["channel"] == "beta"

    def test_publish_sends_auth_header(self, mock_hub):
        client = ApolloHubClient(mock_hub, auth_token="secret-token", retry_policy=NO_RETRY)
        req = PublishRequest(
            product_group="com.example", product_name="svc",
            product_version="1.0.0", product_type="helm.v1",
            artifact_url="oci://x/svc:1.0.0", manifest_yaml="m",
        )
        client.publish_release(req)
        assert _MockHandler.last_request_headers.get("Authorization") == "Bearer secret-token"

    def test_health_check_success(self, mock_hub):
        client = ApolloHubClient(mock_hub, retry_policy=NO_RETRY)
        assert client.check_health() is True

    def test_health_check_unreachable(self):
        client = ApolloHubClient("http://192.0.2.1:1", timeout=1, retry_policy=NO_RETRY)
        assert client.check_health() is False
