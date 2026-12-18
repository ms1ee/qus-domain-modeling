"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime

from typing import Optional


class LotteryEngine:
    """Runs multi-prize weighted draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    ALGORITHM = "A-Res"

    def __init__(self):
        self.started_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None
        self.algorithm = self.ALGORITHM

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """
        employees: dicts with keys name, employee_id, score, tenure.
        prizes: dicts with keys name, quantity, weight_rule ("equal"|"score"|"tenure"),
                allow_duplicate (bool). Draw order follows the list order.
        Returns {prize name: [employee dicts]} in draw order.

        Winners are never removed from the employee list. Eligibility for a later
        prize is governed by that prize's allow_duplicate flag: when False, anyone
        who has already won a prize is excluded from it. Within one prize, a person
        is selected at most once.
        """
        self.started_at = datetime.now()
        results = {}
        already_won = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({index}/{total})...")

            if prize.get("allow_duplicate", False):
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in already_won]

            weights = self.compute_weights(candidates, prize["weight_rule"])
            positive = [(e, w) for e, w in zip(candidates, weights) if w > 0]

            if len(positive) < quantity:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"available {len(positive)}. Draw for this prize is terminated.")
                results[name] = []
                continue

            winners = self._draw_with_timer(positive, quantity)
            results[name] = winners
            for winner in winners:
                already_won.add(winner["employee_id"])

        self.completed_at = datetime.now()
        return results

    def compute_weights(self, candidates: list, weight_rule: str) -> list:
        """Normalized weights for the candidates according to the weight rule."""
        n = len(candidates)
        if n == 0:
            return []
        if weight_rule == "equal":
            raw = [1.0] * n
        elif weight_rule == "score":
            # Probability inversely proportional to participation points.
            raw = [1.0 / (max(float(e["score"]), 0.0) + 1.0) for e in candidates]
        elif weight_rule == "tenure":
            # Probability proportional to length of employment.
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]
        else:
            raise ValueError(f"未知的加权规则: {weight_rule}")

        total = sum(raw)
        if total <= 0:
            # Fallback: no metric information, use uniform weights.
            return [1.0 / n] * n
        return [value / total for value in raw]

    def _draw_with_timer(self, items: list, quantity: int) -> list:
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_select(items, quantity)
        finally:
            timer.cancel()

    def _a_res_select(self, items: list, quantity: int) -> list:
        """
        Efficient Weighted Sampling Without Replacement (A-Res):
        key_i = u_i ** (1 / w_i); select the k items with the largest keys.
        Computed in log space: log(key_i) = log(u_i) / w_i.
        """
        keyed = []
        for index, (employee, weight) in enumerate(items):
            u = random.random()
            while u <= 0.0:
                u = random.random()
            key = math.log(u) / weight
            keyed.append((key, index, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, _, employee in keyed[:quantity]]
