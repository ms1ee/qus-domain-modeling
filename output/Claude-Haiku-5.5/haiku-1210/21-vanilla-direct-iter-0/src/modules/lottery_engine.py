"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading
from typing import Dict, List, Optional, Tuple


class LotteryEngine:
    """Runs prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees: List[Dict], prizes: List[Dict]) -> Dict[str, List[Dict]]:
        """
        Draw prizes in order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule" ("equal"|"score"|"tenure"),
               "allow_duplicate" (bool).

        Returns a dict mapping prize name to the list of winning employees.
        """
        results: Dict[str, List[Dict]] = {}
        excluded = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            if quantity <= 0:
                raise ValueError(f"Prize '{name}' must have a positive quantity.")

            print(f"Drawing {name} ({position}/{total_prizes})...")
            candidates = [i for i in range(len(employees)) if i not in excluded]
            selected, eligible = self._timed_draw(employees, candidates, prize["weight_rule"], quantity)

            if selected is None:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {eligible}. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = [employees[i] for i in selected]
            if not prize.get("allow_duplicate", False):
                excluded.update(selected)

        return results

    def _timed_draw(
        self,
        employees: List[Dict],
        candidates: List[int],
        rule: str,
        quantity: int,
    ) -> Tuple[Optional[List[int]], int]:
        """Run one draw and show a waiting message if it takes longer than 3 seconds."""
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print(self.WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_select(employees, candidates, rule, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _weight(employee: Dict, rule: str) -> float:
        """
        Individual weight. Weights are proportional to the metric
        (weight = individual value / total value); normalization by the total
        does not change the A-Res ordering, so raw values are used.
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _a_res_select(
        self,
        employees: List[Dict],
        candidates: List[int],
        rule: str,
        quantity: int,
    ) -> Tuple[Optional[List[int]], int]:
        """
        Algorithm A-Res (Efraimidis & Spirakis): for each item compute
        key = u ** (1 / w) with u uniform in (0, 1]; keep the items with the
        largest keys. Computed in log form: log(key) = log(u) / w, which is
        numerically stable.
        """
        keyed: List[Tuple[float, int]] = []
        for index in candidates:
            weight = self._weight(employees[index], rule)
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # (0, 1]
            keyed.append((math.log(u) / weight, index))

        if len(keyed) < quantity:
            return None, len(keyed)

        keyed.sort(reverse=True)
        return [index for _, index in keyed[:quantity]], len(keyed)
