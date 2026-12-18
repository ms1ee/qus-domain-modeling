"""Weighted random sampling draw engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."
    # Positive floor used for employees whose metric is zero, so that they
    # remain selectable (with negligible probability) instead of being dropped.
    MIN_WEIGHT = 1e-9
    # Participation points below this value are treated as this value when
    # computing the inverse-points weight (avoids division by zero).
    MIN_SCORE_FOR_INVERSE = 0.5

    def __init__(self):
        self._rng = random.Random()
        self.warnings = []

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """
        employees: dicts with "name", "employee_id", "score", "tenure".
        prizes: dicts with "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict {prize name: [winning employee dicts]}.

        Winners remain in the master candidate pool. For a prize that does not
        allow repeated wins, employees who already won an earlier prize are
        excluded from its candidate pool.
        """
        self.warnings = []
        results = {}
        winner_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({position}/{total})...")

            candidates = [
                e for e in employees
                if prize["allow_duplicate"] or e["employee_id"] not in winner_ids
            ]

            if len(candidates) < quantity:
                message = (
                    f"Prize '{name}': not enough candidates ({len(candidates)} available, "
                    f"{quantity} required). Draw for this prize terminated."
                )
                print(message)
                self.warnings.append(message)
                results[name] = []
                continue

            weighted = [(e, self._weight(e, rule)) for e in candidates]
            winners = self._timed_draw(weighted, quantity)
            results[name] = winners
            winner_ids.update(w["employee_id"] for w in winners)

        return results

    def _timed_draw(self, weighted: list, quantity: int) -> list:
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS, lambda: print(self.WAIT_MESSAGE, flush=True)
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(weighted, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, weighted: list, quantity: int) -> list:
        """A-Res: key = u ** (1 / w) with u ~ U(0,1]; keep the k largest keys.
        Computed as log(u) / w, which preserves the same ordering."""
        keyed = []
        for employee, weight in weighted:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    def _weight(self, employee: dict, rule: str) -> float:
        """Individual (unnormalized) weight; normalization does not change A-Res selection.
        - equal: every employee weight 1.
        - score: inversely proportional to participation points, 1 / points
          (points below MIN_SCORE_FOR_INVERSE are treated as MIN_SCORE_FOR_INVERSE).
        - tenure: proportional to length of employment (months).
        Zero-valued tenure receives MIN_WEIGHT so the employee stays eligible."""
        if rule == "equal":
            return 1.0
        if rule == "score":
            points = max(float(employee["score"]), self.MIN_SCORE_FOR_INVERSE)
            return 1.0 / points
        if rule == "tenure":
            value = float(employee["tenure"])
            return value if value > 0 else self.MIN_WEIGHT
        raise ValueError(f"Unknown weight rule: {rule}")
