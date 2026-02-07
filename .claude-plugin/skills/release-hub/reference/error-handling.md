# Error Handling Reference

## Error Hierarchy

```
ReleaseHubError (base)
├── AuthError           # 401/403 - Authentication/authorization failure
├── ValidationError     # 400 - Server-side validation failure
├── ConnectionError     # Cannot reach hub (urllib.error.URLError)
├── NotFoundError       # 404 - Resource not found
├── ConflictError       # 409 - Duplicate release
└── RetryExhaustedError # All retry attempts exhausted
```

All errors inherit from `ReleaseHubError`.

## HTTP Status Mapping

| HTTP Status | Exception | Retryable? |
|------------|-----------|------------|
| 400 | `ValidationError` | No |
| 401, 403 | `AuthError` | No |
| 404 | `NotFoundError` | No |
| 409 | `ConflictError` | No |
| 429, 500, 502, 503, 504 | `ReleaseHubError` | Yes |
| Connection refused | `ConnectionError` | Yes |
| Other | `ReleaseHubError` | Yes |

## Retry Behavior

The `retry()` function wraps a callable with configurable retry:

```python
def retry(
    func: Callable[[], T],
    policy: RetryPolicy,
    is_retryable: Optional[Callable[[Exception], bool]] = None,
) -> T
```

### Retry Logic

1. Execute `func()`
2. On exception:
   - If `is_retryable` returns False -> re-raise immediately
   - If more attempts remain -> sleep with exponential backoff, retry
   - If `max_attempts` exhausted and `max_attempts > 1` -> raise `RetryExhaustedError`
   - If `max_attempts == 1` -> re-raise the **original** exception (not wrapped)

### Delay Formula

```
delay = min(base_delay * exponential_base^attempt, max_delay)
```

With default settings (`base=1.0, exp=2.0, max=30.0`):
- Attempt 0 -> fail -> sleep 1s
- Attempt 1 -> fail -> sleep 2s
- Attempt 2 -> fail -> raise RetryExhaustedError

### Retryable Predicate

The client uses this predicate:

```python
def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, ConnectionError):     return True   # Network errors
    if isinstance(exc, AuthError):           return False  # Bad credentials
    if isinstance(exc, ValidationError):     return False  # Bad request
    if isinstance(exc, NotFoundError):       return False  # Wrong resource
    if isinstance(exc, ConflictError):       return False  # Duplicate
    if isinstance(exc, ReleaseHubError):     return True   # 5xx errors
    return False
```

## Recommended Error Handling Patterns

### Publish with full error handling

```python
from pants_release_hub import (
    ApolloHubClient, PublishRequest,
    AuthError, ValidationError, ConflictError,
    ConnectionError, RetryExhaustedError,
)

try:
    result = client.publish_release(request)
    if result.success:
        print(f"Published: {result.release_id}")
    else:
        print(f"Failed: {result.message}")
except AuthError as e:
    print(f"Auth failed: {e}")
    # Fix: check auth_token
except ValidationError as e:
    print(f"Invalid request: {e}")
    # Fix: check request fields
except ConflictError as e:
    print(f"Already published: {e}")
    # Safe to ignore if idempotent
except ConnectionError as e:
    print(f"Hub unreachable: {e}")
    # Fix: check network / base_url
except RetryExhaustedError as e:
    print(f"Gave up after retries: {e}")
    # Fix: check hub health, increase retries
```

### Check-then-publish pattern

```python
if not client.check_health():
    raise SystemExit("Hub unreachable")

existing = client.get_product(request.product_id)
if existing is None:
    print("First publish for this product")

try:
    result = client.publish_release(request)
except ConflictError:
    print("Version already published (safe to continue)")
```
