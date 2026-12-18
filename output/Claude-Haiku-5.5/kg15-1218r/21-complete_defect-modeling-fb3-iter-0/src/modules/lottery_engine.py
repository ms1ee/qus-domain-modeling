"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs the multi-prize draw without any user input.

    A-Res (Efraimidis & Spirakis): each candidate with weight w receives the key
    u ** (1 / w) with u ~ Uniform(0, 1]; the k candidates with the largest keys are
    selected. Candidates with weight 0 remain in the pool but receive the lowest
    possible key, so they are only selected when no positive-weight candidate remains.
    """

    ALGORITHM_NAME = "A-Res"
    WAIT_NOTICE_SECONDS = 3.0
    MAX_PRIZES = 5
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.algorithm = self.ALGORITHM_NAME
        self.executed_at = None
        self.status = "pending"
        self.shortfall_prizes = []

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in the given order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name -> list of winning employee dicts (in prize order).
        """
        self._validate_prizes(prizes)
        self.executed_at = datetime.now()
        self.status = "running"
        self.shortfall_prizes = []

        pool = list(employees)
        results = {}
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_prize(pool, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        self.status = "completed"
        return results

    def _draw_prize(self, pool, prize):
        name = prize["name"]
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        candidates = [(employee, self._weight(employee, rule)) for employee in pool]

        if len(candidates) < quantity:
            self.shortfall_prizes.append(name)
            print(
                f"Not enough candidates for {name}: {quantity} needed, "
                f"{len(candidates)} available. Draw terminated for this prize."
            )
            return []

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            winners = self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()
        return winners

    def _a_res_sample(self, candidates, quantity):
        keyed = []
        for employee, weight in candidates:
            if weight > 0:
                u = 1.0 - self._rng.random()  # uniform in (0, 1]
                key = u ** (1.0 / weight)
            else:
                key = -1.0  # zero weight: selected only after all positive-weight candidates
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return max(0.0, float(employee["score"]))
        return max(0.0, float(employee["tenure"]))

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...")

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError(f"Prize name must be unique: '{name}'.")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{name}': quantity must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}': weight_rule must be equal, score or tenure.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"Prize '{name}': allow_duplicate must be a boolean.")
