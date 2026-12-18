"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Draw prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict mapping prize name to list of winning employee dicts
        (empty list if the draw for that prize was terminated).
        """
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            winners = self._draw_with_wait_notice(pool, prize)
            if winners is None:
                available = self._count_candidates(pool, prize["weight_rule"])
                print(
                    f"Not enough candidates for {name} "
                    f"(required: {prize['quantity']}, available: {available}). "
                    f"Draw terminated for this prize."
                )
                results[name] = []
                continue

            results[name] = winners

            if not prize.get("allow_duplicate", False):
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in won_ids]

        return results

    def _draw_with_wait_notice(self, pool, prize):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self.weighted_sample(pool, prize)
        finally:
            timer.cancel()

    def weighted_sample(self, pool, prize):
        """
        A-Res weighted sampling without replacement.
        Each candidate gets key = u^(1/w) (computed in log form as ln(u)/w);
        the candidates with the largest keys are selected.
        Returns the list of winners, or None if there are not enough candidates.
        """
        quantity = int(prize["quantity"])
        rule = prize["weight_rule"]
        if quantity <= 0:
            return []

        keyed = []
        for emp in pool:
            weight = self._weight(emp, rule)
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, emp))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]

    def _count_candidates(self, pool, rule):
        return sum(1 for emp in pool if self._weight(emp, rule) > 0)

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(max(employee["score"], 0))
        if rule == "tenure":
            return float(max(employee["tenure"], 0))
        raise ValueError(f"Unknown weight rule: {rule}")
