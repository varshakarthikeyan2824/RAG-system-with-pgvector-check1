import io

import pytest
from opsline.logger import StructuredLogger
from opsline.settings import Settings
from opsline.transport import TransportError


class Sleeper:
    """A fake sleep that records the waits instead of waiting."""

    def __init__(self):
        self.waits = []

    def __call__(self, seconds):
        self.waits.append(seconds)


def make_settings(**changes):
    return Settings(backoff_base_s=0.01, backoff_cap_s=0.05, **changes)


def flaky(failures):
    """A probe that raises TransportError `failures` times, then works."""
    state = {"calls": 0}

    def probe():
        state["calls"] += 1
        if state["calls"] <= failures:
            raise TransportError("dependency not ready")

    probe.state = state
    return probe


@pytest.fixture
def log():
    return StructuredLogger("test", stream=io.StringIO())


@pytest.fixture
def sleeper():
    return Sleeper()
