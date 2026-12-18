"""Weighted random lottery execution using the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input.

    Weighted sampling uses Algorithm A-Res: for each eligible employee with
    weight w, draw u ~ U(0,1) and compute key = u^(1/w); the employees with the
    largest keys are selected. Internally log(u)/w is used, which has the same
    ordering and avoids numeric underflow. Normalising weights
    (individual metric / total metric) does not change the selection order.
    """

    LONG_DRAW_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # Default to the global random module so that random.seed() controls draws.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in the given order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns dict mapping prize name to the list of winning employees, in
        prize order. A prize that cannot be fully drawn is terminated and maps
        to an empty list.
        """
        self._validate_prizes(prizes)
        results = {}
        winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            if prize["allow_duplicate"]:
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in winner_ids]

            winners = self._draw_with_timer(pool, prize["weight_rule"], quantity)
            if winners is None:
                available = self._count_eligible(pool, prize["weight_rule"])
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(needed {quantity}, available {available}). "
                    "The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            for winner in winners:
                winner_ids.add(winner["employee_id"])

        return results

    def _draw_with_timer(self, pool, weight_rule, quantity):
        timer = threading.Timer(
            self.LONG_DRAW_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(pool, weight_rule, quantity)
        finally:
            timer.cancel()

    def _weighted_sample(self, pool, weight_rule, quantity):
        keyed = []
        for employee in pool:
            weight = self._weight(employee, weight_rule)
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, employee))

        if len(keyed) < quantity:
            return None
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    def _count_eligible(self, pool, weight_rule):
        return sum(1 for e in pool if self._weight(e, weight_rule) > 0)

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"unknown weight rule: {weight_rule}")

    def _validate_prizes(self, prizes):
        if not isinstance(prizes, (list, tuple)) or not prizes:
            raise ValueError("prizes must be a non-empty list")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"prize is missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"quantity must be a positive integer: {prize['name']}")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate must be a boolean: {prize['name']}")
