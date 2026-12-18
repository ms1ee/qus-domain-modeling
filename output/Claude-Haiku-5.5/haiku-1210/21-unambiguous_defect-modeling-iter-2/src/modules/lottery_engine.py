"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import heapq
import math
import random
import threading

LONG_DRAW_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes) -> dict:
        """Draw winners prize by prize.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule
                ("equal" | "score" | "tenure"), allow_duplicate (bool).
        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        pool = list(employees)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({position}/{total})...")

            candidates = []
            for employee in pool:
                weight = self._weight(employee, prize["weight_rule"])
                if weight > 0:
                    candidates.append((employee, weight))

            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: required {quantity}, "
                    f"available {len(candidates)}. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print(LONG_DRAW_MESSAGE))
            timer.daemon = True
            timer.start()
            try:
                winners = self._weighted_sample_a_res(candidates, quantity)
            finally:
                timer.cancel()

            results[name] = winners

            if not prize["allow_duplicate"]:
                winner_ids = {id(w) for w in winners}
                pool = [e for e in pool if id(e) not in winner_ids]

        return results

    @staticmethod
    def _weight(employee, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _weighted_sample_a_res(self, candidates, k: int) -> list:
        """A-Res: key_i = u_i ** (1 / w_i); keep the k items with the largest keys.

        Computed in log space (log(u) / w) for numerical stability, which
        yields the same ordering.
        """
        keyed = []
        for employee, weight in candidates:
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]
