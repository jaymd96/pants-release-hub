"""Tests for error hierarchy."""

from pants_release_hub._errors import (
    AuthError,
    ConflictError,
    ConnectionError,
    NotFoundError,
    ReleaseHubError,
    RetryExhaustedError,
    ValidationError,
)


class TestErrorHierarchy:
    def test_base_is_exception(self):
        assert issubclass(ReleaseHubError, Exception)

    def test_all_subclass_base(self):
        for cls in [AuthError, ValidationError, ConnectionError, NotFoundError,
                    ConflictError, RetryExhaustedError]:
            assert issubclass(cls, ReleaseHubError), f"{cls} is not a ReleaseHubError"

    def test_catch_all_with_base(self):
        """All specific errors are catchable via ReleaseHubError."""
        for cls in [AuthError, ValidationError, ConnectionError, NotFoundError,
                    ConflictError, RetryExhaustedError]:
            try:
                raise cls("test")
            except ReleaseHubError:
                pass  # expected

    def test_error_message(self):
        e = AuthError("token expired")
        assert str(e) == "token expired"
