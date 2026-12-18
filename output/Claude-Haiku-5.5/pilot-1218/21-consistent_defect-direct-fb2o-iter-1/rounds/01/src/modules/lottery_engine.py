"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading
import time


class LotteryEngine:
    """Runs multi-prize lottery draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    SCORE_EPSILON = 1e-9

    def execute_lottery(self, employees, prizes):
        """Run the draw for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Winners remain in the candidate pool. If a prize does not allow duplicates,
        employees who already won any earlier prize are excluded from it.
        If not enough candidates remain for a prize, that prize's draw is terminated
        and it receives an empty list.

        Returns dict: prize name -> list of winning employee dicts.
        """
        results = {}
        total_prizes = len(prizes)
        won_ids = set()

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({index}/{total_prizes})...")

            if rule not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            if prize.get("allow_duplicate", False):
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in won_ids]

            if quantity <= 0 or len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw terminated for this prize."
                )
                results[name] = []
                continue

            weights = self._compute_weights(candidates, rule)

            timer = threading.Timer(
                self.WAIT_THRESHOLD_SECONDS,
                lambda: print("Drawing, please wait..."),
            )
            timer.daemon = True
            timer.start()
            try:
                winners = self._weighted_sample(candidates, weights, quantity)
            finally:
                timer.cancel()

            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        return results

    def _compute_weights(self, candidates, rule):
        """Compute normalized weights: individual metric / total metric."""
        n = len(candidates)
        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            # Inversely proportional to participation points.
            # A tiny epsilon keeps zero-point employees finite and well ordered.
            metrics = [1.0 / (float(e["score"]) + self.SCORE_EPSILON) for e in candidates]
        elif rule == "tenure":
            # Proportional to length of employment
            metrics = [max(float(e["tenure"]), 0.0) for e in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(metrics)
        if total <= 0:
            return [1.0 / n] * n
        return [m / total for m in metrics]

    def _weighted_sample(self, candidates, weights, k):
        """A-Res weighted random sampling without replacement.

        Each item gets key = u^(1/w) with u uniform in (0, 1].
        Computed in log space as log(u) / w for numerical stability.
        The k items with the largest keys are selected.
        """
        keyed = []
        for employee, weight in zip(candidates, weights):
            u = 1.0 - random.random()  # in (0, 1]
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = float("-inf")
            tie_breaker = random.random()
            keyed.append((key, tie_breaker, employee))

        keyed.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [dict(item[2]) for item in keyed[:k]]
