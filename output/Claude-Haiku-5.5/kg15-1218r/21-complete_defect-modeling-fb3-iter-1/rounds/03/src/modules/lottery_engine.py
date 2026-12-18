"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."
WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs the lottery without any user interaction."""

    def __init__(self):
        # Uses the module-level random functions so that random.seed() and
        # other standard random-module controls govern the draw.
        pass

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Draw all prizes in order.

        employees: dicts with keys "name", "employee_id", "score", "tenure".
        prizes: dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        results: dict[str, list[dict]] = {}
        won_ids: set[str] = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            if prize["allow_duplicate"]:
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in won_ids]

            timer = self._start_wait_notice()
            try:
                winners = self._weighted_sample(
                    candidates, prize["quantity"], prize["weight_rule"]
                )
            finally:
                timer.cancel()

            if winners is None:
                print(
                    f"Not enough eligible candidates for {name}; "
                    f"the draw for this prize has been terminated."
                )
                results[name] = []
                continue
            results[name] = winners
            won_ids.update(w["employee_id"] for w in winners)
        return results

    @staticmethod
    def _validate_prizes(prizes: list[dict]) -> None:
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Quantity of {name} must be a positive integer.")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for {name}.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of {name} must be boolean.")

    def _weighted_sample(self, candidates: list[dict], quantity: int,
                         weight_rule: str):
        """A-Res weighted sampling without replacement.

        Each candidate receives key = u^(1/w) with u ~ U(0,1]; the `quantity`
        candidates with the largest keys are selected. Computed in log space
        for numerical stability. Returns None if not enough eligible candidates.
        """
        keyed: list[tuple[float, dict]] = []
        for emp in candidates:
            weight = self._weight_of(emp, weight_rule)
            if weight <= 0:
                continue
            u = 1.0 - random.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))
        if len(keyed) < quantity:
            return None
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]

    @staticmethod
    def _weight_of(emp: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(emp["score"])
        if weight_rule == "tenure":
            return float(emp["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    @staticmethod
    def _start_wait_notice() -> threading.Timer:
        timer = threading.Timer(
            WAIT_NOTICE_SECONDS, lambda: print(WAIT_MESSAGE, flush=True)
        )
        timer.daemon = True
        timer.start()
        return timer
