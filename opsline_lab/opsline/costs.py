"""Count tokens, turn them into money and enforce a budget for each user."""

from collections import defaultdict


class BudgetExceeded(Exception):
    def __init__(self, user, spent, budget):
        super().__init__(f"{user} spent ${spent:.4f} of a ${budget:.2f} budget")
        self.user = user


class CostTracker:
    def __init__(self, settings, log=None):
        self.price_per_token = settings.price_per_1k_tokens_usd / 1000
        self.budget = settings.user_budget_usd
        self.tokens = defaultdict(int)
        self.log = log

    def spent(self, user):
        return self.tokens[user] * self.price_per_token

    def remaining(self, user):
        return max(0.0, self.budget - self.spent(user))

    def record(self, user, tokens):
        """Add `tokens` to the user's total. Raises BudgetExceeded when over budget."""
        if tokens < 0:
            raise ValueError("tokens must not be negative")
        self.tokens[user] += tokens
        if self.spent(user) > self.budget:
            if self.log:
                self.log.error("budget_exceeded", user=user, spent=self.spent(user))
            raise BudgetExceeded(user, self.spent(user), self.budget)
