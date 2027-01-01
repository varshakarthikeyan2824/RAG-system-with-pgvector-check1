"""Run health probes and build one report."""

import time
from dataclasses import dataclass, field

from opsline.logger import logger_from
from opsline.retry import retry_call
from opsline.transport import TransportError


@dataclass
class HealthReport:
    checks: dict = field(default_factory=dict)

    @property
    def healthy(self):
        return all(result == "ok" for result in self.checks.values())


def check_all(probes, settings, log=None, sleep=time.sleep):
    """Run every probe. A probe is a function that raises TransportError when its
    dependency is down. A flaky probe gets the same retries as a client call."""
    log = log or logger_from(settings)
    report = HealthReport()
    for name, probe in probes.items():
        try:
            retry_call(
                probe,
                attempts=settings.max_retries + 1,
                base_delay=settings.backoff_base_s,
                max_delay=settings.backoff_cap_s,
                sleep=sleep,
                log=log,
            )
            report.checks[name] = "ok"
        except TransportError as error:
            report.checks[name] = f"failed: {error}"
    log.info("health_checked", healthy=report.healthy, checks=report.checks)
    return report
