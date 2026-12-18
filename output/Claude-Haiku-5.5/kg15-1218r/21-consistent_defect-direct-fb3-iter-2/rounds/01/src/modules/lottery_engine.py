"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize lottery draws without requiring user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        Returns a dict mapping prize name to the list of winning employee dicts.
        Winners always remain in the candidate pool for subsequent prizes.
        Within a single prize an employee can win at most once.
        If a prize lacks enough candidates, its draw is terminated and it gets no winners.
        """
        results = {}
        total = len(prizes)

        for idx, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]

            print(f"Drawing {name} ({idx}/{total})...")

            pool = list(employees)

            if quantity <= 0 or len(pool) < quantity:
                print(
                    f"Not enough candidates for prize '{name}' "
                    f"(needed {quantity}, available {len(pool)}). Draw terminated for this prize."
                )
                results[name] = []
                continue

            results[name] = self._draw(pool, quantity, rule)

        return results

    def _draw(self, pool, k, rule):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            weights = self._weights(pool, rule)
            keyed = []
            for emp, weight in zip(pool, weights):
                u = self._rng.random()
                if u <= 0.0:
                    u = 1e-300
                if weight > 0:
                    # A-Res key u^(1/w), compared in log space as log(u)/w to avoid underflow.
                    key = math.log(u) / weight
                else:
                    key = -math.inf
                keyed.append((key, emp))
            keyed.sort(key=lambda item: item[0], reverse=True)
            return [emp for _, emp in keyed[:k]]
        finally:
            timer.cancel()

    def _weights(self, pool, rule):
        """Return normalized weights (sum to 1) for the pool under the given rule."""
        n = len(pool)
        if rule == "score":
            # Inversely proportional to participation points; 1/max(score, 1)
            # equals 1/score for every positive integer score.
            raw = [1.0 / max(float(emp["score"]), 1.0) for emp in pool]
        elif rule == "tenure":
            raw = [max(float(emp["tenure"]), 0.0) for emp in pool]
            if sum(raw) <= 0:
                raw = [1.0] * n
        else:
            raw = [1.0] * n

        total = sum(raw)
        if total <= 0:
            return [1.0 / n] * n
        return [value / total for value in raw]
