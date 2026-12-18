"""Weighted random sampling draws using the A-Res algorithm."""

import heapq
import math
import random
import threading
import time
from typing import Any, Dict, List, Optional, Set


class LotteryEngine:
    """Runs lottery draws without requiring user input."""

    SLOW_DRAW_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng: Optional[Any] = None) -> None:
        # When no rng is supplied, use the global random module so that
        # random.seed(...) and random-module patches take effect.
        # Any object with a random() method (e.g. random.Random) is accepted.
        self._rng = rng if rng is not None else random

    def get_weight(self, employee: dict, weight_rule: str) -> float:
        """Return the raw metric used as weight for an employee.

        Normalization (individual / total) does not change the A-Res ordering,
        so raw metrics are used directly.
        """
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def weighted_sample(self, candidates: List[dict], weight_rule: str, k: int) -> List[dict]:
        """Select k candidates without replacement using A-Res.

        Each item receives key = u^(1/w) with u ~ U(0,1); the k largest keys win.
        Computed in log space as log(u)/w for numerical stability.
        Candidates with non-positive weight can never be selected.
        """
        if k <= 0:
            return []
        keyed = []
        for employee in candidates:
            weight = self.get_weight(employee, weight_rule)
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    def _notify_slow(self) -> None:
        print("Drawing, please wait...")

    def _draw_one(
        self,
        employees: List[dict],
        prize: dict,
        banned_ids: Set[str],
        won_ids: Set[str],
    ) -> Optional[List[dict]]:
        """Draw a single prize. Returns None if not enough candidates."""
        allow_duplicate = prize["allow_duplicate"]
        pool = []
        for employee in employees:
            employee_id = employee["employee_id"]
            if employee_id in banned_ids:
                continue
            if not allow_duplicate and employee_id in won_ids:
                continue
            pool.append(employee)

        quantity = int(prize["quantity"])
        eligible = [e for e in pool if self.get_weight(e, prize["weight_rule"]) > 0]
        if len(eligible) < quantity:
            print(
                f"Not enough candidates for '{prize['name']}': need {quantity}, "
                f"available {len(eligible)}. The draw for this prize is terminated."
            )
            return None
        return self.weighted_sample(eligible, prize["weight_rule"], quantity)

    def execute_lottery(self, employees: List[dict], prizes: List[dict]) -> Dict[str, List[dict]]:
        """Run the draw in prize order and return {prize name: [winners]}."""
        for prize in prizes:
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for '{prize['name']}'.")
            if int(prize["quantity"]) <= 0:
                raise ValueError(f"Quantity must be positive for '{prize['name']}'.")

        results: Dict[str, List[dict]] = {}
        won_ids: Set[str] = set()     # employees who have won any prize so far
        banned_ids: Set[str] = set()  # winners of prizes that disallow repeats

        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            timer = threading.Timer(self.SLOW_DRAW_SECONDS, self._notify_slow)
            timer.daemon = True
            timer.start()
            try:
                winners = self._draw_one(employees, prize, banned_ids, won_ids)
            finally:
                timer.cancel()

            if winners is None:
                results[name] = []
                continue

            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])
                if not prize["allow_duplicate"]:
                    banned_ids.add(winner["employee_id"])
            print(f"{name} draw completed: {len(winners)} winner(s).")

        return results
