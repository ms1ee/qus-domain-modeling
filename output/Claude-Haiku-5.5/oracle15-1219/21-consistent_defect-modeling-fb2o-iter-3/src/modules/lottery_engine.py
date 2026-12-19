"""Weighted random sampling draw engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Executes multi-prize draws without user input.

    Winners are never removed from the candidate pool. For a prize whose
    allow_duplicate flag is False, employees who already won an earlier prize
    are not eligible for it; for allow_duplicate True they remain eligible.
    """

    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    SLOW_DRAW_THRESHOLD_SECONDS = 3.0
    MIN_POINTS = 1e-6

    def __init__(self, rng=None):
        # By default the module-level random functions are used at call time,
        # so random.seed() and patched random functions take effect.
        self.rng = rng if rng is not None else random
        self.warnings = []
        self.started_at = None
        self.completed_at = None
        self.completed = False

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict mapping prize name to list of winning employee dicts.
        """
        self._validate_input(employees, prizes)
        self.warnings = []
        self.completed = False
        self.started_at = datetime.now()

        results = {}
        winner_ids = set()
        total_prizes = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total_prizes})...")
            selected, available = self._draw_single_prize(employees, prize, winner_ids)
            if selected is None:
                message = (
                    f"Not enough candidates for {name}: need {prize['quantity']}, "
                    f"available {available}. Draw for this prize is terminated."
                )
                self.warnings.append(message)
                print(message)
                results[name] = []
                continue
            results[name] = selected
            winner_ids.update(winner["employee_id"] for winner in selected)

        self.completed_at = datetime.now()
        self.completed = True
        return results

    def _draw_single_prize(self, employees, prize, winner_ids):
        allow_duplicate = bool(prize["allow_duplicate"])
        quantity = prize["quantity"]
        candidates = [
            employee for employee in employees
            if allow_duplicate or employee["employee_id"] not in winner_ids
        ]
        if len(candidates) < quantity:
            return None, len(candidates)

        weights = self.compute_weights(candidates, prize["weight_rule"])

        timer = threading.Timer(self.SLOW_DRAW_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            selected = self.weighted_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

        if selected is None:
            return None, len(candidates)
        return selected, len(candidates)

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")

    def compute_weights(self, candidates, rule):
        """Compute normalized selection weights for each candidate.

        equal : every candidate has the same weight.
        score : metric = 1 / participation points (points are floored at a tiny
                positive value so the inverse stays finite), so the probability
                is inversely proportional to participation points.
        tenure: metric = length of employment; weight = metric / total metric.
                Candidates with zero tenure get weight 0 and are never selected.
        """
        count = len(candidates)
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            raw = [1.0 / max(float(c["score"]), self.MIN_POINTS) for c in candidates]
        elif rule == "tenure":
            raw = [max(float(c["tenure"]), 0.0) for c in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(raw)
        if total <= 0:
            raw = [1.0] * count
            total = float(count)
        return [value / total for value in raw]

    def weighted_sample(self, items, weights, k):
        """A-Res weighted random sampling without replacement.

        Each item i with weight w_i > 0 receives key = u_i^(1/w_i), where u_i is
        drawn uniformly from [0, 1). The k items with the largest keys are
        selected. The key is evaluated as log(u)/w, which has the same ordering
        but avoids numerical underflow for small weights.
        Items with weight 0 are never selected.
        Returns None if there are fewer than k eligible items.
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = self.rng.random()
            if u <= 0.0:
                key = float("-inf")
            else:
                key = math.log(u) / weight
            keyed.append((key, index))
        if len(keyed) < k:
            return None
        top = heapq.nlargest(k, keyed)
        return [items[index] for _, index in top]

    def _validate_input(self, employees, prizes):
        if not isinstance(employees, list) or not employees:
            raise ValueError("Employee list must be a non-empty list.")
        if not isinstance(prizes, list) or not prizes:
            raise ValueError("Prize list must be a non-empty list.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key: {key}")
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {prize['name']}")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
