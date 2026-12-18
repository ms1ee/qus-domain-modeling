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

        When a prize has allow_duplicate=False, its winners are removed from the
        candidate pool for all subsequent prizes. Winners of prizes with
        allow_duplicate=True stay in the pool. A prize never selects the same
        employee twice. Employees are tracked by position, not by employee_id.
        """
        employees = list(employees or [])
        prizes = self._normalize_prizes(prizes)
        self._check_employees(employees)

        results = {}
        pool = list(range(len(employees)))  # indices of eligible employees
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({position}/{total})...")
            winner_indices = self._draw_prize(employees, pool, prize)
            results[prize["name"]] = [employees[i] for i in winner_indices]
            if winner_indices and not prize["allow_duplicate"]:
                won = set(winner_indices)
                pool = [i for i in pool if i not in won]
        return results

    def _draw_prize(self, employees, pool, prize):
        """Return the list of selected employee indices for one prize."""
        name = prize["name"]
        quantity = prize["quantity"]
        candidates = self._compute_weights(employees, pool, prize["weight_rule"])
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

    def _compute_weights(self, employees, pool, weight_rule):
        """Return (index, normalized_weight) pairs for employees with positive weight."""
        if weight_rule == "equal":
            raw = [(i, 1.0) for i in pool]
        elif weight_rule == "score":
            raw = [(i, float(employees[i]["score"])) for i in pool]
        else:  # "tenure"
            raw = [(i, float(employees[i]["tenure"])) for i in pool]
        total = sum(w for _, w in raw)
        if total <= 0:
            return []
        # Normalized weight: individual metric value / total metric value.
        return [(i, w / total) for i, w in raw if w > 0]

    def _a_res_sample(self, weighted, quantity):
        """Algorithm A-Res: key_i = u_i^(1/w_i); keep the k largest keys.

        The logarithm ln(key_i) = ln(u_i) / w_i is used instead, which preserves
        the ordering and avoids floating-point underflow.
        """
        keyed = []
        for index, weight in weighted:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]

    def _check_employees(self, employees):
        if not employees:
            raise ValueError("Employee list is empty.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record missing key '{key}'.")

    def _normalize_prizes(self, prizes):
        """Return normalized copies of the prize dicts, raising on invalid rules."""
        prizes = list(prizes or [])
        if not prizes:
            raise ValueError("No prizes configured.")
        normalized = []
        for prize in prizes:
            name = str(prize["name"])
            rule = prize["weight_rule"]
            if rule not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for '{name}': {rule!r}.")
            quantity = int(prize["quantity"])
            if quantity <= 0:
                raise ValueError(f"Quantity for '{name}' must be a positive integer.")
            normalized.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": bool(prize["allow_duplicate"]),
            })
        return normalized
