from opsline.health import check_all

from tests.conftest import flaky, make_settings


def test_all_probes_ok_means_healthy(log, sleeper):
    report = check_all(
        {"db": flaky(0), "queue": flaky(0)}, make_settings(), log, sleeper
    )
    assert report.healthy


def test_dead_dependency_makes_the_report_unhealthy(log, sleeper):
    report = check_all({"db": flaky(99)}, make_settings(max_retries=2), log, sleeper)
    assert not report.healthy
    assert report.checks["db"].startswith("failed")


def test_one_failed_probe_does_not_hide_the_others(log, sleeper):
    probes = {"db": flaky(99), "queue": flaky(0)}
    report = check_all(probes, make_settings(max_retries=1), log, sleeper)
    assert report.checks["queue"] == "ok"
    assert not report.healthy


def test_probe_that_fails_twice_then_works_is_healthy(log, sleeper):
    report = check_all({"db": flaky(2)}, make_settings(max_retries=2), log, sleeper)
    assert report.healthy
