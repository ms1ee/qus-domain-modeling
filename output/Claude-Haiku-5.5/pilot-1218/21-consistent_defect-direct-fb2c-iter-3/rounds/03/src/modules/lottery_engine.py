"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    MIN_WEIGHT = 1e-9
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # When no generator is supplied, use the module-level random functions
        # so that random.seed() and random-module patching are respected.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """Draw all prizes in order.

        Winners stay in the candidate pool. A prize with allow_duplicate=False
        excludes employees who already won a prize earlier in this draw; a prize
        with allow_duplicate=True keeps the full pool. Within a single prize no
        employee can win twice.

        Returns a dict mapping prize name to the list of winning employees.
        If there are not enough candidates for a prize, that prize's draw is
        terminated, a prompt is printed, and its list is empty.
        """
        results = {}
        winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            if rule not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            print(f"Drawing {name} ({index}/{total})...")

            if prize.get("allow_duplicate", False):
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in winner_ids]

            if quantity <= 0 or len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw terminated for this prize."
                )
                results[name] = []
                continue

            weights = self._compute_weights(candidates, rule)
            winners = self._timed_draw(candidates, weights, quantity)
            results[name] = winners
            for winner in winners:
                winner_ids.add(winner["employee_id"])

        return results

    def _compute_weights(self, candidates: list, rule: str) -> list:
        """Compute normalized selection weights.

        equal:  every candidate has the same weight.
        score:  weight inversely proportional to participation points
                (points <= 0 are treated as 1 to keep the weight finite).
        tenure: weight = individual tenure / total tenure.
        """
        count = len(candidates)
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            raw = [1.0 / max(float(e["score"]), 1.0) for e in candidates]
        else:
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]

        total = sum(raw)
        if total <= 0:
            return [1.0 / count] * count
        return [max(value / total, self.MIN_WEIGHT) for value in raw]

    def _timed_draw(self, candidates: list, weights: list, quantity: int) -> list:
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates: list, weights: list, quantity: int) -> list:
        """A-Res: key_i = u_i^(1/w_i); keep the k items with the largest keys.

        Computed in log space for numerical stability: log(key) = log(u) / w.
        """
        keyed = []
        for idx, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, idx))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[idx] for _, idx in keyed[:quantity]]
