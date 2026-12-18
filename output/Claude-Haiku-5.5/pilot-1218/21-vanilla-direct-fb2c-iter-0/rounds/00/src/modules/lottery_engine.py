"""Weighted random lottery execution using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns a dict mapping prize name to the list of winning employees.
        A prize without enough eligible candidates maps to an empty list.
        """
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...", flush=True)

            winners = self._draw_prize(pool, prize)
            if winners is None:
                print(
                    f"Not enough eligible candidates left for {name}. "
                    f"The draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                winner_ids = {id(winner) for winner in winners}
                pool = [emp for emp in pool if id(emp) not in winner_ids]

        return results

    def _draw_prize(self, pool, prize):
        """Return the winners for one prize, or None if the draw cannot be completed."""
        quantity = int(prize["quantity"])
        rule = prize["weight_rule"]

        candidates = []
        for emp in pool:
            weight = self._weight(emp, rule)
            if weight > 0:
                candidates.append((emp, weight))

        if quantity <= 0 or len(candidates) < quantity:
            return None

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, k):
        """A-Res weighted sampling without replacement.

        Each item gets key = u ** (1 / w) with u ~ U(0, 1); the k items with the
        largest keys are selected. The logarithmic form log(u) / w is used for
        numerical stability, which preserves the same ordering.
        Selection probabilities are proportional to the weights, i.e. each
        individual weight divided by the total weight.
        """
        keyed = []
        for emp, weight in candidates:
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, emp))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:k]]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _notify_wait(self):
        print(self.WAIT_MESSAGE, flush=True)
