"""Weighted random sampling draw engine using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        pass

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns an ordered dict {prize name: [winner employee dicts]}.
        The winner dicts are the same objects as those in `employees`.
        A prize whose eligible pool (positive weight) is too small is terminated
        and receives an empty list. Winners stay in the employee pool; "allow_duplicate"
        controls whether a person who already won an earlier prize may be drawn again.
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
            weights = self._compute_weights(candidates, rule)
            eligible = [
                (candidate, weight)
                for candidate, weight in zip(candidates, weights)
                if weight > 0
            ]

            if len(eligible) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(eligible)} eligible. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._run_draw(eligible, quantity)
            results[name] = winners
            drawn_ids.update(w["employee_id"] for w in winners)

        print("Draw completed.")
        return results

    def _run_draw(self, eligible, quantity):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(eligible, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _weighted_sample(eligible, quantity):
        """A-Res: key = u^(1/w) (computed in log form), keep the top-k keys."""
        keyed = []
        for candidate, weight in eligible:
            u = 1.0 - random.random()  # uniform in (0, 1]
            key = math.log(u) / weight  # same ordering as u ** (1 / weight)
            keyed.append((key, candidate))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidate for _, candidate in keyed[:quantity]]

    @staticmethod
    def _compute_weights(candidates, rule):
        """Return normalized weights; zero means the candidate cannot be drawn."""
        count = len(candidates)
        if count == 0:
            return []
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            # Probability inversely proportional to participation points.
            # Non-positive points cannot be inverted, so they get no chance.
            raw = [1.0 / float(e["score"]) if e["score"] > 0 else 0.0 for e in candidates]
        else:
            # Probability proportional to length of employment: value / total value.
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]

        total = sum(raw)
        if total <= 0:
            return [0.0] * count
        return [value / total for value in raw]
