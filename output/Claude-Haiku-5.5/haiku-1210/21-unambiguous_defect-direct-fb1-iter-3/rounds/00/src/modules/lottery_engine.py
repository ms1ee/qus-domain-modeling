"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import heapq
import math
import operator
import random
import threading


WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs the draw for all prizes in order and returns the winners."""

    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self):
        self._rng = random.SystemRandom()
        self.messages = []

    def execute_lottery(self, employees, prizes):
        """Run the draw without user input.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns a dict mapping prize name to the list of winning employees.
        Winners of a prize with allow_duplicate == False are removed from the
        candidate pool for all subsequent prizes. If a prize does not have enough
        eligible candidates, its draw is terminated and it receives an empty list.
        """
        self.messages = []
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            if rule not in WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")
            if quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")

            print(f"Drawing {name} ({index}/{total})...")

            candidates = [
                (employee, self._weight(employee, rule))
                for employee in employees
                if employee["employee_id"] not in excluded_ids
            ]
            candidates = [(e, w) for e, w in candidates if w > 0]

            if len(candidates) < quantity:
                message = (
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(candidates)} available. Draw for this prize terminated."
                )
                print(message)
                self.messages.append(message)
                results[name] = []
                continue

            winners = self._run_with_wait_notice(
                lambda c=candidates, q=quantity: self._weighted_sample(c, q)
            )
            results[name] = winners

            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, candidates, k):
        """A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        Computed in log space as log(u_i) / w_i for numerical stability. Normalising
        the weights (w_i / total) does not change the selected set.
        """
        keyed = []
        for employee, weight in candidates:
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, employee))
        top = heapq.nlargest(k, keyed, key=operator.itemgetter(0))
        return [employee for _, employee in top]

    def _run_with_wait_notice(self, func):
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()
