"""Apollo Hub HTTP client with retry support."""

import json
import urllib.error
import urllib.request
from typing import Any, Optional

from pants_release_hub._errors import (
    AuthError,
    ConflictError,
    ConnectionError,
    NotFoundError,
    ReleaseHubError,
    ValidationError,
)
from pants_release_hub._models import (
    Page,
    PublishRequest,
    PublishResult,
    Release,
)
from pants_release_hub._retry import NO_RETRY, RetryPolicy, retry


class ApolloHubClient:
    """HTTP client for Apollo Hub API.

    Uses urllib.request (stdlib) to avoid external HTTP library dependencies.
    Supports configurable retry with exponential backoff.
    """

    def __init__(
        self,
        base_url: str,
        auth_token: Optional[str] = None,
        timeout: int = 30,
        retry_policy: Optional[RetryPolicy] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth_token = auth_token
        self.timeout = timeout
        self.retry_policy = retry_policy or RetryPolicy()

    @property
    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "pants-release-hub/0.2.0",
        }
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def publish_release(self, request: PublishRequest) -> PublishResult:
        """Publish a release to Apollo Hub."""
        if request.dry_run:
            return PublishResult.dry_run_result(request)
        payload = request.to_api_payload()
        return self._post("/api/v1/releases", payload)

    def check_health(self) -> bool:
        """Check if Apollo Hub is reachable."""
        try:
            self._get("/api/v1/health")
            return True
        except Exception:
            return False

    def get_product(self, product_id: str) -> Optional[dict[str, Any]]:
        """Look up a product by ID. Returns None if not found."""
        try:
            return self._get(f"/api/v1/products/{product_id}")
        except NotFoundError:
            return None
        except ReleaseHubError:
            return None

    def list_releases(
        self,
        product_id: str,
        *,
        channel: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Page:
        """List releases for a product."""
        params = f"page={page}&page_size={page_size}"
        if channel:
            params += f"&channel={channel}"
        data = self._get(f"/api/v1/products/{product_id}/releases?{params}")
        items = tuple(
            Release(
                id=str(r["id"]),
                product_id=product_id,
                version=r.get("version", ""),
                channel=r.get("channel", ""),
                state=r.get("state", ""),
                artifact_url=r.get("artifact_url", ""),
                metadata=r.get("metadata", {}),
            )
            for r in data.get("items", [])
        )
        return Page(
            items=items,
            total=data.get("total", len(items)),
            page=data.get("page", page),
            page_size=data.get("page_size", page_size),
            has_next=data.get("has_next", False),
        )

    def promote_release(self, release_id: str, target_channel: str) -> dict[str, Any]:
        """Promote a release to a different channel."""
        return self._post_raw(
            f"/api/v1/releases/{release_id}/promote",
            {"target_channel": target_channel},
        )

    def deprecate_release(self, release_id: str, reason: str = "") -> dict[str, Any]:
        """Deprecate a release."""
        return self._post_raw(
            f"/api/v1/releases/{release_id}/deprecate",
            {"reason": reason},
        )

    def _post(self, path: str, payload: dict[str, Any]) -> PublishResult:
        """POST request returning a PublishResult."""
        def _do() -> PublishResult:
            url = self._url(path)
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers=self._headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    return PublishResult.from_api_response(body)
            except urllib.error.HTTPError as exc:
                return self._handle_http_error(exc)
            except urllib.error.URLError as exc:
                raise ConnectionError(
                    f"Cannot reach Apollo Hub at {self.base_url}: {exc.reason}"
                ) from exc

        return retry(_do, self.retry_policy, is_retryable=_is_retryable)

    def _post_raw(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        """POST request returning raw JSON response."""
        def _do() -> dict[str, Any]:
            url = self._url(path)
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers=self._headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                self._handle_http_error(exc)
                return {}  # unreachable
            except urllib.error.URLError as exc:
                raise ConnectionError(
                    f"Cannot reach Apollo Hub at {self.base_url}: {exc.reason}"
                ) from exc

        return retry(_do, self.retry_policy, is_retryable=_is_retryable)

    def _get(self, path: str) -> dict[str, Any]:
        """GET request returning raw JSON response."""
        def _do() -> dict[str, Any]:
            url = self._url(path)
            req = urllib.request.Request(url, headers=self._headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                self._handle_http_error(exc)
                return {}  # unreachable
            except urllib.error.URLError as exc:
                raise ConnectionError(
                    f"Cannot reach Apollo Hub at {self.base_url}: {exc.reason}"
                ) from exc

        return retry(_do, self.retry_policy, is_retryable=_is_retryable)

    def _handle_http_error(self, exc: urllib.error.HTTPError) -> PublishResult:
        """Handle HTTP error responses."""
        try:
            body = json.loads(exc.read().decode("utf-8"))
            detail = body.get("detail", str(body))
        except Exception:
            detail = exc.reason or str(exc)

        if exc.code in (401, 403):
            raise AuthError(f"Authentication failed ({exc.code}): {detail}") from exc
        if exc.code == 400:
            raise ValidationError(f"Validation error: {detail}") from exc
        if exc.code == 404:
            raise NotFoundError(f"Not found: {detail}") from exc
        if exc.code == 409:
            raise ConflictError(f"Conflict: {detail}") from exc

        raise ReleaseHubError(f"Hub API error ({exc.code}): {detail}") from exc


def _is_retryable(exc: Exception) -> bool:
    """Determine if an exception is retryable."""
    if isinstance(exc, ConnectionError):
        return True
    if isinstance(exc, (AuthError, ValidationError, NotFoundError, ConflictError)):
        return False
    # Generic ReleaseHubError from 5xx codes are retryable
    if isinstance(exc, ReleaseHubError):
        return True
    return False
