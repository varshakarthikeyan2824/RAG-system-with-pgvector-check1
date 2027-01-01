"""Switch the live version and roll back if the new one is not healthy."""

import time

from opsline.health import check_all
from opsline.logger import logger_from


class Rollout:
    def __init__(self, settings, probes_for, log=None, sleep=time.sleep):
        """`probes_for(version)` returns the health probes for that version."""
        self.settings = settings
        self.probes_for = probes_for
        self.log = log or logger_from(settings)
        self.sleep = sleep
        self.active = settings.active_version
        self.previous = None
        self.history = [self.active]

    def switch_to(self, version):
        """Make `version` live. Returns True if it stays, False if rolled back."""
        self.previous, self.active = self.active, version
        self.history.append(version)
        try:
            report = check_all(
                self.probes_for(version), self.settings, self.log, self.sleep
            )
        except Exception as error:
            self.rollback(f"health check crashed: {error!r}")
            raise
        if report.healthy:
            self.log.info("rollout_done", version=version)
            return True
        self.rollback(report.checks)
        return False

    def rollback(self, reason=None):
        if self.previous is None:
            raise RuntimeError("nothing to roll back to")
        failed = self.active
        self.active, self.previous = self.previous, None
        self.history.append(self.active)
        self.log.error(
            "rollout_rolled_back", failed=failed, restored=self.active, reason=reason
        )
