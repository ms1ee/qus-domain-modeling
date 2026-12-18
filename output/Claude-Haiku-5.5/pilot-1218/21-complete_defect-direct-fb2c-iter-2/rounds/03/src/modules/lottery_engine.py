"""Weighted lottery execution using the A-Res algorithm."""

import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
SLOW_DRAW_THRESHOLD_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input."""

    def __init__(self, rng=None, slow_threshold=SLOW_DRAW_THRESHOLD_SECONDS):
        self._rng = rng if rng is not None else random.Random()
        self._slow_threshold = slow_threshold

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = [
                employee
                for employee in employees
                if employee["employee_id"] not in excluded_ids
            ]
            winners = self._draw_with_notice(candidates, prize)

            if winners is None:
                print(
                    f"Not enough candidates for {name}: needed {prize['quantity']}, "
                    f"available {self._eligible_count(candidates, prize)}. "
                    f"Draw for {name} has been terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                for winner in winners:
                    excluded_ids.add(winner["employee_id"])

        print("Lottery finished.")
        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            name = prize["name"]
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a boolean.")

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _eligible_count(self, candidates, prize):
        return sum(
            1 for employee in candidates
            if self._weight(employee, prize["weight_rule"]) > 0
        )

    def _draw_with_notice(self, candidates, prize):
        """Run one prize draw, printing a wait notice if it takes too long."""
        timer = threading.Timer(
            self._slow_threshold,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._draw(candidates, prize)
        finally:
            timer.cancel()

    def _draw(self, candidates, prize):
        """A-Res weighted sampling without replacement.

        Each candidate i with weight w_i receives key = u_i^(1/w_i), where u_i is
        uniform in (0, 1]. The top-k keys give the sample. Computed in log-space
        for numerical stability: log(u_i) / w_i is monotone in u_i^(1/w_i).
        Returns None if there are not enough eligible candidates.
        """
        quantity = prize["quantity"]
        eligible = []
        for employee in candidates:
            weight = self._weight(employee, prize["weight_rule"])
            if weight > 0:
                eligible.append((employee, weight))

        if len(eligible) < quantity:
            return None

        keyed = []
        for position, (employee, weight) in enumerate(eligible):
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, position, employee))

        keyed.sort(key=lambda item: (item[0], -item[1]), reverse=True)
        return [employee for _, _, employee in keyed[:quantity]]
