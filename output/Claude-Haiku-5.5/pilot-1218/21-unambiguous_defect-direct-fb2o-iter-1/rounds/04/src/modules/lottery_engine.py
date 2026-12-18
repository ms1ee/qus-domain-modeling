"""Lottery engine: weighted sampling with the A-Res algorithm."""

import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_NOTICE_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict: prize name -> list of winner employee dicts.
        A prize whose candidate pool is too small gets an empty list.
        """
        self._validate_prizes(prizes)
        results = {}
        pool = [dict(employee) for employee in employees]
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_with_notice(pool, prize)
            if winners is None:
                print(f"Not enough candidates left for {name}. The draw for this prize has been terminated.")
                results[name] = []
                continue
            results[name] = winners
            if not prize["allow_duplicate"]:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [employee for employee in pool if employee["employee_id"] not in winner_ids]
        return results

    def _draw_with_notice(self, pool, prize):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._draw(pool, prize)
        finally:
            timer.cancel()

    def _draw(self, pool, prize):
        weights = self._normalized_weights(pool, prize["weight_rule"])
        eligible = sum(1 for weight in weights if weight > 0)
        if eligible < prize["quantity"]:
            return None
        return self._a_res_sample(pool, weights, prize["quantity"])

    def _normalized_weights(self, candidates, weight_rule):
        if not candidates:
            return []
        if weight_rule == "equal":
            return [1.0] * len(candidates)
        metric = "score" if weight_rule == "score" else "tenure"
        values = [float(employee[metric]) for employee in candidates]
        total = sum(values)
        if total <= 0:
            return [0.0] * len(candidates)
        # individual weight = individual metric value / total metric value
        return [value / total for value in values]

    def _a_res_sample(self, candidates, weights, quantity):
        """Weighted sampling without replacement using A-Res.

        Each item gets key = u ** (1 / w) with u uniform in (0, 1].
        The k items with the largest keys are selected. The logarithm
        log(u) / w is used, which yields the same ordering and avoids underflow.
        """
        keyed = []
        for employee, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u_value = 1.0 - self._rng.random()
            key = math.log(u_value) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:quantity]]

    @staticmethod
    def _validate_prizes(prizes):
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity must be a positive integer for prize {name}.")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be boolean for prize {name}.")
