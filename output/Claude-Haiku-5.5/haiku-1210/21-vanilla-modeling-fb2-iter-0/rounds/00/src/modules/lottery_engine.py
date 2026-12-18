"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime

WAIT_NOTICE_SECONDS = 3.0
KNOWN_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs the draw for all prizes in order without requiring user input.

    A-Res (Efraimidis & Spirakis): for each candidate i with weight w_i,
    draw u_i ~ U(0,1) and compute key_i = u_i ** (1 / w_i); the k candidates
    with the largest keys form a weighted sample without replacement.
    The log form log(u_i) / w_i is used for numerical stability.
    """

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.warnings = []
        self.status = "NOT_STARTED"
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Execute the draw.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns {prize name: [winner dicts]} in draw order.
        """
        self.warnings = []
        self.status = "RUNNING"
        self.started_at = datetime.now()

        results = {}
        removed_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({index}/{total})...")

            candidates = [emp for emp in employees if emp["employee_id"] not in removed_ids]
            if quantity > len(candidates):
                message = (
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw for this prize is terminated."
                )
                self.warnings.append(message)
                print(message)
                results[name] = []
                continue

            weights = self._compute_weights(candidates, prize["weight_rule"])
            winners = self._draw_with_notice(candidates, quantity, weights)
            results[name] = winners

            if not prize.get("allow_duplicate", False):
                removed_ids.update(winner["employee_id"] for winner in winners)

        self.status = "COMPLETED"
        self.completed_at = datetime.now()
        return results

    def _compute_weights(self, candidates, weight_rule):
        """Normalized individual weights: w_i = metric_i / total metric."""
        if weight_rule not in KNOWN_WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        if weight_rule == "equal":
            raw = [1.0] * len(candidates)
        else:
            field = "score" if weight_rule == "score" else "tenure"
            raw = [max(0.0, float(emp[field])) for emp in candidates]
            if sum(raw) <= 0:
                message = (
                    f"All candidates have zero {field}; falling back to uniform weighting."
                )
                self.warnings.append(message)
                print(message)
                raw = [1.0] * len(candidates)
        total = sum(raw)
        return [value / total for value in raw]

    def _draw_with_notice(self, candidates, quantity, weights):
        timer = threading.Timer(
            WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self.weighted_sample(candidates, quantity, weights)
        finally:
            timer.cancel()

    def weighted_sample(self, candidates, k, weights):
        """A-Res weighted sampling without replacement; returns k employee copies."""
        pairs = list(zip(candidates, weights))
        # Shuffle first so ties (e.g. zero-weight candidates) are resolved randomly.
        self._rng.shuffle(pairs)

        keyed = []
        for employee, weight in pairs:
            if weight <= 0:
                key = -math.inf
            else:
                u = self._rng.random()
                while u <= 0.0:
                    u = self._rng.random()
                key = math.log(u) / weight
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:k]]
