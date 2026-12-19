"""Lottery execution engine based on weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        # By default use the module-level random functions so that random.seed()
        # and random.random() patches apply to the draw.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """
        Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name -> list of winning employee dicts.

        Winners always stay in the candidate pool. If a prize does not allow duplicates,
        employees who already won an earlier prize are excluded from its candidate pool.
        If there are not enough candidates for a prize, that prize's draw is terminated
        and an empty list is returned for it.
        """
        results = {}
        winner_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            if allow_duplicate:
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in winner_ids]
            quantity = int(prize["quantity"])
            if quantity <= 0 or len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue
            winners = self._timed_draw(candidates, quantity, prize["weight_rule"])
            results[name] = winners
            winner_ids.update(w["employee_id"] for w in winners)
        return results

    def _timed_draw(self, candidates, quantity, weight_rule):
        """Perform a draw and show a waiting message if it takes longer than the threshold."""
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._draw(candidates, quantity, weight_rule)
        finally:
            timer.cancel()

    def _next_uniform(self):
        """Return a uniform random number in the open interval (0, 1]."""
        u = self._rng.random()
        while u <= 0.0:
            u = self._rng.random()
        return u

    def _draw(self, candidates, quantity, weight_rule):
        """Select `quantity` distinct employees using A-Res weighted sampling without replacement."""
        weights = self._compute_weights(candidates, weight_rule)
        positive = []
        zero = []
        for employee, weight in zip(candidates, weights):
            if weight > 0.0:
                # A-Res key = u^(1/w); the log form log(u)/w gives the same ordering
                # and avoids numerical underflow.
                key = math.log(self._next_uniform()) / weight
                positive.append((key, employee))
            else:
                zero.append(employee)

        positive.sort(key=lambda item: item[0], reverse=True)
        selected = [employee for _, employee in positive[:quantity]]

        if len(selected) < quantity:
            # Zero-probability candidates are only used when positive-weight candidates
            # are exhausted; they are then chosen uniformly at random (no list-order bias).
            remaining = quantity - len(selected)
            keyed_zero = [(self._next_uniform(), employee) for employee in zero]
            keyed_zero.sort(key=lambda item: item[0], reverse=True)
            selected.extend(employee for _, employee in keyed_zero[:remaining])
        return selected

    def _compute_weights(self, candidates, weight_rule):
        """
        Compute normalized individual weights for the given rule.

        equal:  every employee has metric 1.
        score:  metric = 1 / (participation points + 1), so probability decreases
                as participation points increase and is defined for 0 points.
        tenure: metric = length of employment in months.
        Individual weight = individual metric / total metric.
        """
        count = len(candidates)
        if weight_rule == "equal":
            metrics = [1.0] * count
        elif weight_rule == "score":
            metrics = [1.0 / (max(float(e["score"]), 0.0) + 1.0) for e in candidates]
        elif weight_rule == "tenure":
            metrics = [max(float(e["tenure"]), 0.0) for e in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        total = sum(metrics)
        if total <= 0:
            return [1.0 / count] * count
        return [m / total for m in metrics]
