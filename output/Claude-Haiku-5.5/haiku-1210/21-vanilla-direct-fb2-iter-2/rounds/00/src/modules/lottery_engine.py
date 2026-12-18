"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
VALID_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes prize draws without any user input."""

    def __init__(self, rng=None, wait_notice_seconds=WAIT_NOTICE_SECONDS):
        self._rng = rng if rng is not None else random.Random()
        self._wait_notice_seconds = wait_notice_seconds

    def execute_lottery(self, employees, prizes):
        """Run the draw for each prize in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns an ordered dict-like mapping {prize name: [winning employee dicts]}.
        If a prize cannot be filled, its draw is terminated, a prompt is shown,
        and its winner list is empty.
        """
        results = {}
        pool = list(employees)
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({position}/{total_prizes})...", flush=True)

            weights = self.compute_weights(pool, prize["weight_rule"])
            eligible_count = sum(1 for weight in weights if weight > 0)
            if quantity <= 0 or eligible_count < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {eligible_count} available. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            selected_indices = self._run_with_wait_notice(
                lambda: self.a_res_sample(weights, quantity)
            )
            winners = [pool[index] for index in selected_indices]
            results[name] = winners

            if not prize["allow_duplicate"]:
                chosen = set(selected_indices)
                pool = [employee for index, employee in enumerate(pool) if index not in chosen]

        return results

    def compute_weights(self, candidates, weight_rule):
        """Return normalized weights for candidates.

        equal: every candidate has weight 1 (uniform).
        score: weight = points / total points.
        tenure: weight = months / total months.
        If the total metric is zero, uniform weighting is used as a fallback.
        """
        if weight_rule not in VALID_RULES:
            raise ValueError(f"Invalid weight rule: {weight_rule}")
        if not candidates:
            return []

        if weight_rule == "equal":
            return [1.0] * len(candidates)

        metric_key = "score" if weight_rule == "score" else "tenure"
        metrics = [max(float(candidate[metric_key]), 0.0) for candidate in candidates]
        total = sum(metrics)
        if total <= 0:
            print(f"Note: all {metric_key} values are zero; falling back to uniform weighting.")
            return [1.0] * len(candidates)
        return [metric / total for metric in metrics]

    def a_res_sample(self, weights, k):
        """Select k distinct indices with the A-Res weighted sampling algorithm.

        For each item with weight w > 0, draw u ~ Uniform(0, 1] and compute the key
        u ** (1 / w). The k items with the largest keys are selected. The keys are
        compared in log form, log(u) / w, which gives the same ordering while
        avoiding numerical underflow.
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # u in (0, 1]
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:k]]

    def _run_with_wait_notice(self, action):
        """Run action and print a waiting message if it exceeds the threshold."""
        timer = threading.Timer(
            self._wait_notice_seconds,
            lambda: print(WAIT_MESSAGE, flush=True),
        )
        timer.daemon = True
        timer.start()
        try:
            return action()
        finally:
            timer.cancel()
