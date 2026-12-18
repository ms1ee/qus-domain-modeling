"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import math
import random
import sys
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # When no generator is injected, the module-level random functions are used.
        self._rng = rng

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule", "allow_duplicate".

        Winners remain in the candidate pool for subsequent prizes, unless a
        prize disallows repeated wins, in which case anyone who already won
        is excluded from that prize's candidates. If a prize has not enough
        candidates, its draw is terminated and it receives an empty list.

        Returns a dict mapping prize name to the list of winning employees.
        """
        results = {}
        winner_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            print(f"Drawing {name} ({index}/{total})...")

            pool = [e for e in employees
                    if allow_duplicate or e["employee_id"] not in winner_ids]
            weights = self.compute_weights(pool, prize["weight_rule"])
            eligible = [(e, w) for e, w in zip(pool, weights) if w > 0]

            if quantity <= 0 or len(eligible) < quantity:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"available {len(eligible)}. Draw for this prize is terminated.")
                results[name] = []
                continue

            selected = self._draw_with_notice(eligible, quantity)
            results[name] = list(selected)
            for employee in selected:
                winner_ids.add(employee["employee_id"])
        return results

    def compute_weights(self, pool, weight_rule):
        """Compute normalized weights (metric value / total metric value)."""
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError(f"unknown weight rule: {weight_rule}")
        count = len(pool)
        if count == 0:
            return []
        if weight_rule == "equal":
            metrics = [1.0] * count
        elif weight_rule == "score":
            # Probability inversely proportional to participation points.
            # Points below 1 are treated as 1 to avoid division by zero.
            metrics = [1.0 / max(float(e["score"]), 1.0) for e in pool]
        else:
            # Probability proportional to length of employment.
            metrics = [max(0.0, float(e["tenure"])) for e in pool]
        total = sum(metrics)
        if total <= 0:
            return [0.0] * count
        return [m / total for m in metrics]

    def _draw_with_notice(self, eligible, quantity):
        """Perform the draw, showing a wait notice if it takes over 3 seconds."""
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(eligible, quantity)
        finally:
            timer.cancel()

    def _next_uniform(self):
        """Uniform random number in (0, 1)."""
        if self._rng is not None:
            u = self._rng.random()
        else:
            u = random.random()
        if u <= 0.0:
            u = sys.float_info.min
        return u

    def _a_res(self, eligible, quantity):
        """Efraimidis-Spirakis A-Res: key = ln(u) / w, keep the k largest keys.

        Equivalent to the key u^(1/w) with the k largest values.
        """
        keyed = []
        for position, (employee, weight) in enumerate(eligible):
            u = self._next_uniform()
            key = math.log(u) / weight
            keyed.append((key, position, employee))
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [employee for _, _, employee in keyed[:quantity]]
