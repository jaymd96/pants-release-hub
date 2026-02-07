# Client API Reference

## ApolloHubClient

```python
class ApolloHubClient:
    def __init__(
        self,
        base_url: str,                              # Hub URL (trailing slash stripped)
        auth_token: Optional[str] = None,            # Bearer token
        timeout: int = 30,                           # HTTP timeout in seconds
        retry_policy: Optional[RetryPolicy] = None,  # Default: RetryPolicy() (3 attempts)
    ) -> None
```

### Methods

#### publish_release

```python
def publish_release(self, request: PublishRequest) -> PublishResult
```
Publish a release. If `request.dry_run` is True, returns immediately with a dry-run result (no HTTP call). Otherwise POSTs to `/api/v1/releases`.

#### check_health

```python
def check_health(self) -> bool
```
GET `/api/v1/health`. Returns True if reachable, False on any error.

#### get_product

```python
def get_product(self, product_id: str) -> Optional[dict[str, Any]]
```
GET `/api/v1/products/{product_id}`. Returns None if not found or on error.

#### list_releases

```python
def list_releases(
    self,
    product_id: str,
    *,
    channel: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> Page
```
GET `/api/v1/products/{product_id}/releases` with pagination and optional channel filter.

#### promote_release

```python
def promote_release(self, release_id: str, target_channel: str) -> dict[str, Any]
```
POST `/api/v1/releases/{release_id}/promote` with `{"target_channel": channel}`.

#### deprecate_release

```python
def deprecate_release(self, release_id: str, reason: str = "") -> dict[str, Any]
```
POST `/api/v1/releases/{release_id}/deprecate` with `{"reason": reason}`.

## PublishRequest

```python
@dataclass(frozen=True)
class PublishRequest:
    product_group: str          # e.g., "com.example"
    product_name: str           # e.g., "my-service"
    product_version: str        # e.g., "1.0.0"
    product_type: str           # e.g., "helm.v1"
    artifact_url: str           # e.g., "oci://registry/name:version"
    manifest_yaml: str          # Full manifest YAML content

    channel: Optional[str] = None         # Auto-detected if None
    release_type: Optional[ReleaseType] = None  # Auto-detected if None
    changelog: Optional[str] = None
    published_by: Optional[str] = None
    labels: dict[str, str] = field(default_factory=dict)
    dry_run: bool = False

    @property
    def product_id(self) -> str            # "{product_group}:{product_name}"
    @property
    def resolved_release_type(self) -> ReleaseType  # Auto-detect from version
    @property
    def resolved_channel(self) -> str      # Auto-detect from release type
    def to_api_payload(self) -> dict       # Build POST body
```

### Channel Auto-Detection

| Release Type | Default Channel |
|-------------|-----------------|
| RELEASE | stable |
| RELEASE_CANDIDATE | beta |
| SNAPSHOT | dev |
| RC_SNAPSHOT | dev |
| PRERELEASE | dev |

## PublishResult

```python
@dataclass(frozen=True)
class PublishResult:
    success: bool
    release_id: Optional[str] = None
    message: str = ""
    dry_run: bool = False
    api_response: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def dry_run_result(cls, request: PublishRequest) -> PublishResult
    @classmethod
    def from_api_response(cls, response: dict) -> PublishResult
    @classmethod
    def failure(cls, message: str) -> PublishResult
```

## Release

```python
@dataclass(frozen=True)
class Release:
    id: str
    product_id: str
    version: str
    channel: str
    state: str
    artifact_url: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
```

## Page

```python
@dataclass(frozen=True)
class Page:
    items: tuple[Release, ...]
    total: int
    page: int = 1
    page_size: int = 20
    has_next: bool = False
```

## build_artifact_url

```python
def build_artifact_url(
    *,
    registry: str,
    product_name: str,
    product_version: str,
) -> str
```
Returns `oci://registry/product_name:product_version` (or `oci://product_name:product_version` if registry is empty).

## RetryPolicy

```python
@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    exponential_base: float = 2.0
    retryable_status_codes: tuple[int, ...] = (429, 500, 502, 503, 504)

    def delay_for_attempt(self, attempt: int) -> float
        # min(base_delay * exponential_base^attempt, max_delay)

NO_RETRY = RetryPolicy(max_attempts=1)
```
