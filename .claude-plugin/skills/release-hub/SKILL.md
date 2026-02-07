---
description: Publish releases, detect version formats, and manage release lifecycle with retry support
user_invocable: true
triggers:
  - "release"
  - "publish"
  - "version detect"
  - "release hub"
  - "apollo hub"
  - "calver"
  - "semver"
  - "sls version"
---

# Release Hub

You are an expert on the `pants-release-hub` library (v0.2.0). Use this knowledge to help developers publish releases, detect version formats, and manage the release lifecycle.

## Overview

A general-purpose release publishing client with:
- **HTTP client** (`ApolloHubClient`) for publishing, listing, promoting, and deprecating releases
- **Version detection** (`detect_version`) supporting 4 formats: SLS, SemVer, PEP 440, CalVer
- **Retry with exponential backoff** (`RetryPolicy`)
- **CLI** for command-line usage (`python -m pants_release_hub`)

Zero external dependencies (stdlib only: `urllib`, `json`, `time`, `re`).

## Quick Start

```python
from pants_release_hub import ApolloHubClient, PublishRequest

client = ApolloHubClient(
    base_url="https://hub.example.com",
    auth_token="my-token",
)

request = PublishRequest(
    product_group="com.example",
    product_name="my-service",
    product_version="1.0.0",
    product_type="helm.v1",
    artifact_url="oci://registry.example.io/my-service:1.0.0",
    manifest_yaml="<manifest content>",
)

result = client.publish_release(request)
print(result.message)  # "Published release abc123"
```

## Version Detection

`detect_version()` parses a version string and returns a `VersionInfo` with format, release type, and components.

```python
from pants_release_hub import detect_version, VersionFormat, ReleaseType

# CalVer (detected first -- year >= 2000 disambiguates)
info = detect_version("2025.1.15")
assert info.format == VersionFormat.CALVER
assert info.major == 2025

# SLS orderable
info = detect_version("1.0.0-rc1")
assert info.format == VersionFormat.SLS
assert info.release_type == ReleaseType.RELEASE_CANDIDATE

# SemVer
info = detect_version("1.2.3-beta.1+build.42")
assert info.format == VersionFormat.SEMVER
assert info.release_type == ReleaseType.PRERELEASE

# PEP 440
info = detect_version("1.2.3a1")
assert info.format == VersionFormat.PEP440
assert info.release_type == ReleaseType.PRERELEASE
```

**Detection order**: CalVer -> SLS -> PEP 440 -> SemVer -> UNKNOWN. CalVer is checked first because `YYYY.MM.DD` overlaps with `X.Y.Z` and the year >= 2000 disambiguates.

For full format details see [reference/version-detection.md](reference/version-detection.md).

## Client Operations

```python
from pants_release_hub import ApolloHubClient, PublishRequest, NO_RETRY

client = ApolloHubClient(
    base_url="https://hub.example.com",
    auth_token="token",
    timeout=30,             # HTTP timeout in seconds
    retry_policy=NO_RETRY,  # or RetryPolicy(max_attempts=5)
)

# Health check
ok = client.check_health()  # Returns bool

# Publish
result = client.publish_release(request)  # Returns PublishResult

# List releases
page = client.list_releases(
    "com.example:my-service",
    channel="stable",
    page=1,
    page_size=20,
)
for release in page.items:
    print(f"{release.id} {release.version} {release.channel}")

# Promote
client.promote_release("release-id", "stable")

# Deprecate
client.deprecate_release("release-id", reason="Security vulnerability")

# Get product info
product = client.get_product("com.example:my-service")  # Returns dict or None
```

For full API reference see [reference/client-api.md](reference/client-api.md).

## Retry Configuration

```python
from pants_release_hub import RetryPolicy, NO_RETRY

# Default: 3 attempts with exponential backoff
policy = RetryPolicy()

# Custom policy
policy = RetryPolicy(
    max_attempts=5,
    base_delay_seconds=2.0,
    max_delay_seconds=60.0,
    exponential_base=2.0,
)

# No retry (single attempt)
policy = NO_RETRY  # RetryPolicy(max_attempts=1)
```

