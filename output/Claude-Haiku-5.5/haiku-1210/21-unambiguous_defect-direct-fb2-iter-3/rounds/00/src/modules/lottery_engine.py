"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs prize draws without user input."""

    LONG_DRAW_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    @staticmethod
    def _metric(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _a_res_select(self, candidates, quantity, rule):
        """
        Algorithm A-Res: for each item compute key = u^(1/w) with u ~ U(0,1],
        where w is the normalized weight (metric / total metric). The items with the
        largest keys are selected. Log form log(u)/w is used for numerical stability.
        """
        metrics = [self._metric(emp, rule) for emp in candidates]
        total = sum(metrics)
        if total <= 0:
            return []

        keyed = []
        for index, metric in enumerate(metrics):
            if metric <= 0:
                continue
            weight = metric / total
            u = 1.0 - self._rng.random()  # value in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:quantity]]

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...")

    def _draw_one(self, pool, prize):
        """Draw one prize from the pool. Returns list of winners, or None if terminated."""
        quantity = prize["quantity"]
        eligible = [emp for emp in pool if self._metric(emp, prize["weight_rule"]) > 0]
        if len(eligible) < quantity:
            print(
                f"Not enough candidates for '{prize['name']}': "
                f"need {quantity}, available {len(eligible)}. Draw terminated for this prize."
            )
            return None

        winners = self._a_res_select(eligible, quantity, prize["weight_rule"])
        if len(winners) < quantity:
            print(
                f"Not enough candidates for '{prize['name']}'. Draw terminated for this prize."
            )
            return None
        return winners

    def execute_lottery(self, employees, prizes):
        """
        Run the draw in prize order.
        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict mapping prize name -> list of winning employee dicts.
        """
        for prize in prizes:
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{prize['name']}'.")
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError(f"Invalid quantity for prize '{prize['name']}'.")

        results = {}
        pool = list(employees)
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            timer = threading.Timer(self.LONG_DRAW_SECONDS, self._notify_wait)
            timer.daemon = True
            timer.start()
            try:
                winners = self._draw_one(pool, prize)
            finally:
                timer.cancel()

            if winners is None:
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in winner_ids]

        print("Draw completed.")
        return results
