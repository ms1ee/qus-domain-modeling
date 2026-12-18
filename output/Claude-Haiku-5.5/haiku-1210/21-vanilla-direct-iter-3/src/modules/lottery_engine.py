"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading
from operator import itemgetter
import heapq


class LotteryEngine:
    """Executes prize draws without user input.

    A-Res (Efraimidis & Spirakis): each candidate i with weight w_i receives key
    u_i^(1/w_i), where u_i is uniform in (0, 1]. The k candidates with the largest
    keys are selected. Scaling all weights by a constant (e.g. normalizing by the
    total metric value) does not change the selection order. Computations use
    log(u)/w, which is a monotonic transform of the key and avoids underflow.
    """

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        self._validate(employees, prizes)

        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            winners = self._run_draw(pool, prize)
            if winners is None:
                print(
                    f"Not enough remaining candidates for '{name}' "
                    f"(needed {prize['quantity']}). The draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = winners

            if not prize["allow_duplicate"]:
                won_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        return results

    def _run_draw(self, pool, prize):
        rule = prize["weight_rule"]
        quantity = prize["quantity"]

        weighted = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                weighted.append((employee, weight))

        if len(weighted) < quantity:
            return None

        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res_sample(weighted, quantity)
        finally:
            timer.cancel()
        return selected

    def _a_res_sample(self, weighted, k):
        keyed = []
        for employee, weight in weighted:
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, employee))
        top = heapq.nlargest(k, keyed, key=itemgetter(0))
        return [employee for _, employee in top]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {rule}")

    def _validate(self, employees, prizes):
        if not employees:
            raise ValueError("Employee list is empty.")
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")

        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Prize name must be unique: {name}")
            names.add(name)

            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity must be a positive integer for prize: {name}")

            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for prize: {name}")

            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be a boolean for prize: {name}")
