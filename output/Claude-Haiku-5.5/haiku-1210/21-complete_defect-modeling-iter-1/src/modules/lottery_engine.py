"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    LONG_DRAW_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict-like mapping {prize name: [winning employee dicts]}.
        """
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            name = prize["name"]
            quantity = prize["quantity"]

            print(f"Drawing {name} ({index}/{total})...")

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(candidates)} available. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._timed_draw(candidates, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    def _validate_prize(self, prize):
        if not prize.get("name"):
            raise ValueError("Prize name is required.")
        quantity = prize.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if prize.get("weight_rule") not in self.WEIGHT_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(prize.get("allow_duplicate"), bool):
            raise ValueError("allow_duplicate must be a boolean.")

    def _timed_draw(self, candidates, prize):
        timer = threading.Timer(
            self.LONG_DRAW_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, prize["quantity"], prize["weight_rule"])
        finally:
            timer.cancel()

    def _weight(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, candidates, quantity, weight_rule):
        """A-Res weighted random sampling without replacement.

        Each item gets key = u ** (1 / w) with u ~ U(0, 1]; the k items with the largest
        keys are selected. Computed in log space as log(u) / w for numerical stability.
        Items with zero weight are only selected after all positive-weight items.
        """
        weights = [self._weight(e, weight_rule) for e in candidates]
        if sum(weights) <= 0:
            print("Warning: total weight is zero; falling back to uniform weighting for this prize.")
            weights = [1.0] * len(candidates)

        positive = []
        zero_indices = []
        for index, weight in enumerate(weights):
            if weight > 0:
                u = 1.0 - self._rng.random()  # u in (0, 1]
                key = math.log(u) / weight
                positive.append((key, index))
            else:
                zero_indices.append(index)

        positive.sort(key=lambda item: item[0], reverse=True)
        selected_indices = [index for _, index in positive[:quantity]]

        if len(selected_indices) < quantity:
            self._rng.shuffle(zero_indices)
            needed = quantity - len(selected_indices)
            selected_indices.extend(zero_indices[:needed])

        return [candidates[index] for index in selected_indices]
