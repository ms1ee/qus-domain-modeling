"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5
WAIT_MESSAGE_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize weighted draws without any user input."""

    def __init__(self):
        self._rng = random.Random()
        self.wait_seconds = WAIT_MESSAGE_SECONDS

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict mapping prize name -> list of winning employee dicts.
        A prize that cannot be filled (not enough eligible candidates) maps to an empty list.
        """
        self._validate_prizes(prizes)

        excluded_ids = set()
        results = {}
        total_prizes = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total_prizes})...")

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            winners = self._draw_one(candidates, prize)

            if winners is None:
                print(f"Not enough candidates for {name}. The draw for this prize is terminated.")
                results[name] = []
                continue

            results[name] = winners

            if not prize["allow_duplicate"]:
                for winner in winners:
                    excluded_ids.add(winner["employee_id"])

        return results

    def _draw_one(self, candidates, prize):
        """Perform one A-Res weighted sampling without replacement.

        Returns the list of winners, or None if there are not enough eligible candidates.
        """
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        eligible = []
        for employee in candidates:
            weight = self._weight(employee, rule)
            if weight > 0:
                eligible.append((employee, weight))

        if len(eligible) < quantity:
            return None

        timer = threading.Timer(self.wait_seconds, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee, weight in eligible:
                # u is in (0, 1]; A-Res key = u^(1/w). Comparing log(u)/w is equivalent and numerically stable.
                u = 1.0 - self._rng.random()
                key = math.log(u) / weight
                keyed.append((key, employee))
            keyed.sort(key=lambda item: item[0], reverse=True)
            winners = [employee for _, employee in keyed[:quantity]]
        finally:
            timer.cancel()

        return winners

    @staticmethod
    def _weight(employee, rule):
        """Individual weight. Normalization (value / total) does not change A-Res ordering."""
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a boolean.")
