"""Tests for multi-format version parsing."""

import pytest

from pants_release_hub._version import (
    ReleaseType,
    VersionFormat,
    VersionInfo,
    default_channel_for_release_type,
    detect_release_type,
    detect_version,
)


class TestDetectReleaseType:
    """Test SLS release type detection (preserves original test semantics)."""

    @pytest.mark.parametrize("version,expected", [
        ("1.0.0", ReleaseType.RELEASE),
        ("0.0.1", ReleaseType.RELEASE),
        ("10.20.30", ReleaseType.RELEASE),
    ])
    def test_release_versions(self, version, expected):
        assert detect_release_type(version) == expected

    @pytest.mark.parametrize("version,expected", [
        ("1.0.0-rc1", ReleaseType.RELEASE_CANDIDATE),
        ("2.5.0-rc42", ReleaseType.RELEASE_CANDIDATE),
    ])
    def test_release_candidate_versions(self, version, expected):
        assert detect_release_type(version) == expected

    @pytest.mark.parametrize("version,expected", [
        ("1.0.0-5-gabcdef", ReleaseType.SNAPSHOT),
        ("2.0.0-1-g0000000", ReleaseType.SNAPSHOT),
    ])
    def test_snapshot_versions(self, version, expected):
        assert detect_release_type(version) == expected

    @pytest.mark.parametrize("version,expected", [
        ("1.0.0-rc1-5-gabcdef", ReleaseType.RC_SNAPSHOT),
        ("2.0.0-rc2-1-g0000000", ReleaseType.RC_SNAPSHOT),
    ])
    def test_rc_snapshot_versions(self, version, expected):
        assert detect_release_type(version) == expected

    def test_invalid_version_raises(self):
        with pytest.raises(ValueError, match="Cannot detect"):
            detect_release_type("invalid")

    def test_invalid_prefixed_version(self):
        with pytest.raises(ValueError):
            detect_release_type("v1.0.0")


class TestDefaultChannel:
    def test_release_maps_to_stable(self):
        assert default_channel_for_release_type(ReleaseType.RELEASE) == "stable"

    def test_rc_maps_to_beta(self):
        assert default_channel_for_release_type(ReleaseType.RELEASE_CANDIDATE) == "beta"

    def test_snapshot_maps_to_dev(self):
        assert default_channel_for_release_type(ReleaseType.SNAPSHOT) == "dev"

    def test_rc_snapshot_maps_to_dev(self):
        assert default_channel_for_release_type(ReleaseType.RC_SNAPSHOT) == "dev"


class TestDetectVersion:
    """Test multi-format version detection."""

    def test_sls_release(self):
        info = detect_version("1.0.0")
        assert info.format == VersionFormat.SLS
        assert info.release_type == ReleaseType.RELEASE
        assert info.major == 1
        assert info.minor == 0
        assert info.patch == 0

    def test_sls_rc(self):
        info = detect_version("2.5.0-rc3")
        assert info.format == VersionFormat.SLS
        assert info.release_type == ReleaseType.RELEASE_CANDIDATE
        assert info.prerelease == "rc3"

    def test_sls_snapshot(self):
        info = detect_version("1.0.0-5-gabcdef")
        assert info.format == VersionFormat.SLS
        assert info.release_type == ReleaseType.SNAPSHOT
        assert info.build_metadata == "5-gabcdef"

    def test_sls_rc_snapshot(self):
        info = detect_version("1.0.0-rc1-5-gabcdef")
        assert info.format == VersionFormat.SLS
        assert info.release_type == ReleaseType.RC_SNAPSHOT

    def test_semver_with_prerelease(self):
        info = detect_version("1.0.0-alpha.1")
        assert info.format == VersionFormat.SEMVER
        assert info.release_type == ReleaseType.PRERELEASE
        assert info.prerelease == "alpha.1"

    def test_semver_with_build_metadata(self):
        info = detect_version("1.0.0+build.123")
        assert info.format == VersionFormat.SEMVER
        assert info.build_metadata == "build.123"

    def test_pep440_basic(self):
        info = detect_version("1.0.0a1")
        assert info.format == VersionFormat.PEP440
        assert info.release_type == ReleaseType.PRERELEASE

    def test_pep440_rc(self):
        info = detect_version("1.0.0rc1")
        assert info.format == VersionFormat.PEP440
        assert info.release_type == ReleaseType.RELEASE_CANDIDATE

    def test_calver(self):
        info = detect_version("2025.1.15")
        assert info.format == VersionFormat.CALVER
        assert info.major == 2025
        assert info.minor == 1

    def test_unknown(self):
        info = detect_version("latest")
        assert info.format == VersionFormat.UNKNOWN

    def test_version_info_frozen(self):
        info = detect_version("1.0.0")
        with pytest.raises(AttributeError):
            info.raw = "2.0.0"  # type: ignore[misc]
