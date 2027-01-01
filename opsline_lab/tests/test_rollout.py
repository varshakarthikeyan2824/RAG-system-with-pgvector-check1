import pytest
from opsline.rollout import Rollout

from tests.conftest import flaky, make_settings


def make_rollout(probes_by_version, log, sleeper, **changes):
    settings = make_settings(**changes)
    return Rollout(settings, lambda version: probes_by_version[version], log, sleeper)


def test_starts_on_the_configured_version(log, sleeper):
    rollout = make_rollout({}, log, sleeper, active_version="v4")
    assert rollout.active == "v4"


def test_healthy_version_goes_live(log, sleeper):
    rollout = make_rollout({"v2": {"db": flaky(0)}}, log, sleeper)
    assert rollout.switch_to("v2") is True
    assert rollout.active == "v2"


def test_broken_version_is_rolled_back(log, sleeper):
    rollout = make_rollout({"v2": {"db": flaky(99)}}, log, sleeper, max_retries=2)
    assert rollout.switch_to("v2") is False
    assert rollout.active == "v1"
    assert rollout.history == ["v1", "v2", "v1"]


def test_version_that_is_slow_to_start_stays_live(log, sleeper):
    rollout = make_rollout({"v2": {"db": flaky(1)}}, log, sleeper, max_retries=1)
    assert rollout.switch_to("v2") is True
    assert rollout.active == "v2"


def test_rollback_with_nothing_before_it_is_an_error(log, sleeper):
    rollout = make_rollout({}, log, sleeper)
    with pytest.raises(RuntimeError):
        rollout.rollback()


def test_crashing_probe_is_rolled_back(log, sleeper):
    def crash():
        raise ValueError("bug in probe")

    rollout = make_rollout({"v2": {"db": crash}}, log, sleeper)
    with pytest.raises(ValueError):
        rollout.switch_to("v2")
    assert rollout.active == "v1"
