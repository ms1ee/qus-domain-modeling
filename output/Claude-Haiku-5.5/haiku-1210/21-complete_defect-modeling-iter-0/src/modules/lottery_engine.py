"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without any user input."""

    WAIT_NOTICE_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self) -> None:
        self._rng = random.Random()

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Draw prizes in order.

        employees: dicts with keys "name", "employee_id", "score", "tenure".
        prizes: dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns an ordered dict mapping prize name to the list of winning employees.
        """
        self._validate_prizes(prizes)
        results: dict[str, list[dict]] = {}
        pool = list(employees)
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            winners = self._draw_prize(pool, prize)
            if winners is None:
                print(f"Not enough candidates left for {name}. Draw terminated for this prize.")
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        return results

    def compute_weights(self, pool: list[dict], weight_rule: str) -> list[float]:
        """Return normalized weights: individual metric value / total metric value."""
        raw = [self._raw_weight(employee, weight_rule) for employee in pool]
        total = sum(raw)
        if total <= 0:
            return [0.0] * len(pool)
        return [value / total for value in raw]

    def _draw_prize(self, pool: list[dict], prize: dict) -> list[dict] | None:
        quantity = prize["quantity"]
        weights = self.compute_weights(pool, prize["weight_rule"])
        candidates = [(employee, weight) for employee, weight in zip(pool, weights) if weight > 0]
        if len(candidates) < quantity:
            return None

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            # A-Res: key = u^(1/w) with u ~ U(0,1]; select the k largest keys.
            # Taking the logarithm preserves the ordering: key = ln(u) / w.
            keyed = []
            for index, (_, weight) in enumerate(candidates):
                u = 1.0 - self._rng.random()
                keyed.append((math.log(u) / weight, index))
            keyed.sort(reverse=True)
            selected = [candidates[index][0] for _, index in keyed[:quantity]]
        finally:
            timer.cancel()
        return selected

    @staticmethod
    def _print_wait_notice() -> None:
        print("Drawing, please wait...")

    def _raw_weight(self, employee: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _validate_prizes(self, prizes: list[dict]) -> None:
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError("Prize names must be unique and non-empty.")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError("allow_duplicate must be a boolean.")
