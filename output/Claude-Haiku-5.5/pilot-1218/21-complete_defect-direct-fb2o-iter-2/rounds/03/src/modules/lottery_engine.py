"""Lottery execution using weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs weighted draws without any user input."""

    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns {prize name: list of winning employee dicts}, in prize order.
        A prize whose candidate pool is too small is drawn partially and a
        prompt is printed; the remaining prizes are still drawn.
        """
        self._validate(prizes)

        results = {}
        locked_ids = set()  # winners of prizes that forbid repeats
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = [emp for emp in employees if emp["employee_id"] not in locked_ids]
            winners = self._draw_with_timer(candidates, quantity, prize["weight_rule"])

            if len(winners) < quantity:
                print(
                    f"Not enough candidates for {name}: requested {quantity}, "
                    f"available {len(winners)}. Draw terminated for this prize."
                )

            if not prize["allow_duplicate"]:
                for winner in winners:
                    locked_ids.add(winner["employee_id"])

            results[name] = winners

        print("Lottery finished.")
        return results

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _draw_with_timer(self, candidates, quantity, rule):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, quantity, rule)
        finally:
            timer.cancel()

    def _metric_values(self, candidates, rule):
        if rule == "score":
            return [float(emp["score"]) for emp in candidates]
        if rule == "tenure":
            return [float(emp["tenure"]) for emp in candidates]
        return [1.0] * len(candidates)

    def _weights(self, candidates, rule):
        """Individual weight = individual metric / total metric."""
        values = self._metric_values(candidates, rule)
        total = sum(values)
        if rule == "equal" or total <= 0:
            if rule != "equal":
                print("Warning: total metric is zero, falling back to uniform weights.")
            return [1.0 / len(candidates)] * len(candidates) if candidates else []
        return [value / total for value in values]

    def _weighted_sample(self, candidates, quantity, rule):
        """Efraimidis-Spirakis A-Res: key = u^(1/w), keep the top-k keys.

        Computed in the log domain as ln(u) / w to avoid numerical underflow.
        Candidates with zero weight can never be selected.
        """
        if not candidates or quantity <= 0:
            return []

        weights = self._weights(candidates, rule)
        keyed = []
        for emp, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _validate(self, prizes):
        if not prizes:
            raise ValueError("No prizes configured.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name must not be empty.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {name}")
            if prize.get("weight_rule") not in self.WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize: {name}")
