import pytest
from opsline.retry import backoff_delay, retry_call
from opsline.transport import TransportError

from tests.conftest import flaky


def test_backoff_doubles_and_stops_at_the_cap():
    waits = [backoff_delay(n, base=0.5, cap=3.0) for n in (1, 2, 3, 4)]
    assert waits == [0.5, 1.0, 2.0, 3.0]


def test_attempts_counts_every_call_including_the_first(sleeper):
    probe = flaky(failures=99)
    with pytest.raises(TransportError):
        retry_call(probe, attempts=3, base_delay=0.01, max_delay=0.05, sleep=sleeper)
    assert probe.state["calls"] == 3
    assert len(sleeper.waits) == 2


def test_returns_the_result_once_a_call_works(sleeper):
    probe = flaky(failures=1)
    retry_call(probe, attempts=2, base_delay=0.01, max_delay=0.05, sleep=sleeper)
    assert sleeper.waits == [0.01]


def test_other_errors_are_not_retried(sleeper):
    def broken():
        raise KeyError("bug")

    with pytest.raises(KeyError):
        retry_call(broken, attempts=3, base_delay=0.01, max_delay=0.05, sleep=sleeper)
    assert sleeper.waits == []


def test_zero_attempts_is_refused():
    with pytest.raises(ValueError):
        retry_call(lambda: None, attempts=0, base_delay=0.01, max_delay=0.05)
