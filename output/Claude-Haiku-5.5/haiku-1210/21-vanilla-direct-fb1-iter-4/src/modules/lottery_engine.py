"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes multi-prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict mapping prize name -> list of winning employee dicts.
        """
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            winners = self._run_with_wait_notice(pool, prize)

            if winners is None:
                print(f"Warning: not enough eligible candidates remain for '{name}'. "
                      f"The draw for this prize has been terminated.")
                results[name] = []
                continue

            results[name] = winners

            if not prize["allow_duplicate"]:
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        return results

    def _run_with_wait_notice(self, pool, prize):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._draw(pool, prize)
        finally:
            timer.cancel()

    def _weight(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _draw(self, pool, prize):
        """A-Res weighted sampling without replacement.

        Each candidate i with weight w_i receives key k_i = u_i ** (1 / w_i),
        computed in log form as log(u_i) / w_i to avoid numerical underflow.
        The candidates with the largest keys are selected.
        Returns None if there are not enough eligible candidates.
        """
        quantity = prize["quantity"]
        weight_rule = prize["weight_rule"]

        candidates = []
        for employee in pool:
            weight = self._weight(employee, weight_rule)
            if weight > 0:
                candidates.append((employee, weight))

        if len(candidates) < quantity:
            return None

        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]
