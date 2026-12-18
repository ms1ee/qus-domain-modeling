"""Weighted random lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


WAIT_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes the multi-prize draw without requiring user input."""

    def __init__(self, seed=None):
        # Without an explicit seed the global `random` module is used, so that
        # callers controlling random.seed() get reproducible draws.
        self._rng = random.Random(seed) if seed is not None else random

    def execute_lottery(self, employees, prizes):
        """
        Run the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        pool = [dict(e) for e in employees]
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = self._eligible_candidates(pool, prize["weight_rule"])
            if len(candidates) < quantity:
                print(
                    f"Warning: not enough eligible candidates for {name} "
                    f"(needed {quantity}, available {len(candidates)}). "
                    f"Draw terminated for this prize."
                )
                results[name] = []
                continue

            winners = self._timed_draw(candidates, quantity)
            results[name] = winners
            print(f"{name} draw complete: {len(winners)} winner(s).")

            if not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Each prize must have a name.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{name}' must have a positive integer quantity.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _eligible_candidates(self, pool, weight_rule):
        """Return (employee, weight) pairs with positive weight.

        Weight normalisation (w_i / sum(w)) is implicit: A-Res only depends on
        relative weights, so the resulting selection probabilities are proportional
        to each individual's metric value divided by the total metric value.
        """
        candidates = []
        for employee in pool:
            weight = self._weight(employee, weight_rule)
            if weight > 0:
                candidates.append((employee, weight))
        return candidates

    def _timed_draw(self, candidates, quantity):
        """Run the draw, printing a wait message if it takes longer than the threshold."""
        timer = threading.Timer(
            WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, quantity):
        """
        A-Res weighted reservoir sampling.

        For each item i with weight w_i, draw u_i ~ U(0, 1] and compute the key
        k_i = u_i ** (1 / w_i). The `quantity` items with the largest keys are
        selected. The log form log(u_i) / w_i is used for numerical stability;
        it is monotonic with k_i, so the ranking is identical.
        """
        keyed = []
        for position, (employee, weight) in enumerate(candidates):
            u = 1.0 - self._rng.random()  # (0, 1], avoids log(0)
            key = math.log(u) / weight
            keyed.append((key, position, employee))

        selected = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [dict(employee) for _, _, employee in selected]
