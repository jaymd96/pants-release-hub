"""Tests for retry logic."""

import pytest

from pants_release_hub._retry import NO_RETRY, RetryPolicy, retry
from pants_release_hub._errors import RetryExhaustedError


class TestRetryPolicy:
    def test_delay_exponential(self):
        policy = RetryPolicy(base_delay_seconds=1.0, exponential_base=2.0)
        assert policy.delay_for_attempt(0) == 1.0
        assert policy.delay_for_attempt(1) == 2.0
        assert policy.delay_for_attempt(2) == 4.0

    def test_delay_capped(self):
        policy = RetryPolicy(base_delay_seconds=1.0, max_delay_seconds=5.0, exponential_base=2.0)
        assert policy.delay_for_attempt(10) == 5.0

    def test_no_retry_is_single_attempt(self):
        assert NO_RETRY.max_attempts == 1


class TestRetry:
    def test_success_first_try(self):
        result = retry(lambda: 42, RetryPolicy(max_attempts=3))
        assert result == 42

    def test_success_after_retries(self):
        attempts = [0]
        def _flaky():
            attempts[0] += 1
            if attempts[0] < 3:
                raise RuntimeError("fail")
            return "ok"

        # Use tiny delays for test speed
        policy = RetryPolicy(max_attempts=5, base_delay_seconds=0.001)
        assert retry(_flaky, policy) == "ok"
        assert attempts[0] == 3

    def test_exhausted(self):
        policy = RetryPolicy(max_attempts=2, base_delay_seconds=0.001)
        with pytest.raises(RetryExhaustedError, match="2 attempts"):
            retry(lambda: (_ for _ in ()).throw(RuntimeError("fail")), policy)

    def test_non_retryable_raises_immediately(self):
        attempts = [0]
        def _fail():
            attempts[0] += 1
            raise ValueError("bad input")

        policy = RetryPolicy(max_attempts=5, base_delay_seconds=0.001)
        with pytest.raises(ValueError, match="bad input"):
            retry(_fail, policy, is_retryable=lambda e: not isinstance(e, ValueError))
        assert attempts[0] == 1
