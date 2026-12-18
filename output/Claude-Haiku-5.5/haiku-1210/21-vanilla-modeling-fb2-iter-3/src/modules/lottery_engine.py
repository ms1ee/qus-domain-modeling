"""Weighted random sampling draw engine using the A-Res algorithm."""

import heapq
import math
import random
import threading


VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes the lottery without user input.

    A-Res (Efraimidis & Spirakis): for each candidate with weight w, draw u ~ U(0,1]
    and compute key = u^(1/w); the k candidates with the largest keys are selected.
    Candidates with non-positive weight are never selected. Only the ordering of keys
    matters, so the weights do not need to be normalized.
    """

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.warnings = []

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        Returns a dict mapping prize name -> list of winner employee dicts. Each winner
        dict contains the original employee keys plus "rank" (1-based position within
        the prize) and "selection_key" (the A-Res key).
        """
        self._validate_prizes(prizes)
        self.warnings = []

        pool = [dict(employee) for employee in employees]
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_prize(pool, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [employee for employee in pool if employee["employee_id"] not in won_ids]

        return results

    def _draw_prize(self, pool, prize):
        name = prize["name"]
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        candidates = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((employee, weight))

        if len(candidates) < quantity:
            message = (
                f"Not enough candidates for {name}: need {quantity}, "
                f"available {len(candidates)}. Draw terminated for this prize."
            )
            self.warnings.append(message)
            print(message)
            return []

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

        winners = []
        for rank, (employee, key) in enumerate(selected, start=1):
            winner = dict(employee)
            winner["rank"] = rank
            winner["selection_key"] = key
            winners.append(winner)
        return winners

    def _a_res_sample(self, candidates, k):
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            log_key = math.log(u) / weight  # log of u^(1/w); monotonic, avoids underflow
            keyed.append((log_key, employee))

        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [(employee, math.exp(log_key)) for log_key, employee in top]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Prize name must be unique: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {prize['name']}")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate must be a boolean: {prize['name']}")
