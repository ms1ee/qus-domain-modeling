"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs the multi-prize draw without user input."""

    ALGORITHM_NAME = "A-Res"
    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, seed=None):
        # Use the global random module by default so random.seed() controls the draw.
        self._rng = random if seed is None else random.Random(seed)
        self.draw_time = None

    def execute_lottery(self, employees, prizes) -> dict:
        """
        Execute the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict mapping prize name to the list of winning employee dicts.

        Repeat rules:
        - A prize with allow_duplicate=False: nobody who already won any earlier prize can win it,
          and its winners are removed from the pool for all subsequent prizes.
        - A prize with allow_duplicate=True: only winners of earlier no-repeat prizes are excluded.
        """
        self._validate_inputs(employees, prizes)
        self.draw_time = datetime.now()

        total = len(prizes)
        won_ids = set()      # everyone who has won any earlier prize
        blocked_ids = set()  # winners of earlier prizes that disallow repeats
        results = {}

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            if prize["allow_duplicate"]:
                excluded_ids = set(blocked_ids)
            else:
                excluded_ids = set(won_ids)

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            winners = self._draw_prize(candidates, prize)

            if winners is None:
                print(
                    f"Not enough candidates for '{name}' "
                    f"(requested {prize['quantity']}). The draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])
                if not prize["allow_duplicate"]:
                    blocked_ids.add(winner["employee_id"])

        return results

    def compute_weights(self, candidates, weight_rule: str) -> list:
        """
        Individual weight = individual metric value / total metric value.
        'equal' gives every candidate the same weight.
        Falls back to uniform weights if the total metric value is zero.
        """
        n = len(candidates)
        if n == 0:
            return []
        if weight_rule == "equal":
            return [1.0 / n] * n

        metric = "score" if weight_rule == "score" else "tenure"
        values = [max(0.0, float(c[metric])) for c in candidates]
        total = sum(values)
        if total <= 0:
            print(f"Note: total {metric} is zero; falling back to uniform weighting.")
            return [1.0 / n] * n
        return [v / total for v in values]

    def _draw_prize(self, candidates, prize):
        """Return the selected winners, or None if the candidate pool is too small."""
        quantity = prize["quantity"]
        if len(candidates) < quantity:
            return None

        weights = self.compute_weights(candidates, prize["weight_rule"])
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(list(zip(candidates, weights)), quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, pool, k: int) -> list:
        """
        A-Res weighted sampling without replacement.
        Each item with positive weight gets key = u^(1/w) with u ~ U(0,1]; the items with the
        largest keys are selected. Computed in log space as log(u)/w (order-equivalent, no underflow).
        Items with zero weight can only be selected after all positive-weight items, in random order.
        """
        keyed = []
        zero_weight = []
        for candidate, weight in pool:
            if weight > 0:
                u = 1.0 - self._rng.random()  # in (0, 1]
                keyed.append((math.log(u) / weight, candidate))
            else:
                zero_weight.append(candidate)

        keyed.sort(key=lambda item: item[0], reverse=True)
        selected = [candidate for _, candidate in keyed[:k]]

        if len(selected) < k:
            fallback = list(zero_weight)
            self._rng.shuffle(fallback)
            selected.extend(fallback[: k - len(selected)])
        return selected

    @staticmethod
    def _print_wait_notice() -> None:
        print("Drawing, please wait...")

    def _validate_inputs(self, employees, prizes) -> None:
        if not employees:
            raise ValueError("No employees available for the draw.")
        required = ("name", "employee_id", "score", "tenure")
        for emp in employees:
            if any(key not in emp for key in required):
                raise ValueError("Employee record is missing required keys.")
        if not prizes:
            raise ValueError("At least one prize is required.")

        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError(f"Invalid or duplicate prize name: {name!r}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{name}' must have a positive integer quantity.")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"Prize '{name}' must specify allow_duplicate as a boolean.")
