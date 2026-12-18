"""Lottery execution engine based on weighted random sampling (A-Res)."""

import math
import random
import threading

SLOW_DRAW_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Winning uses the A-Res algorithm: for each candidate with normalized
    weight w, a key k = u^(1/w) is computed with u uniform in (0, 1]; the
    candidates with the largest keys are selected. Keys are compared in log
    space (log(u) / w) for numerical stability.
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.warnings = []

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule,
                allow_duplicate.

        Returns a dict mapping prize name to the list of winner dicts.
        Winners stay in the candidate pool for subsequent prizes. Prizes
        without repeat permission exclude anyone who already won a prize.
        """
        self.warnings = []
        results = {}
        winner_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._run_with_slow_notice(employees, prize, winner_ids)
            results[name] = winners
            for winner in winners:
                winner_ids.add(winner["employee_id"])
        return results

    def compute_weights(self, employees, weight_rule):
        """Return normalized weights (summing to 1) for the given rule.

        equal:  every employee has the same weight.
        score:  weight proportional to 1 / (points + 1), i.e. inversely
                proportional to participation points (the +1 avoids division
                by zero for zero points).
        tenure: weight = tenure / total tenure (falls back to equal weights
                if the total tenure is zero).
        """
        count = len(employees)
        if count == 0:
            return []
        if weight_rule == "equal":
            raw = [1.0] * count
        elif weight_rule == "score":
            raw = [1.0 / (float(emp["score"]) + 1.0) for emp in employees]
        elif weight_rule == "tenure":
            raw = [float(emp["tenure"]) for emp in employees]
            if sum(raw) <= 0:
                raw = [1.0] * count
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        total = sum(raw)
        return [value / total for value in raw]

    def _run_with_slow_notice(self, employees, prize, winner_ids):
        """Run a single draw, showing a waiting message if it is slow."""
        timer = threading.Timer(
            SLOW_DRAW_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self._draw(employees, prize, winner_ids)
        finally:
            timer.cancel()

    def _draw(self, employees, prize, winner_ids):
        """Perform one weighted draw for a prize using A-Res."""
        name = prize["name"]
        quantity = int(prize["quantity"])
        if quantity <= 0:
            return []

        if prize["allow_duplicate"]:
            candidates = list(employees)
        else:
            candidates = [
                emp for emp in employees if emp["employee_id"] not in winner_ids
            ]

        weights = self.compute_weights(candidates, prize["weight_rule"])
        keyed = []
        for emp, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, emp))

        if len(keyed) < quantity:
            message = (
                f"Not enough candidates for '{name}': need {quantity}, "
                f"available {len(keyed)}. Draw for this prize terminated."
            )
            print(message)
            self.warnings.append(message)
            return []

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(emp) for _, emp in keyed[:quantity]]
