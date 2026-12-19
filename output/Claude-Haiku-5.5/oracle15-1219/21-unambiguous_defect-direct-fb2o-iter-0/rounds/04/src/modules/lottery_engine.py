"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

WAIT_THRESHOLD_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes multi-prize draws without requiring user input."""

    def __init__(self, rng=None, wait_threshold=WAIT_THRESHOLD_SECONDS):
        self._rng = rng or random.Random()
        self.wait_threshold = wait_threshold

    def execute_lottery(self, employees, prizes):
        """
        Run the draw in prize order.

        Returns a dict mapping prize name -> list of winner employee dicts.
        A prize whose candidate pool is too small is terminated and maps to [].
        Winners of a prize with allow_duplicate == False are removed from the
        candidate pool for all subsequent prizes.
        """
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({index}/{total})...")

            if quantity <= 0:
                print(f"  Prize '{name}' has no items to draw.")
                results[name] = []
                continue

            candidates = [
                employee for employee in employees
                if str(employee["employee_id"]) not in excluded_ids
            ]
            if len(candidates) < quantity:
                print(
                    f"  Warning: only {len(candidates)} candidate(s) remain for '{name}' "
                    f"(needed {quantity}). The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._draw(candidates, quantity, prize["weight_rule"])
            results[name] = winners
            names = ", ".join(f"{w['name']} ({w['employee_id']})" for w in winners)
            print(f"  Winners of {name}: {names}")

            if not prize.get("allow_duplicate", False):
                excluded_ids.update(str(w["employee_id"]) for w in winners)

        return results

    def _draw(self, candidates, quantity, weight_rule):
        """A-Res: key = u^(1/w); select the `quantity` largest keys (computed in log space)."""
        timer = threading.Timer(self.wait_threshold, lambda: print(WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee in candidates:
                weight = self._weight(employee, weight_rule)
                u = 1.0 - self._rng.random()  # uniform in (0, 1]
                if weight > 0:
                    key = math.log(u) / weight
                else:
                    key = -math.inf
                keyed.append((key, employee))
            keyed.sort(key=lambda item: item[0], reverse=True)
        finally:
            timer.cancel()
        return [employee for _, employee in keyed[:quantity]]

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return max(float(employee["score"]), 0.0)
        if weight_rule == "tenure":
            return max(float(employee["tenure"]), 0.0)
        raise ValueError(f"Unknown weight rule: {weight_rule}")
