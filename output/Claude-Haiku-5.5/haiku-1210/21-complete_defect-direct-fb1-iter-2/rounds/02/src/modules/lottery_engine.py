"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes multi-prize draws without any user interaction."""

    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_NOTICE_SECONDS = 3.0
    MAX_PRIZES = 5

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winning employees.

        Repeated-win rules:
          - An employee who won a prize with allow_duplicate=False is removed
            from the candidate pool for all subsequent prizes.
          - An employee who won a prize with allow_duplicate=True may only be
            drawn again by a later prize that also has allow_duplicate=True.
          - A prize never selects the same employee twice.
        """
        self._validate(employees, prizes)
        results = {}
        blocked = set()     # employee IDs that may not win any further prize
        repeatable = set()  # employee IDs that won a prize allowing repeats
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({position}/{total})...")
            pool = [
                e for e in employees
                if e["employee_id"] not in blocked
                and (e["employee_id"] not in repeatable or prize["allow_duplicate"])
            ]
            winners = self._draw_prize(pool, prize)
            results[prize["name"]] = winners
            for winner in winners:
                if prize["allow_duplicate"]:
                    repeatable.add(winner["employee_id"])
                else:
                    blocked.add(winner["employee_id"])
        return results

    def _draw_prize(self, pool, prize):
        name = prize["name"]
        quantity = prize["quantity"]
        candidates = self._compute_weights(pool, prize["weight_rule"])
        if len(candidates) < quantity:
            print(f"Draw for '{name}' terminated: {len(candidates)} eligible candidate(s) "
                  f"remain, but {quantity} winner(s) are required.")
            return []

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            winners = self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()
        return winners

    def _compute_weights(self, pool, weight_rule):
        """Return (employee, normalized_weight) pairs for employees with positive weight."""
        if weight_rule == "equal":
            raw = [(e, 1.0) for e in pool]
        elif weight_rule == "score":
            raw = [(e, float(e["score"])) for e in pool]
        else:  # "tenure"
            raw = [(e, float(e["tenure"])) for e in pool]
        total = sum(w for _, w in raw)
        if total <= 0:
            return []
        # Normalized weight: individual metric value / total metric value.
        return [(e, w / total) for e, w in raw if w > 0]

    def _a_res_sample(self, weighted, quantity):
        """Algorithm A-Res: key_i = u_i^(1/w_i); keep the k largest keys.

        The logarithm ln(key_i) = ln(u_i) / w_i is used instead, which preserves
        the ordering and avoids floating-point underflow.
        """
        keyed = []
        for employee, weight in weighted:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    def _validate(self, employees, prizes):
        if not isinstance(employees, list) or not employees:
            raise ValueError("Employee list is empty.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record missing key '{key}'.")
        if not isinstance(prizes, list) or not (1 <= len(prizes) <= self.MAX_PRIZES):
            raise ValueError(f"Prize count must be between 1 and {self.MAX_PRIZES}.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name '{prize['name']}'.")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Quantity for '{prize['name']}' must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for '{prize['name']}'.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate for '{prize['name']}' must be a boolean.")
