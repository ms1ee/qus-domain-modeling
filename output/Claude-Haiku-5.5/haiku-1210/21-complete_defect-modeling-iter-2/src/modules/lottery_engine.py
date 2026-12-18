"""Weighted random lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs prize draws without user input.

    Employee dict keys: "name", "employee_id", "score", "tenure".
    Prize dict keys: "name", "quantity", "weight_rule", "allow_duplicate".
    weight_rule values: "equal" | "score" | "tenure".
    """

    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
    REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order and return {prize name: [winner dicts]}.

        Winners of a prize whose allow_duplicate is False are removed from the
        candidate pool for all subsequent prizes. If a prize cannot be filled,
        its draw is terminated and it maps to an empty list.
        """
        self._validate_inputs(employees, prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({position}/{total})...")
            candidates = [dict(e) for e in employees if e["employee_id"] not in excluded_ids]
            winners = self._draw_prize(candidates, prize)
            if winners is None:
                results[prize["name"]] = []
                continue
            results[prize["name"]] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        return results

    def _draw_prize(self, candidates, prize):
        quantity = prize["quantity"]
        weights = self._compute_weights(candidates, prize["weight_rule"])
        eligible = [(candidate, weight) for candidate, weight in zip(candidates, weights) if weight > 0]

        if len(eligible) < quantity:
            print(
                f"Not enough candidates for {prize['name']}: need {quantity}, "
                f"available {len(eligible)}. Draw for this prize is terminated."
            )
            return None

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            selected = self._weighted_sample(eligible, quantity)
        finally:
            timer.cancel()
        return selected

    def _compute_weights(self, candidates, rule):
        """Return normalized selection weights (individual value / total value).

        If the metric total is zero (for example every candidate has 0 points),
        the rule is undefined and the engine falls back to equal weighting.
        """
        count = len(candidates)
        if rule == "equal":
            values = [1.0] * count
        elif rule == "score":
            values = [max(0.0, float(c["score"])) for c in candidates]
        elif rule == "tenure":
            values = [max(0.0, float(c["tenure"])) for c in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(values)
        if total <= 0:
            return [1.0] * count
        return [value / total for value in values]

    def _weighted_sample(self, eligible, quantity):
        """Weighted sampling without replacement using the A-Res algorithm.

        For each item with weight w, draw u ~ U(0, 1] and compute the key
        u^(1/w). Computing it in log space as log(u)/w gives the same ordering.
        The k items with the largest keys are selected, in descending key order.
        """
        keyed = []
        for index, (item, weight) in enumerate(eligible):
            u = 1.0 - self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, index, item))

        top = heapq.nlargest(quantity, keyed, key=lambda entry: (entry[0], -entry[1]))
        return [dict(item) for _, _, item in top]

    def _validate_inputs(self, employees, prizes):
        if not isinstance(employees, list):
            raise ValueError("employees must be a list")
        for employee in employees:
            if not isinstance(employee, dict):
                raise ValueError("each employee must be a dict")
            for key in self.REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"employee is missing key '{key}'")

        if not isinstance(prizes, list) or not prizes:
            raise ValueError("prizes must be a non-empty list")
        names = set()
        for prize in prizes:
            if not isinstance(prize, dict):
                raise ValueError("each prize must be a dict")
            for key in self.REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"prize is missing key '{key}'")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"quantity of prize '{prize['name']}' must be a positive integer")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight rule for prize '{prize['name']}': {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate of prize '{prize['name']}' must be a boolean")
