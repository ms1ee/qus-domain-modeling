"""Lottery execution using weighted random sampling (A-Res algorithm)."""
from __future__ import annotations

import heapq
import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs the draw in prize order without any user interaction."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Draw every prize in order.

        employee: {"name", "employee_id", "score", "tenure"}
        prize: {"name", "quantity", "weight_rule", "allow_duplicate"}
        Returns {prize name: [winning employee dicts]} in prize order.
        """
        self._validate_inputs(employees, prizes)
        results: dict[str, list[dict]] = {}
        pool = list(employees)
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = []
            for emp in pool:
                weight = self._weight(emp, prize["weight_rule"])
                if weight > 0:
                    candidates.append((emp, weight))

            if len(candidates) < quantity:
                print(
                    f"Draw for {name} terminated: {len(candidates)} eligible candidate(s) left, "
                    f"{quantity} required."
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(self.weighted_sample, candidates, quantity)
            results[name] = winners
            print(f"{name} draw completed: {len(winners)} winner(s).")

            if not prize["allow_duplicate"]:
                won_ids = {emp["employee_id"] for emp in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in won_ids]

        return results

    def weighted_sample(self, candidates: list[tuple[dict, float]], k: int) -> list[dict]:
        """A-Res: key = u^(1/w) with u ~ U(0,1]; keep the k largest keys.

        Computed in log space (log(u)/w) for numerical stability; the ordering is identical.
        Normalised weights (individual / total) give the same ranking, so raw weights are used.
        """
        keyed = []
        for emp, weight in candidates:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, emp))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [emp for _, emp in top]

    def _weight(self, emp: dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(emp["score"])
        return float(emp["tenure"])

    def _run_with_wait_notice(self, func, *args):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    def _validate_inputs(self, employees: list[dict], prizes: list[dict]) -> None:
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"Employee record missing key: {key}")
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize configuration missing key: {key}")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
