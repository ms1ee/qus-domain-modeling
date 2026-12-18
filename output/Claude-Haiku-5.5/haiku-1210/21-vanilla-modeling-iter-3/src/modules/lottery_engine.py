"""Lottery execution using weighted random sampling (A-Res)."""

import heapq
import math
import random
import threading
from typing import Any, Dict, List, Optional, Tuple

VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs weighted draws without user input.

    Weighting: "equal" gives every employee weight 1; "score" uses participation
    points; "tenure" uses length of employment in months. Employees with weight 0
    are never selected. Normalisation (metric / total) does not change the A-Res
    ordering, so raw metric values are used as weights.

    Repeated wins: a prize with allow_duplicate=False excludes everyone who has
    already won any earlier prize. A prize with allow_duplicate=True may be won by
    anyone, including earlier winners.
    """

    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self, random_source: Optional[random.Random] = None) -> None:
        self._rng = random_source if random_source is not None else random.Random()

    def execute_lottery(
        self,
        employees: List[Dict[str, Any]],
        prizes: List[Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Run the draw for each prize in order and return prize name -> winners."""
        names = [prize.get("name") for prize in prizes]
        if len(set(names)) != len(names):
            raise ValueError("Prize names must be unique.")

        results: Dict[str, List[Dict[str, Any]]] = {}
        already_won = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            self._validate_prize(prize)
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            candidates = [
                e for e in employees
                if prize["allow_duplicate"] or id(e) not in already_won
            ]
            winners = self._draw(candidates, prize)
            results[name] = winners
            for winner in winners:
                already_won.add(id(winner))

        return results

    def compute_weight(self, employee: Dict[str, Any], weight_rule: str) -> float:
        """Return the raw weight of an employee under a weighting rule."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _validate_prize(self, prize: Dict[str, Any]) -> None:
        for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
            if key not in prize:
                raise ValueError(f"Prize is missing key '{key}'.")
        quantity = prize["quantity"]
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if prize["weight_rule"] not in VALID_WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")
        if not isinstance(prize["allow_duplicate"], bool):
            raise ValueError("allow_duplicate must be a boolean.")

    def _draw(self, candidates: List[Dict[str, Any]], prize: Dict[str, Any]) -> List[Dict[str, Any]]:
        quantity = prize["quantity"]
        weighted: List[Tuple[Dict[str, Any], float]] = []
        for employee in candidates:
            weight = self.compute_weight(employee, prize["weight_rule"])
            if weight > 0:
                weighted.append((employee, weight))

        if len(weighted) < quantity:
            print(
                f"Not enough candidates for '{prize['name']}': {quantity} needed, "
                f"{len(weighted)} available. The draw for this prize is terminated."
            )
            return []

        notice = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        notice.daemon = True
        notice.start()
        try:
            return self.a_res_sample(weighted, quantity)
        finally:
            notice.cancel()

    def a_res_sample(
        self,
        weighted: List[Tuple[Dict[str, Any], float]],
        k: int,
    ) -> List[Dict[str, Any]]:
        """A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        Computed as log(u_i) / w_i, which orders keys identically and avoids underflow.
        """
        keyed: List[Tuple[float, Dict[str, Any]]] = []
        for employee, weight in weighted:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]
