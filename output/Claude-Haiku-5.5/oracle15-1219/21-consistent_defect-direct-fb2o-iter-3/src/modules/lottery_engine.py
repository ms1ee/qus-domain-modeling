"""Weighted lottery execution using the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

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
        """Return weights following the PRD formula: individual metric / total metric.

        equal:   every employee has the same weight (1 / n).
        score:   metric = 1 / points (points <= 0 use metric 1 to stay finite).
        tenure:  metric = tenure months. If every tenure is 0, falls back to equal weights.
        Zero-weight employees receive exactly 0.0.
        """
        n = len(pool)
        if weight_rule == "equal":
            metrics = [1.0] * n
        elif weight_rule == "score":
            metrics = [1.0 / max(float(e["score"]), 1.0) for e in pool]
        elif weight_rule == "tenure":
            metrics = [float(max(e["tenure"], 0)) for e in pool]
            if sum(metrics) <= 0:
                metrics = [1.0] * n
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        total = sum(metrics)
        return [m / total for m in metrics]

    def weighted_sample_without_replacement(self, pool, weights, k):
        """A-Res: key = u^(1/w); keep the k largest keys.

        Computed as log(u) / w, which preserves the ordering of u^(1/w).
        Zero-weight items get key -inf, so they are chosen only when needed.
        """
        keyed = []
        for idx, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = -math.inf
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
