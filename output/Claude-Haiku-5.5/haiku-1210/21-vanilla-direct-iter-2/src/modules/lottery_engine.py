"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns a dict mapping prize name to the list of winning employees.
        If a prize cannot be filled, it is terminated with a prompt and
        maps to an empty list.
        """
        results = {}
        pool = list(employees)
        total_prizes = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            if quantity <= 0:
                raise ValueError(f"Invalid quantity for prize {name}.")
            if rule not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}: {rule}")

            print(f"Drawing {name} ({index}/{total_prizes})...")

            weights = self._compute_weights(pool, rule)
            candidates = [(emp, w) for emp, w in zip(pool, weights) if w > 0]

            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(candidates)} available. This prize draw is terminated."
                )
                results[name] = []
                continue

            winners = self._run_with_progress(candidates, quantity)
            results[name] = winners

            if not allow_duplicate:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in winner_ids]

        return results

    def _compute_weights(self, pool, rule):
        if not pool:
            return []
        if rule == "equal":
            return [1.0] * len(pool)
        metric = "score" if rule == "score" else "tenure"
        values = [float(emp[metric]) for emp in pool]
        total = sum(values)
        if total <= 0:
            print(f"Warning: total {metric} is zero; falling back to uniform weighting.")
            return [1.0] * len(pool)
        return [value / total for value in values]

    def _run_with_progress(self, candidates, quantity):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, quantity):
        """Algorithm A-Res: key = u^(1/w), keep the k largest keys.

        Computed in log space as log(u) / w to avoid numerical underflow.
        """
        keyed = []
        for emp, weight in candidates:
            u = 1.0 - self._rng.random()  # u in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(emp) for _, emp in keyed[:quantity]]
