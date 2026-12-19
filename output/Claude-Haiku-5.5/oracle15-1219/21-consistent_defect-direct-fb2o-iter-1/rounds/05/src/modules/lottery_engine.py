"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user interaction."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # When no RNG is injected, use the module-level random functions so that random.seed() applies.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Duplicate policy:
          - allow_duplicate=False: employees who already won an earlier prize are excluded from this prize.
          - allow_duplicate=True: winners of earlier prizes remain in the candidate pool.
        Within a single prize, winners are sampled without replacement.
        If there are not enough candidates for a prize, that prize's draw is terminated
        (an empty list is stored for it) and a prompt is printed.

        Returns: dict mapping prize name -> list of winning employee dicts (in draw order).
        """
        results = {}
        won_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            allow_dup = bool(prize.get("allow_duplicate", False))
            pool = [e for e in employees if allow_dup or e["employee_id"] not in won_ids]
            quantity = int(prize["quantity"])
            if quantity <= 0:
                raise ValueError(f"Prize '{name}' quantity must be a positive integer.")

            winners, available = self._draw(pool, quantity, prize["weight_rule"])
            if winners is None:
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(needed {quantity}, available {available}). Draw for this prize terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            won_ids.update(e["employee_id"] for e in winners)

        return results

    # ----------------------------------------------------------------- helpers
    def _draw(self, pool, quantity, weight_rule):
        """Run A-Res sampling on the pool. Returns (winners, available) or (None, available)."""
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait)
        timer.daemon = True
        timer.start()
        try:
            available = len(pool)
            if available < quantity:
                return None, available

            weights = self._compute_weights(pool, weight_rule)
            keyed = []
            for employee, weight in zip(pool, weights):
                # u in (0, 1]; A-Res key = u^(1/w). Using logarithms: log(u) / w (monotone equivalent).
                u = 1.0 - self._rng.random()
                if weight > 0:
                    # Positive-weight candidates rank first, ordered by their A-Res key.
                    keyed.append(((1, math.log(u) / weight), employee))
                else:
                    # Zero-weight candidates have key 0 in A-Res (ranked last), but remain eligible
                    # when the pool has no more positive-weight candidates.
                    keyed.append(((0, u), employee))

            keyed.sort(key=lambda item: item[0], reverse=True)
            winners = [employee for _, employee in keyed[:quantity]]
            return winners, available
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait():
        print("Drawing, please wait...")

    def _compute_weights(self, pool, weight_rule):
        """Compute normalized individual weights: individual metric value / total metric value."""
        n = len(pool)
        if n == 0:
            return []

        if weight_rule == "equal":
            return [1.0 / n] * n

        if weight_rule == "score":
            # Probability inversely proportional to participation points: metric = 1 / points.
            scores = [e["score"] for e in pool]
            if all(s > 0 for s in scores):
                raw = [1.0 / s for s in scores]
            else:
                # Points are zero or negative, so the inverse is undefined.
                # Fall back to a shifted inverse that keeps all metrics positive and decreasing in points.
                min_score = min(scores)
                raw = [1.0 / (s - min_score + 1) for s in scores]
            total = sum(raw)
            return [r / total for r in raw]

        if weight_rule == "tenure":
            # Probability proportional to length of employment: metric = tenure.
            raw = [max(0, e["tenure"]) for e in pool]
            total = sum(raw)
            if total <= 0:
                return [1.0 / n] * n
            return [r / total for r in raw]

        raise ValueError(f"Unknown weight rule: {weight_rule}")
