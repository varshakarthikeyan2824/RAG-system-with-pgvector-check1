"""Rehearse a rollback with fake probes. Run: python -m scripts.rollback_drill"""

from opsline.rollout import Rollout
from opsline.settings import load_settings
from opsline.transport import TransportError


def down():
    raise TransportError("drill: dependency down")


settings = load_settings()
start = settings.active_version
rollout = Rollout(
    settings,
    lambda version: {"db": down if version == "bad" else lambda: None},
    sleep=lambda seconds: None,
)

assert rollout.switch_to("bad") is False and rollout.active == start  # automatic
assert rollout.switch_to("good") is True
rollout.rollback("drill: manual")  # manual
assert rollout.active == start
print("PASS", " -> ".join(rollout.history))
