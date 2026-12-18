"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw without user input (apart from progress messages)."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()
        self.incomplete_prizes = []

    def execute_lottery(self, employees, prizes):
        """Draw prizes in the given order.

        Returns a dict mapping prize name -> list of winning employee dicts.
        A prize whose candidate pool is too small is terminated and maps to [].
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        self.incomplete_prizes = []
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_one(pool, prize)
            if winners is None:
                self.incomplete_prizes.append(name)
                results[name] = []
                continue
            results[name] = winners
            print(f"{name}: {len(winners)} winner(s) drawn.")
            if not prize["allow_duplicate"]:
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in won_ids]
        return results

    # ----- internals -----------------------------------------------------
    def _draw_one(self, pool, prize):
        name = prize["name"]
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        candidates = [emp for emp in pool if self._weight(emp, rule) > 0]
        if len(candidates) < quantity:
            print(
                f"Not enough candidates for {name}: need {quantity}, "
                f"available {len(candidates)}. The draw for this prize is terminated."
            )
            return None

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, print, args=("Drawing, please wait...",))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity, rule)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, k, rule):
        """A-Res: key = u^(1/w); keep the k largest keys. Computed in log form for stability."""
        keyed = []
        for emp in candidates:
            weight = self._weight(emp, rule)
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight    # monotone equivalent of log(u^(1/w))
            keyed.append((key, emp))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:k]]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {name}")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}: {prize.get('weight_rule')}")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be a boolean for prize {name}")
