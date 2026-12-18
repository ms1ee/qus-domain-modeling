"""Weighted random sampling lottery engine based on the A-Res algorithm."""
import math
import random
import threading
from datetime import datetime

WAIT_MESSAGE_THRESHOLD = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes multi-prize weighted draws without requiring user input."""

    ALGORITHM = "A-Res"

    def __init__(self, seed=None, wait_threshold=WAIT_MESSAGE_THRESHOLD):
        self._rng = random.Random(seed)
        self.wait_threshold = wait_threshold
        self.algorithm = self.ALGORITHM
        self.executed_at = None
        self.status = "not_executed"
        self.messages = []

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        self.executed_at = datetime.now()
        self.messages = []
        self.status = "running"
        results = {}
        excluded_ids = set()
        shortage = False
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            self._say("Drawing {0} ({1}/{2})...".format(name, position, total))
            candidates, weights = self._build_candidates(employees, prize["weight_rule"], excluded_ids)
            if len(candidates) < quantity:
                shortage = True
                results[name] = []
                self._say(
                    "Not enough eligible candidates for '{0}' (needed {1}, available {2}). "
                    "The draw for this prize has been terminated.".format(name, quantity, len(candidates))
                )
                continue
            winners = self._draw(candidates, weights, quantity)
            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(winner["employee_id"] for winner in winners)

        self.status = "completed_with_shortage" if shortage else "completed"
        return results

    @staticmethod
    def weight_of(employee, weight_rule):
        """Raw (unnormalized) weight of an employee under a weight rule."""
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        return 1.0

    def weight_distribution(self, employees, weight_rule):
        """Normalized weights: individual metric value / total metric value (uniform for 'equal')."""
        raw = [self.weight_of(e, weight_rule) for e in employees]
        total = sum(raw)
        if total <= 0:
            return [0.0 for _ in raw]
        return [value / total for value in raw]

    def _build_candidates(self, employees, weight_rule, excluded_ids):
        candidates = []
        weights = []
        for employee in employees:
            if employee["employee_id"] in excluded_ids:
                continue
            weight = self.weight_of(employee, weight_rule)
            if weight > 0:
                candidates.append(employee)
                weights.append(weight)
        return candidates, weights

    def _draw(self, candidates, weights, quantity):
        timer = threading.Timer(self.wait_threshold, self._say_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(candidates, weights, quantity)
        finally:
            timer.cancel()

    def _a_res(self, candidates, weights, quantity):
        """Algorithm A-Res: key = u^(1/w); keep the k largest keys.

        Computed in log space (log(u)/w) to avoid numerical underflow.
        """
        keyed = []
        for index, weight in enumerate(weights):
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(candidates[index]) for _, index in keyed[:quantity]]

    def _say(self, message):
        self.messages.append(message)
        print(message)

    def _say_wait(self):
        self.messages.append("Drawing, please wait...")
        print("Drawing, please wait...")

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError("Prize is missing key: " + key)
            if prize["name"] in names:
                raise ValueError("Duplicate prize name: " + str(prize["name"]))
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError("Invalid weight rule: " + str(prize["weight_rule"]))
