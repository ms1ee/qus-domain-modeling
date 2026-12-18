"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict mapping prize name -> list of winning employee dicts.
        A prize whose candidate pool is too small is drawn as an empty list.
        """
        results = {}
        all_winners = set()   # employee IDs who have won any earlier prize
        locked = set()        # employee IDs who won a no-repeat prize
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({index}/{total})...")

            # Non-repeat prize: everyone who already won is removed from the pool.
            # Repeat-allowed prize: only people locked by earlier no-repeat prizes are removed.
            excluded = locked if allow_duplicate else all_winners
            candidates = [e for e in employees if e["employee_id"] not in excluded]
            weighted = []
            for employee in candidates:
                weight = self._weight(employees, employee, rule)
                if weight > 0:
                    weighted.append((employee, weight))

            if quantity <= 0 or len(weighted) < quantity:
                print(
                    f"Not enough candidates for '{name}': need {quantity}, "
                    f"available {len(weighted)}. Draw terminated for this prize."
                )
                results[name] = []
                continue

            winners = self._weighted_sample(weighted, quantity)
            results[name] = winners
            for winner in winners:
                all_winners.add(winner["employee_id"])
                if not allow_duplicate:
                    locked.add(winner["employee_id"])

        return results

    def _weight(self, employees, employee, rule):
        """Normalized weight: individual metric value / total metric value."""
        if rule == "equal":
            metric_values = [1.0 for _ in employees]
            value = 1.0
        elif rule == "score":
            metric_values = [float(e["score"]) for e in employees]
            value = float(employee["score"])
        elif rule == "tenure":
            metric_values = [float(e["tenure"]) for e in employees]
            value = float(employee["tenure"])
        else:
            raise ValueError(f"Unknown weight rule: {rule}")
        total = sum(metric_values)
        if total <= 0:
            return 0.0
        return value / total

    def _weighted_sample(self, weighted, k):
        """A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) with u ~ U(0,1]; the k largest keys win.
        Computed in log space as ln(u)/w for numerical stability.
        """
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print(self.WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee, weight in weighted:
                u = 1.0 - self._rng.random()  # in (0, 1]
                key = math.log(u) / weight
                keyed.append((key, employee))
            top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        finally:
            timer.cancel()
        return [employee for _, employee in top]
