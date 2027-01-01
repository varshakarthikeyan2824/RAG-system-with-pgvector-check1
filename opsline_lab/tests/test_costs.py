import pytest
from opsline.costs import BudgetExceeded, CostTracker
from opsline.settings import load_settings


def tracker(**env):
    return CostTracker(load_settings({k: str(v) for k, v in env.items()}))


def test_tokens_become_money():
    costs = tracker(OPSLINE_PRICE_PER_1K_TOKENS_USD=0.01)
    costs.record("ana", 2500)
    assert costs.spent("ana") == pytest.approx(0.025)


def test_each_user_has_their_own_total():
    costs = tracker()
    costs.record("ana", 1000)
    assert costs.spent("ben") == 0


def test_user_over_budget_is_stopped():
    costs = tracker(OPSLINE_USER_BUDGET_USD=1, OPSLINE_PRICE_PER_1K_TOKENS_USD=0.5)
    costs.record("ana", 1000)
    with pytest.raises(BudgetExceeded):
        costs.record("ana", 1200)


def test_spending_exactly_the_budget_is_allowed():
    costs = tracker(OPSLINE_USER_BUDGET_USD=1, OPSLINE_PRICE_PER_1K_TOKENS_USD=0.5)
    costs.record("ana", 2000)
    assert costs.remaining("ana") == 0


def test_budget_of_one_user_does_not_block_another():
    costs = tracker(OPSLINE_USER_BUDGET_USD=1, OPSLINE_PRICE_PER_1K_TOKENS_USD=0.5)
    with pytest.raises(BudgetExceeded):
        costs.record("ana", 5000)
    costs.record("ben", 100)
    assert costs.remaining("ben") > 0
