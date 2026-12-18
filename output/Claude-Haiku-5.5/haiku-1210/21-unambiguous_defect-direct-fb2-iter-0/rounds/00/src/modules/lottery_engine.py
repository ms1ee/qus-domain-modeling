"""Weighted random lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes prize draws in order without any user input."""

    WAIT_NOTICE_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5
    ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: ordered list of dicts with keys name, quantity, weight_rule,
                allow_duplicate.
        Returns dict: prize name -> list of winning employee dicts.
        """
        self._validate(employees, prizes)

        results = {}
        won_ids = set()
        blocked_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {self._ordinal(index)} Prize ({index}/{total})...")

            candidates = [
                e for e in employees
                if self._is_eligible(e, prize, won_ids, blocked_ids)
            ]
            weighted = []
            for employee in candidates:
                weight = self._weight(employee, prize["weight_rule"])
                if weight > 0:
                    weighted.append((employee, weight))

            quantity = prize["quantity"]
            if len(weighted) < quantity:
                print(f"Not enough candidates for '{prize['name']}': need {quantity}, "
                      f"available {len(weighted)}. Draw terminated for this prize.")
                results[prize["name"]] = []
                continue

            winners = self._run_with_wait_notice(weighted, quantity)
            results[prize["name"]] = winners

            for winner in winners:
                won_ids.add(winner["employee_id"])
                if not prize["allow_duplicate"]:
                    blocked_ids.add(winner["employee_id"])

            print(f"'{prize['name']}' draw finished: {len(winners)} winner(s).")

        return results

    def _validate(self, employees, prizes):
        if not employees:
            raise ValueError("Employee list is empty.")
        if not prizes:
            raise ValueError("No prizes configured.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name '{prize['name']}'.")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule '{prize['weight_rule']}'.")

    @staticmethod
    def _is_eligible(employee, prize, won_ids, blocked_ids):
        employee_id = employee["employee_id"]
        if employee_id in blocked_ids:
            return False
        if prize["allow_duplicate"]:
            return True
        return employee_id not in won_ids

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _run_with_wait_notice(self, weighted, quantity):
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(weighted, quantity)
        finally:
            timer.cancel()

    def _a_res(self, weighted, k):
        """Algorithm A-Res: key = u^(1/w); keep the k largest keys.

        Computed in log-space for numerical stability: log(key) = log(u) / w.
        """
        keyed = []
        for employee, weight in weighted:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:k]]

    @classmethod
    def _ordinal(cls, index):
        if 1 <= index <= len(cls.ORDINALS):
            return cls.ORDINALS[index - 1]
        return f"#{index}"
