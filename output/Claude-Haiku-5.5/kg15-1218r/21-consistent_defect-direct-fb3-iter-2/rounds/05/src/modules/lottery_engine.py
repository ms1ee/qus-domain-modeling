"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading
import time


class LotteryEngine:
    """Runs multi-prize lottery draws without requiring user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        pass

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        Returns a dict mapping prize name to the list of winning employee dicts.
        Winners remain in the candidate pool for subsequent prizes that allow
        repeated wins. A prize with allow_duplicate=False excludes every employee
        who has already won a prize. Within a single prize an employee can win at
        most once. If a prize lacks enough candidates, its draw is terminated and
        it gets no winners.
        """
        results = {}
        won_ids = set()
        total = len(prizes)

        for idx, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({idx}/{total})...")

            if allow_duplicate:
                pool = list(employees)
            else:
                pool = [emp for emp in employees if emp["employee_id"] not in won_ids]

            if quantity <= 0 or len(pool) < quantity:
                print(
                    f"Not enough candidates for prize '{name}' "
                    f"(needed {quantity}, available {len(pool)}). Draw terminated for this prize."
                )
                results[name] = []
                continue

            winners = self._draw(pool, quantity, rule)
            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        return results

    def _draw(self, pool, k, rule):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        start_mono = time.monotonic()
        start_wall = time.time()
        timer.start()
        try:
            weights = self._weights(pool, rule)
            keyed = []
            for emp, weight in zip(pool, weights):
                u = random.random()
                if u <= 0.0:
                    u = 1e-300
                if weight > 0:
                    # A-Res key u^(1/w), compared in log space as log(u)/w to avoid underflow.
                    # Since log(u) < 0 for u in (0, 1), every positive-weight key is negative.
                    key = math.log(u) / weight
                else:
                    # Zero-weight candidates must rank below every positive-weight candidate.
                    key = -math.inf
                keyed.append((key, emp))
            keyed.sort(key=lambda item: item[0], reverse=True)
            selected = [emp for _, emp in keyed[:k]]
        finally:
            timer.cancel()
        elapsed = max(time.monotonic() - start_mono, time.time() - start_wall)
        if elapsed > self.WAIT_THRESHOLD_SECONDS:
            print("Drawing, please wait...")
        return selected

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
