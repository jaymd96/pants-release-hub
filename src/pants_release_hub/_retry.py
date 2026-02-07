"""Retry logic with exponential backoff."""

import time
from dataclasses import dataclass
from typing import Callable, Optional, TypeVar

from pants_release_hub._errors import RetryExhaustedError

T = TypeVar("T")


@dataclass(frozen=True)
class RetryPolicy:
    """Configuration for retry behavior."""

    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    exponential_base: float = 2.0
    retryable_status_codes: tuple[int, ...] = (429, 500, 502, 503, 504)

    def delay_for_attempt(self, attempt: int) -> float:
        """Calculate delay for a given attempt (0-indexed)."""
        delay = self.base_delay_seconds * (self.exponential_base ** attempt)
        return min(delay, self.max_delay_seconds)


NO_RETRY = RetryPolicy(max_attempts=1)


def retry(
    func: Callable[[], T],
    policy: RetryPolicy,
    is_retryable: Optional[Callable[[Exception], bool]] = None,
) -> T:
    """Execute ``func`` with retry according to ``policy``.

    Args:
        func: Zero-argument callable to execute.
        policy: Retry policy configuration.
        is_retryable: Optional predicate for whether an exception is retryable.
            If not provided, all exceptions are retried.

    Returns:
        The result of ``func``.

    Raises:
        RetryExhaustedError: If all attempts are exhausted.
    """
    last_exc: Optional[Exception] = None
    for attempt in range(policy.max_attempts):
        try:
            return func()
        except Exception as exc:
            last_exc = exc
            if is_retryable and not is_retryable(exc):
                raise
            if attempt < policy.max_attempts - 1:
                delay = policy.delay_for_attempt(attempt)
                time.sleep(delay)

    # If only one attempt was configured, re-raise the original exception
    # rather than wrapping it in RetryExhaustedError.
    if policy.max_attempts <= 1 and last_exc is not None:
        raise last_exc

    raise RetryExhaustedError(
        f"All {policy.max_attempts} attempts exhausted"
    ) from last_exc
