"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import heapq
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_THRESHOLD_SECONDS = 3.0
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")


class LotteryEngine:
    """Runs the draw for all prizes in order without any user input."""

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winning employee dicts.
        A prize that cannot be drawn maps to an empty list.
        """
        self._validate(employees, prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print("Drawing {} ({}/{})...".format(name, index, total))
            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            winners = self._draw_prize(candidates, prize)
            if winners is None:
                results[name] = []
                continue
            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)
        return results

    def _draw_prize(self, candidates, prize):
        quantity = prize["quantity"]
        weights = self._compute_weights(candidates, prize["weight_rule"])
        eligible = [(emp, w) for emp, w in zip(candidates, weights) if w > 0]
        if len(eligible) < quantity:
            print("Not enough candidates for '{}': {} needed, {} available. "
                  "The draw for this prize has been terminated.".format(
                      prize["name"], quantity, len(eligible)))
            return None

        timer = threading.Timer(WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(eligible, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _compute_weights(candidates, weight_rule):
        """Normalized weights: individual metric value / total metric value."""
        if weight_rule == "equal":
            raw = [1.0] * len(candidates)
        elif weight_rule == "score":
            raw = [float(max(0, e["score"])) for e in candidates]
        else:
            raw = [float(max(0, e["tenure"])) for e in candidates]
        total = sum(raw)
        if total <= 0:
            return [0.0] * len(raw)
        return [value / total for value in raw]

    @staticmethod
    def _a_res(eligible, quantity):
        """Weighted sampling without replacement (A-Res).

        Each item receives key u^(1/w) with u ~ U(0, 1]; the k largest keys are
        selected. The logarithm log(u)/w is used for numerical stability, which
        preserves the ordering.
        """
        keyed = []
        for employee, weight in eligible:
            u = 1.0 - random.random()
            keyed.append((math.log(u) / weight, employee))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    @staticmethod
    def _validate(employees, prizes):
        for employee in employees:
            for key in REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError("Employee record missing key: {}".format(key))
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name:
                raise ValueError("Prize name must be a non-empty string.")
            if name in names:
                raise ValueError("Prize names must be unique: {}".format(name))
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError("Invalid weight rule: {}".format(prize.get("weight_rule")))
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError("allow_duplicate must be a boolean.")
