"""Weighted random sampling lottery engine based on A-Res."""

from __future__ import annotations

import heapq
import math
import random
import threading
from typing import Dict, List, Optional

VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Candidate pool rules for each prize (in draw order):
    - A prize with allow_duplicate=False excludes every employee who has already
      won an earlier prize (winners are removed from the pool).
    - A prize with allow_duplicate=True does not exclude earlier winners.
    Within a single prize an employee can win at most once.
    """

    WAIT_THRESHOLD_SECONDS = 3.0

    def execute_lottery(self, employees: List[Dict], prizes: List[Dict]) -> Dict[str, List[Dict]]:
        """Run the draw and return {prize name: [winning employees]} in prize order."""
        self._validate_prizes(prizes)
        results: Dict[str, List[Dict]] = {}
        winners_so_far = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            if prize["allow_duplicate"]:
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in winners_so_far]

            if len(pool) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(pool)}. Draw for this prize has been terminated."
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(pool, prize)
            if winners is None:
                print(
                    f"Not enough eligible candidates (positive weight) for {name}. "
                    "Draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                winners_so_far.update(w["employee_id"] for w in winners)

        return results

    # ----------------------------------------------------------------- helpers
    def _run_with_wait_notice(self, pool: List[Dict], prize: Dict) -> Optional[List[Dict]]:
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(pool, prize["quantity"], prize["weight_rule"])
        finally:
            timer.cancel()

    def _a_res_sample(self, pool: List[Dict], quantity: int, weight_rule: str) -> Optional[List[Dict]]:
        """A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) with u ~ U(0,1); the k items with the largest
        keys are selected. The logarithmic form ln(u)/w is used for numerical
        stability and yields the same ordering.
        """
        keyed = []
        for index, employee in enumerate(pool):
            weight = self._weight(employee, weight_rule)
            if weight <= 0:
                continue
            u = random.random()
            while u <= 0.0:
                u = random.random()
            keyed.append((math.log(u) / weight, index))

        if len(keyed) < quantity:
            return None

        top = heapq.nlargest(quantity, keyed)
        return [dict(pool[index]) for _, index in top]

    @staticmethod
    def _weight(employee: Dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    @staticmethod
    def _validate_prizes(prizes: List[Dict]) -> None:
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError("Prize names must be unique and non-empty.")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Invalid quantity for prize {name}.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be a boolean for prize {name}.")
