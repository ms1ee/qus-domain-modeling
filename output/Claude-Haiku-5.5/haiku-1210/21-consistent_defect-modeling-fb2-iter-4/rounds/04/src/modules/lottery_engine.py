"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    MIN_WEIGHT = 1e-9

    def __init__(self):
        pass

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns an ordered dict {prize name: [winner employee dicts]}.
        Winner dicts are the same objects as those in `employees`.
        A prize with too few candidates is terminated and receives an empty list.
        Winners stay in the employee pool; "allow_duplicate" controls whether a person
        who already won an earlier prize may be drawn again.
        """
        results = {}
        drawn_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            if rule not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")
            if quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [
                e for e in employees
                if allow_duplicate or e["employee_id"] not in drawn_ids
            ]

            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(candidates)} available. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            weights = self._compute_weights(candidates, rule)
            winners = self._run_draw(candidates, weights, quantity)
            results[name] = winners
            drawn_ids.update(w["employee_id"] for w in winners)

        print("Draw completed.")
        return results

    def _run_draw(self, candidates, weights, quantity):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _weighted_sample(candidates, weights, quantity):
        """A-Res: key = u^(1/w), evaluated as log(u)/w to avoid underflow; keep top-k."""
        keyed = []
        for index, weight in enumerate(weights):
            u = 1.0 - random.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:quantity]]

    @classmethod
    def _compute_weights(cls, candidates, rule):
        """Normalized strictly positive weights for the candidates."""
        count = len(candidates)
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            # Inversely proportional to participation points (points below 1 treated as 1).
            raw = [1.0 / max(float(e["score"]), 1.0) for e in candidates]
        else:
            # Proportional to length of employment; zero tenure keeps a tiny weight.
            raw = [max(float(e["tenure"]), cls.MIN_WEIGHT) for e in candidates]
        total = sum(raw)
        return [value / total for value in raw]
