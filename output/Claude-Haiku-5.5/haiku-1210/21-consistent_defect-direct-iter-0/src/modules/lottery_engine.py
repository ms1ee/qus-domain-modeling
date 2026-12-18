"""Lottery execution engine based on weighted random sampling (A-Res)."""

import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    def __init__(self, rng=None, wait_notice_seconds=WAIT_NOTICE_SECONDS):
        self._rng = rng if rng is not None else random.Random()
        self._wait_notice_seconds = wait_notice_seconds

    def execute_lottery(self, employees, prizes):
        """
        Draw prizes in the given order.

        employee: dict with keys "name", "employee_id", "score", "tenure"
        prize: dict with keys "name", "quantity", "weight_rule", "allow_duplicate"

        Winners remain in the global candidate pool. For a prize whose
        allow_duplicate is False, employees who already won an earlier prize
        are not eligible for that prize; for True they may be drawn again.
        If a prize cannot be filled, it is terminated with an empty list.

        Returns an ordered dict: prize name -> list of winning employees.
        """
        self._validate_prizes(prizes)
        results = {}
        winner_ids = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print("Drawing {} ({}/{})...".format(name, position, total_prizes))

            allow_duplicate = bool(prize.get("allow_duplicate", False))
            pool = [employee for employee in employees
                    if allow_duplicate or employee["employee_id"] not in winner_ids]
            weights = self.compute_weights(pool, prize["weight_rule"])
            positive_count = sum(1 for weight in weights if weight > 0)

            if positive_count < quantity:
                print("Insufficient candidates for {}: need {}, only {} available. "
                      "Draw terminated.".format(name, quantity, positive_count))
                results[name] = []
                continue

            winners = self._run_with_notice(
                lambda: self._weighted_sample(pool, weights, quantity))
            results[name] = winners
            winner_ids.update(winner["employee_id"] for winner in winners)

        return results

    def compute_weights(self, pool, weight_rule):
        """Return normalized selection weights (summing to 1) for the candidate pool."""
        count = len(pool)
        if count == 0:
            return []
        if weight_rule == "equal":
            metrics = [1.0] * count
        elif weight_rule == "score":
            # Probability inversely proportional to participation points.
            metrics = [1.0 / (max(employee["score"], 0) + 1) for employee in pool]
        elif weight_rule == "tenure":
            # Probability proportional to length of employment.
            metrics = [float(max(employee["tenure"], 0)) for employee in pool]
        else:
            raise ValueError("Unknown weight rule: {}".format(weight_rule))

        total = sum(metrics)
        if total <= 0:
            return [1.0 / count] * count
        return [metric / total for metric in metrics]

    def _weighted_sample(self, pool, weights, k):
        """A-Res: key = u^(1/w); keep the k largest keys (computed in log space)."""
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [pool[index] for _, index in keyed[:k]]

    def _run_with_notice(self, func):
        """Show a waiting message if a single draw exceeds the threshold."""
        timer = threading.Timer(self._wait_notice_seconds,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        for prize in prizes:
            if not prize.get("name"):
                raise ValueError("Prize name is required.")
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError("Invalid weight rule: {}".format(prize.get("weight_rule")))
