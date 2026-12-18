"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._random = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns an ordered dict {prize name: [winner employee dicts]}.
        A prize whose candidate pool is too small is terminated and receives an empty list.
        Winners stay in the employee pool; "allow_duplicate" controls whether a person who
        already won an earlier prize may be drawn again.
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

            winners = self._run_draw(candidates, quantity, rule)
            if winners is None:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(candidates)} available. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            drawn_ids.update(w["employee_id"] for w in winners)

        print("Draw completed.")
        return results

    def _run_draw(self, candidates, quantity, rule):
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

    def _weighted_sample(self, candidates, quantity, rule):
        """A-Res: key = u^(1/w) (computed in log form), keep the top-k keys.

        Returns None when fewer than `quantity` candidates have a positive weight.
        """
        weights = self._compute_weights(candidates, rule)
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = 1.0 - self._random.random()  # uniform in (0, 1]
            key = math.log(u) / weight       # equivalent ordering to u ** (1 / weight)
            keyed.append((key, index))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(candidates[index]) for _, index in keyed[:quantity]]

    @staticmethod
    def _compute_weights(candidates, rule):
        count = len(candidates)
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            # Probability inversely proportional to participation points.
            # Negative points are clamped to 0 so the denominator stays positive.
            raw = [1.0 / (max(e["score"], 0) + 1) for e in candidates]
        else:
            # Probability proportional to length of employment.
            raw = [float(max(e["tenure"], 0)) for e in candidates]

        total = sum(raw)
        if total <= 0:
            # All metric values are zero: fall back to uniform weighting.
            return [1.0] * count
        return [value / total for value in raw]
