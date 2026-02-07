"""Multi-format version parsing.

Supports SLS orderable, SemVer, PEP 440, and CalVer formats.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class VersionFormat(str, Enum):
    """Detected version format."""

    SLS = "sls"
    SEMVER = "semver"
    PEP440 = "pep440"
    CALVER = "calver"
    UNKNOWN = "unknown"


class ReleaseType(str, Enum):
    """Release type derived from version string."""

    RELEASE = "release"
    RELEASE_CANDIDATE = "release_candidate"
    SNAPSHOT = "snapshot"
    RC_SNAPSHOT = "rc_snapshot"
    PRERELEASE = "prerelease"  # generic pre-release (alpha, beta, dev)


@dataclass(frozen=True)
class VersionInfo:
    """Parsed version information."""

    raw: str
    format: VersionFormat
    release_type: ReleaseType
    major: Optional[int] = None
    minor: Optional[int] = None
    patch: Optional[int] = None
    prerelease: Optional[str] = None
    build_metadata: Optional[str] = None


# SLS patterns
_SLS_RELEASE = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+)$")
_SLS_RC = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+)-rc([0-9]+)$")
_SLS_SNAPSHOT = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+)-([0-9]+)-g([a-f0-9]+)$")
_SLS_RC_SNAPSHOT = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+)-rc([0-9]+)-([0-9]+)-g([a-f0-9]+)$")

# SemVer pattern (simplified)
_SEMVER = re.compile(
    r"^([0-9]+)\.([0-9]+)\.([0-9]+)"
    r"(?:-([a-zA-Z0-9]+(?:\.[a-zA-Z0-9]+)*))?"
    r"(?:\+([a-zA-Z0-9]+(?:\.[a-zA-Z0-9]+)*))?$"
)

# PEP 440 pattern (simplified)
_PEP440 = re.compile(
    r"^([0-9]+)\.([0-9]+)(?:\.([0-9]+))?"
    r"(?:(a|b|rc|\.dev|\.post)([0-9]+))?$"
)

# CalVer pattern: YYYY.MM.DD or YYYY.MM.patch
_CALVER = re.compile(r"^(20[0-9]{2})\.([0-9]{1,2})\.([0-9]+)$")


def detect_version(version: str) -> VersionInfo:
    """Detect the format and parse a version string.

    Tries CalVer first (since YYYY.MM.DD overlaps with X.Y.Z),
    then SLS, PEP 440, SemVer, and finally unknown.
    """
    # Try CalVer first (year >= 2000 disambiguates from SLS/SemVer)
    info = _try_calver(version)
    if info is not None:
        return info

    # Try SLS formats (most specific after CalVer)
    info = _try_sls(version)
    if info is not None:
        return info

    # Try PEP 440
    info = _try_pep440(version)
    if info is not None:
        return info

    # Try SemVer (most permissive X.Y.Z pattern)
    info = _try_semver(version)
    if info is not None:
        return info

    return VersionInfo(
        raw=version,
        format=VersionFormat.UNKNOWN,
        release_type=ReleaseType.RELEASE,
    )


def detect_release_type(version: str) -> ReleaseType:
    """Detect the release type from an SLS orderable version string.

    Raises ValueError if the version doesn't match any known SLS pattern.
    """
    info = _try_sls(version)
    if info is not None:
        return info.release_type
    raise ValueError(f"Cannot detect release type for version: {version!r}")


def default_channel_for_release_type(release_type: ReleaseType) -> str:
    """Return the default channel for a release type."""
    return {
        ReleaseType.RELEASE: "stable",
        ReleaseType.RELEASE_CANDIDATE: "beta",
        ReleaseType.SNAPSHOT: "dev",
        ReleaseType.RC_SNAPSHOT: "dev",
        ReleaseType.PRERELEASE: "dev",
    }[release_type]


def _try_sls(version: str) -> Optional[VersionInfo]:
    m = _SLS_RELEASE.match(version)
    if m:
        return VersionInfo(
            raw=version, format=VersionFormat.SLS, release_type=ReleaseType.RELEASE,
            major=int(m.group(1)), minor=int(m.group(2)), patch=int(m.group(3)),
        )

    m = _SLS_RC.match(version)
    if m:
        return VersionInfo(
            raw=version, format=VersionFormat.SLS, release_type=ReleaseType.RELEASE_CANDIDATE,
            major=int(m.group(1)), minor=int(m.group(2)), patch=int(m.group(3)),
            prerelease=f"rc{m.group(4)}",
        )

    m = _SLS_RC_SNAPSHOT.match(version)
    if m:
        return VersionInfo(
            raw=version, format=VersionFormat.SLS, release_type=ReleaseType.RC_SNAPSHOT,
            major=int(m.group(1)), minor=int(m.group(2)), patch=int(m.group(3)),
            prerelease=f"rc{m.group(4)}", build_metadata=f"{m.group(5)}-g{m.group(6)}",
        )

    m = _SLS_SNAPSHOT.match(version)
    if m:
        return VersionInfo(
            raw=version, format=VersionFormat.SLS, release_type=ReleaseType.SNAPSHOT,
            major=int(m.group(1)), minor=int(m.group(2)), patch=int(m.group(3)),
            build_metadata=f"{m.group(4)}-g{m.group(5)}",
        )

    return None


def _try_semver(version: str) -> Optional[VersionInfo]:
    m = _SEMVER.match(version)
    if m is None:
        return None
    prerelease = m.group(4)
    build = m.group(5)
    release_type = ReleaseType.RELEASE
    if prerelease:
        if prerelease.startswith("rc"):
            release_type = ReleaseType.RELEASE_CANDIDATE
        else:
            release_type = ReleaseType.PRERELEASE
    return VersionInfo(
        raw=version, format=VersionFormat.SEMVER, release_type=release_type,
        major=int(m.group(1)), minor=int(m.group(2)), patch=int(m.group(3)),
        prerelease=prerelease, build_metadata=build,
    )


def _try_pep440(version: str) -> Optional[VersionInfo]:
    m = _PEP440.match(version)
    if m is None:
        return None
    pre_kind = m.group(4)
    pre_num = m.group(5)
    release_type = ReleaseType.RELEASE
    prerelease = None
    if pre_kind:
        prerelease = f"{pre_kind}{pre_num}"
        if pre_kind == "rc":
            release_type = ReleaseType.RELEASE_CANDIDATE
        else:
            release_type = ReleaseType.PRERELEASE
    return VersionInfo(
        raw=version, format=VersionFormat.PEP440, release_type=release_type,
        major=int(m.group(1)), minor=int(m.group(2)),
        patch=int(m.group(3)) if m.group(3) else None,
        prerelease=prerelease,
    )


def _try_calver(version: str) -> Optional[VersionInfo]:
    m = _CALVER.match(version)
    if m is None:
        return None
    year = int(m.group(1))
    month = int(m.group(2))
    # Only match if it looks like a real calendar version
    if year < 2000 or month > 12 or month < 1:
        return None
    return VersionInfo(
        raw=version, format=VersionFormat.CALVER, release_type=ReleaseType.RELEASE,
        major=year, minor=month, patch=int(m.group(3)),
    )
