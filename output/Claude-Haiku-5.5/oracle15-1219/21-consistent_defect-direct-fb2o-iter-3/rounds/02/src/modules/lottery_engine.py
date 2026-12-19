"""Weighted lottery execution using the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    MIN_WEIGHT = 1e-12

    def __init__(self, rng=None, output_func=print, wait_threshold=None):
        # Default to the standard random module so that random.seed() and
        # random.random() patches control the draws.
        self._rng = rng if rng is not None else random
        self._print = output_func
        self._wait_threshold = (
            self.WAIT_THRESHOLD_SECONDS if wait_threshold is None else wait_threshold)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        Winners of earlier prizes stay in the candidate pool. A prize that does
        not allow duplicates excludes everyone who has already won a prize;
        a prize that allows duplicates draws from the full pool.
        Returns {prize name: [employee dicts]}.
        """
        results = {}
        won_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            self._print(f"Drawing {name} ({index}/{total})...")

            if prize.get("allow_duplicate"):
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in won_ids]

            if len(pool) < quantity:
                self._print(
                    f"Not enough candidates left for '{name}': need {quantity}, "
                    f"available {len(pool)}. Draw for this prize is terminated.")
                results[name] = []
                continue

            winners = self._run_single_draw(pool, prize)
            results[name] = winners
            won_ids.update(w["employee_id"] for w in winners)

        return results

    def compute_weights(self, pool, weight_rule):
        """Return normalized, strictly positive weights for the pool.

        equal:   every employee has the same weight.
        score:   weight is inversely proportional to participation points
                 (metric = 1 / points, weight = metric / total metric).
                 Points below 1 are clamped to 1 so the metric stays finite.
        tenure:  weight is proportional to length of employment
                 (individual value / total value).
        """
        n = len(pool)
        if weight_rule == "equal":
            raw = [1.0] * n
        elif weight_rule == "score":
            raw = [1.0 / max(float(e["score"]), 1.0) for e in pool]
        elif weight_rule == "tenure":
            raw = [float(max(e["tenure"], 0)) for e in pool]
            if sum(raw) <= 0:
                raw = [1.0] * n
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        total = sum(raw)
        return [max(w / total, self.MIN_WEIGHT) for w in raw]

    def weighted_sample_without_replacement(self, pool, weights, k):
        """A-Res: key = u^(1/w); keep the k largest keys (computed as log(u)/w)."""
        keyed = []
        for idx, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, idx))
        top = heapq.nlargest(k, keyed)
        return [dict(pool[idx]) for _, idx in top]

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _run_single_draw(self, pool, prize):
        timer = threading.Timer(
            self._wait_threshold,
            lambda: self._print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            weights = self.compute_weights(pool, prize["weight_rule"])
            winners = self.weighted_sample_without_replacement(
                pool, weights, int(prize["quantity"]))
        finally:
            timer.cancel()
        return winners
