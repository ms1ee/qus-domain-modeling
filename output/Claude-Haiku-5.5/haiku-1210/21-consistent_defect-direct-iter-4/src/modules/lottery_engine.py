"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

from typing import Optional


PRIZE_ORDINALS = ["First", "Second", "Third", "Fourth", "Fifth"]
WAIT_THRESHOLD_SECONDS = 3.0


class LotteryEngine:
    """Executes the multi-prize draw without user input."""

    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng: Optional[random.Random] = None):
        self._rng = rng or random.Random()

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Draw all prizes in order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Winners remain in the candidate pool. A prize with allow_duplicate=False
        excludes employees who already won an earlier prize. If there are not
        enough eligible candidates for a prize, that prize's draw is terminated
        and it receives an empty list.

        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        for prize in prizes:
            self._validate_prize(prize)

        results: dict[str, list[dict]] = {}
        won_ids: set[str] = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            label = self._prize_label(prize["name"], index - 1)
            print(f"Drawing {label} ({index}/{total})...")

            timer = threading.Timer(WAIT_THRESHOLD_SECONDS, self._print_wait_message)
            timer.daemon = True
            timer.start()
            try:
                winners = self._draw_prize(employees, prize, won_ids)
            finally:
                timer.cancel()

            if winners is None:
                print(
                    f"Not enough eligible candidates for {label}. "
                    "The draw for this prize has been terminated."
                )
                results[prize["name"]] = []
                continue

            results[prize["name"]] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        return results

    def _draw_prize(self, employees: list[dict], prize: dict, won_ids: set) -> Optional[list[dict]]:
        quantity = int(prize["quantity"])
        rule = prize.get("weight_rule", "equal")
        allow_duplicate = bool(prize.get("allow_duplicate", True))

        candidates = []
        seen_ids = set()
        for employee in employees:
            emp_id = employee["employee_id"]
            if emp_id in seen_ids:
                continue
            seen_ids.add(emp_id)
            if not allow_duplicate and emp_id in won_ids:
                continue
            weight = self._weight(employee, rule)
            if weight <= 0:
                continue
            candidates.append((employee, weight))

        if len(candidates) < quantity:
            return None

        # A-Res: key = u^(1/w) with u ~ U(0,1]; take the k largest keys.
        # log is monotonic, so ordering by log(u)/w is equivalent and avoids underflow.
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)

        return [dict(employee) for _, employee in keyed[:quantity]]

    def _weight(self, employee: dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            # Inversely proportional to participation points (shifted by 1 to avoid division by zero).
            return 1.0 / (float(employee["score"]) + 1.0)
        if rule == "tenure":
            # Proportional to length of employment. Normalisation (value / total)
            # does not change A-Res ordering, so raw values are used.
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _validate_prize(self, prize: dict) -> None:
        if int(prize["quantity"]) <= 0:
            raise ValueError("Prize quantity must be a positive integer")
        if prize.get("weight_rule", "equal") not in self.WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {prize.get('weight_rule')}")

    @staticmethod
    def _prize_label(name: str, index: int) -> str:
        if index < len(PRIZE_ORDINALS):
            return f"{PRIZE_ORDINALS[index]} Prize"
        return f"Prize '{name}'"

    @staticmethod
    def _print_wait_message() -> None:
        print("Drawing, please wait...")
