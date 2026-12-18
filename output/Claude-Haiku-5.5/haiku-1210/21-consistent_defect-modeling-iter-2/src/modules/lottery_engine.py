"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize lottery draws without any user interaction.

    Employee dict keys: "name", "employee_id", "score", "tenure".
    Prize dict keys: "name", "quantity", "weight_rule", "allow_duplicate".

    Repeat-win semantics:
      * Winners are never removed from the candidate pool, so they remain
        available for subsequent prizes.
      * A prize with allow_duplicate=False excludes employees who have already
        won any earlier prize in this draw. A prize with allow_duplicate=True
        places no such restriction on its candidates.
    """

    ALGORITHM = "A-Res (Efraimidis-Spirakis weighted random sampling)"
    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Run the draw for all prizes in the given order.

        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self.started_at = datetime.now()
        results = {}
        won_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_prize(employees, prize, won_ids)
            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        self.completed_at = datetime.now()
        return results

    def _draw_prize(self, employees, prize, won_ids):
        quantity = int(prize["quantity"])
        rule = prize["weight_rule"]
        if rule not in self.WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {rule}")

        allow_duplicate = bool(prize.get("allow_duplicate", False))
        if allow_duplicate:
            candidates = list(employees)
        else:
            candidates = [e for e in employees if e["employee_id"] not in won_ids]

        if len(candidates) < quantity:
            print(
                f"Not enough candidates for {prize['name']}: "
                f"need {quantity}, available {len(candidates)}. "
                f"The draw for this prize has been terminated."
            )
            return []

        weights = self._compute_weights(candidates, rule)

        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()
        return selected

    def _compute_weights(self, candidates, rule):
        """Return normalized weights (individual metric / total metric)."""
        count = len(candidates)
        if rule == "equal":
            metrics = [1.0] * count
        elif rule == "score":
            # Probability inversely proportional to participation points.
            metrics = [1.0 / max(float(e["score"]), 1.0) for e in candidates]
        else:
            # Probability proportional to length of employment.
            metrics = [max(float(e["tenure"]), 0.0) for e in candidates]
            if sum(metrics) <= 0:
                metrics = [1.0] * count
        total = sum(metrics)
        return [m / total for m in metrics]

    def _a_res_sample(self, candidates, weights, k):
        """A-Res: key = u^(1/w) with u ~ U(0,1]; keep the k largest keys.

        Computed in log space (log(u)/w) to avoid numerical underflow.
        """
        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                key = -math.inf
            else:
                u = 1.0 - random.random()  # in (0, 1]
                key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:k]]