**Retryable errors**: `ConnectionError` and generic `ReleaseHubError` (5xx). **Non-retryable**: `AuthError`, `ValidationError`, `NotFoundError`, `ConflictError`.

## Dry Run Support

```python
request = PublishRequest(
    product_group="com.example",
    product_name="my-service",
    product_version="1.0.0",
    product_type="helm.v1",
    artifact_url="oci://registry.example.io/my-service:1.0.0",
    manifest_yaml="<manifest>",
    dry_run=True,
)

result = client.publish_release(request)
# result.dry_run == True
# result.message == "[DRY RUN] Would publish com.example:my-service v1.0.0 to channel stable"
```

No HTTP request is made when `dry_run=True`.

## CLI Usage

```bash
# Health check
python -m pants_release_hub health --base-url https://hub.example.com

# Publish
python -m pants_release_hub publish \
    --base-url https://hub.example.com \
    --auth-token TOKEN \
    --product-group com.example \
    --product-name my-service \
    --product-version 1.0.0 \
    --artifact-url oci://registry/my-service:1.0.0 \
    --manifest-yaml "<manifest>" \
    --channel stable \
    --dry-run

# Detect version format
python -m pants_release_hub detect-version "1.0.0-rc1" --json

# List releases
python -m pants_release_hub list \
    --base-url https://hub.example.com \
    --product-id com.example:my-service

# Promote
python -m pants_release_hub promote \
    --base-url https://hub.example.com \
    --release-id abc123 \
    --channel stable

# Deprecate
python -m pants_release_hub deprecate \
    --base-url https://hub.example.com \
    --release-id abc123 \
    --reason "Security issue"
```

## Error Handling

```python
from pants_release_hub import (
    ApolloHubClient, AuthError, ValidationError,
    ConnectionError, NotFoundError, ConflictError,
    RetryExhaustedError, ReleaseHubError,
)

try:
    result = client.publish_release(request)
except AuthError:
    print("Bad credentials (401/403)")
except ValidationError:
    print("Invalid request data (400)")
except ConflictError:
    print("Release already exists (409)")
except ConnectionError:
    print("Cannot reach hub")
except RetryExhaustedError:
    print("All retry attempts failed")
except ReleaseHubError:
    print("Other hub error (5xx, etc)")
```

For the full error hierarchy see [reference/error-handling.md](reference/error-handling.md).

## Dev & Testing

```bash
hatch run test          # Run test suite
hatch run lint          # Check code quality (Ruff)
hatch run fmt           # Format code (Ruff)
hatch build             # Build wheel
```

## Bundling with pants-claude-plugins

This skill is automatically delivered to projects using `pants-sls-distribution`, which bundles it via `bundled_claude_plugins.py`. No extra setup needed -- run `pants claude-install --include-bundled ::`.

For standalone use outside SLS, declare the plugin in a BUILD file:

```python
claude_plugin(
    name="release-hub",
    plugin="release-hub",
    marketplace="release-hub",
    scope="project",
)
```

## Gotchas

- **CalVer must be detected before SLS/SemVer** -- year >= 2000 is the disambiguator. If CalVer detection ran after SLS, `2025.1.15` would match the SLS `X.Y.Z` pattern first.
- **`max_attempts=1` re-raises the original exception**, not `RetryExhaustedError`. This preserves the specific error type for callers using `NO_RETRY`.
- **`PublishRequest.channel`** defaults to auto-detection based on `release_type`: release -> "stable", rc -> "beta", snapshot/prerelease -> "dev".
- **`PublishRequest.release_type`** defaults to auto-detection via `detect_release_type()` from the version string. Only works with SLS orderable versions -- other formats require explicit `release_type`.
- The client uses `urllib.request` (stdlib) -- no `requests` or `httpx` dependency.
- **`build_artifact_url()`** is a helper for constructing OCI artifact URLs: `oci://registry/name:version`.
