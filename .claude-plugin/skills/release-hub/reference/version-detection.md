# Version Detection Reference

## detect_version

```python
def detect_version(version: str) -> VersionInfo
```

Parses a version string and returns format, release type, and components.

**Detection order**: CalVer -> SLS -> PEP 440 -> SemVer -> UNKNOWN

### VersionInfo

```python
@dataclass(frozen=True)
class VersionInfo:
    raw: str                              # Original version string
    format: VersionFormat                 # Detected format enum
    release_type: ReleaseType             # Derived release type
    major: Optional[int] = None
    minor: Optional[int] = None
    patch: Optional[int] = None
    prerelease: Optional[str] = None      # e.g., "rc1", "beta.1", "a1"
    build_metadata: Optional[str] = None  # e.g., "3-gabc123"
```

### VersionFormat Enum

| Value | Description |
|-------|-------------|
| `VersionFormat.SLS` | SLS orderable version |
| `VersionFormat.SEMVER` | Semantic Versioning |
| `VersionFormat.PEP440` | Python PEP 440 |
| `VersionFormat.CALVER` | Calendar Versioning |
| `VersionFormat.UNKNOWN` | No pattern matched |

### ReleaseType Enum

| Value | Description |
|-------|-------------|
| `ReleaseType.RELEASE` | Stable release |
| `ReleaseType.RELEASE_CANDIDATE` | Release candidate (rc) |
| `ReleaseType.SNAPSHOT` | Development snapshot |
| `ReleaseType.RC_SNAPSHOT` | RC snapshot |
| `ReleaseType.PRERELEASE` | Generic pre-release (alpha, beta, dev) |

## Format: CalVer

**Pattern**: `YYYY.MM.DD` or `YYYY.MM.patch` where year >= 2000 and month 1-12.

```
2025.1.15   -> CALVER, RELEASE, major=2025, minor=1, patch=15
2024.12.3   -> CALVER, RELEASE, major=2024, minor=12, patch=3
```

CalVer is detected **first** because `YYYY.MM.DD` overlaps with `X.Y.Z`. The year >= 2000 check disambiguates: `2025.1.15` is CalVer, but `1.2.3` is not (major=1 < 2000).

## Format: SLS

Four SLS orderable patterns:

| Pattern | Example | Release Type |
|---------|---------|-------------|
| `X.Y.Z` | `1.0.0` | RELEASE |
| `X.Y.Z-rcN` | `1.0.0-rc1` | RELEASE_CANDIDATE |
| `X.Y.Z-N-gHASH` | `1.0.0-3-gabc123` | SNAPSHOT |
| `X.Y.Z-rcN-N-gHASH` | `1.0.0-rc1-3-gabc123` | RC_SNAPSHOT |

SLS is checked after CalVer. For `X.Y.Z` where X < 2000, SLS matches.

## Format: PEP 440

**Pattern**: `X.Y[.Z][{a|b|rc|.dev|.post}N]`

```
1.2.3       -> PEP440, RELEASE
1.2.3a1     -> PEP440, PRERELEASE, prerelease="a1"
1.2.3b2     -> PEP440, PRERELEASE, prerelease="b2"
1.2.3rc1    -> PEP440, RELEASE_CANDIDATE, prerelease="rc1"
1.2.3.dev1  -> PEP440, PRERELEASE, prerelease=".dev1"
1.2.3.post1 -> PEP440, PRERELEASE, prerelease=".post1"
```

Note: PEP 440 `X.Y` (no patch) is supported. SLS always requires `X.Y.Z`.

## Format: SemVer

**Pattern**: `X.Y.Z[-prerelease][+build]`

```
1.2.3                -> SEMVER, RELEASE
1.2.3-beta.1         -> SEMVER, PRERELEASE, prerelease="beta.1"
1.2.3-rc1            -> SEMVER, RELEASE_CANDIDATE, prerelease="rc1"
1.2.3+build.42       -> SEMVER, RELEASE, build_metadata="build.42"
1.2.3-alpha+build    -> SEMVER, PRERELEASE, prerelease="alpha", build_metadata="build"
```

SemVer is the most permissive pattern and is checked last.

## detect_release_type

```python
def detect_release_type(version: str) -> ReleaseType
```

SLS-specific: returns the release type for an SLS orderable version. Raises `ValueError` if the version doesn't match any SLS pattern.

## default_channel_for_release_type

```python
def default_channel_for_release_type(release_type: ReleaseType) -> str
```

| Release Type | Channel |
|-------------|---------|
| RELEASE | "stable" |
| RELEASE_CANDIDATE | "beta" |
| SNAPSHOT | "dev" |
| RC_SNAPSHOT | "dev" |
| PRERELEASE | "dev" |
