"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict mapping prize name -> list of winner dicts.
        """
        results = {}
        drawn_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({index}/{total})...")

            pool = self.build_candidate_pool(employees, prize, drawn_ids)
            weights = self.compute_weights(pool, rule)
            eligible = [(emp, w) for emp, w in zip(pool, weights) if w > 0]

            if len(eligible) < quantity:
                print(
                    f"Not enough candidates for '{name}': {len(eligible)} eligible, "
                    f"{quantity} required. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(self.weighted_sample, eligible, quantity)
            results[name] = winners
            for winner in winners:
                drawn_ids.add(winner["employee_id"])
            print(f"'{name}' draw completed: {len(winners)} winner(s).")
        return results

    def build_candidate_pool(self, employees, prize, drawn_ids):
        """Employees eligible for this prize.

        If repeated wins are not allowed, anyone who has already won a prize
        is removed from the pool.
        """
        if bool(prize.get("allow_duplicate", False)):
            return list(employees)
        return [e for e in employees if e["employee_id"] not in drawn_ids]

    def compute_weights(self, pool, rule):
        """Normalized weights: uniform 1/N, or metric / total metric."""
        n = len(pool)
        if n == 0:
            return []
        if rule == "equal":
            return [1.0 / n] * n
        if rule not in ("score", "tenure"):
            raise ValueError(f"Unknown weight rule: {rule}")
        values = [float(e[rule]) for e in pool]
        total = sum(values)
        if total <= 0:
            return [0.0] * n
        return [v / total for v in values]

    def weighted_sample(self, eligible, k):
        """A-Res weighted sampling without replacement.

        Each item receives key u^(1/w) with u ~ U(0, 1]; the k largest keys are
        selected. The natural logarithm is used for numerical stability, which
        preserves the ordering of the keys.
        """
        keyed = []
        for index, (_, weight) in enumerate(eligible):
            u = 1.0 - self._rng.random()  # (0, 1]
            keyed.append((math.log(u) / weight, index))
        top = heapq.nlargest(k, keyed)
        return [eligible[index][0] for _, index in top]

    def _run_with_wait_notice(self, func, *args):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()
