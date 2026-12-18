"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import heapq
import math
import random
import threading


class LotteryEngine:
    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # None means use the global `random` module, so random.seed() applies.
        self._rng = rng

    def _random(self):
        source = self._rng if self._rng is not None else random
        return source.random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order and return {prize name: [winner records]}.

        Winners stay in the candidate pool. A prize with allow_duplicate=False
        excludes employees who already won an earlier prize; a prize with
        allow_duplicate=True accepts them as candidates.
        """
        self._validate_prizes(prizes)
        results = {}
        previous_winners = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...", flush=True)

            candidates = [
                e for e in employees
                if prize["allow_duplicate"] or e["employee_id"] not in previous_winners
            ]
            quantity = prize["quantity"]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            timer = self._start_wait_notice()
            try:
                winners = self._weighted_sample(candidates, quantity, prize["weight_rule"])
            finally:
                timer.cancel()

            results[name] = winners
            previous_winners.update(w["employee_id"] for w in winners)
            print(f"{name} draw completed.", flush=True)

        return results

    def _start_wait_notice(self):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait...", flush=True),
        )
        timer.daemon = True
        timer.start()
        return timer

    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")

    def _compute_weights(self, candidates, rule):
        n = len(candidates)
        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            # Probability inversely proportional to participation points.
            metrics = [1.0 / max(e["score"], 1) for e in candidates]
        else:  # tenure
            metrics = [float(max(e["tenure"], 0)) for e in candidates]
            if sum(metrics) <= 0:
                metrics = [1.0] * n
        total = sum(metrics)
        # weight = individual metric value / total metric value (floored to stay positive)
        return [max(m / total, 1e-12) for m in metrics]

    def _weighted_sample(self, candidates, k, rule):
        weights = self._compute_weights(candidates, rule)
        keyed = []
        for idx, weight in enumerate(weights):
            u = 1.0 - self._random()  # in (0, 1]
            # A-Res key u^(1/w); log is monotonic so ordering is preserved.
            key = math.log(u) / weight
            keyed.append((key, idx))
        top = heapq.nlargest(k, keyed)
        return [dict(candidates[idx]) for _, idx in top]
