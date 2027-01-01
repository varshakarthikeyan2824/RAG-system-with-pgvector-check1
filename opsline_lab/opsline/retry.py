"""Call a function again after a failure, waiting longer each time."""

import time

from opsline.transport import TransportError


def backoff_delay(retry_number, base, cap):
    """Seconds to wait before retry number `retry_number` (1 is the first retry)."""
    return min(cap, base * 2 ** (retry_number - 1))


def retry_call(
    fn,
    attempts,
    base_delay,
    max_delay,
    sleep=time.sleep,
    log=None,
    retry_on=(TransportError,),
):
    """Call `fn()` until it works.

    `attempts` is the total number of calls, including the first one.
    Raises the last error when every attempt fails.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except retry_on as error:
            if attempt == attempts:
                raise
            delay = backoff_delay(attempt, base_delay, max_delay)
            if log:
                log.warning(
                    "retry_scheduled",
                    attempt=attempt,
                    of=attempts,
                    delay_s=delay,
                    error=str(error),
                )
            sleep(delay)
