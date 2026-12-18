"""Lottery execution engine using the A-Res weighted random sampling algorithm."""

import heapq
import math
import random
import threading
import time
from datetime import datetime


class LotteryEngine:
    """Runs weighted random draws for a list of prizes without user input."""

    ALGORITHM = "A-Res (Algorithm A-Res weighted random sampling)"
    SLOW_DRAW_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.algorithm = self.ALGORITHM
        self.started_at = None
        self.completed_at = None
        self.duration_ms = 0

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).
        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate_inputs(employees, prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)
        self.started_at = datetime.now()
        start = time.perf_counter()
        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({index}/{total})...")
            winners = self._draw_prize(pool, prize)
            results[prize["name"]] = winners
            if winners:
                print(f"Completed {prize['name']}: {len(winners)} winner(s).")
            if winners and not prize["allow_duplicate"]:
                won_ids = {id(winner) for winner in winners}
                pool = [emp for emp in pool if id(emp) not in won_ids]
        self.duration_ms = int((time.perf_counter() - start) * 1000)
        self.completed_at = datetime.now()
        return results

    # ----------------------------------------------------------------- helpers
    def _draw_prize(self, pool, prize):
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        candidates = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((weight, employee))
        if len(candidates) < quantity:
            print(
                f"Not enough candidates for '{prize['name']}': required {quantity}, "
                f"available {len(candidates)}. The draw for this prize is terminated."
            )
            return []
        timer = threading.Timer(self.SLOW_DRAW_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res(self, candidates, k):
        """A-Res: key = u^(1/w); keep the k items with the largest keys.

        Computed in log space (log(u) / w) to avoid numerical underflow;
        the ordering of keys is identical.
        """
        reservoir = []
        for index, (weight, employee) in enumerate(candidates):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            key = math.log(u) / weight
            item = (key, index, employee)
            if len(reservoir) < k:
                heapq.heappush(reservoir, item)
            elif key > reservoir[0][0]:
                heapq.heapreplace(reservoir, item)
        reservoir.sort(key=lambda it: it[0], reverse=True)
        return [employee for _, _, employee in reservoir]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")

    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("Employee list is empty.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record missing key: {key}")
        if not prizes:
            raise ValueError("No prizes configured.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")
