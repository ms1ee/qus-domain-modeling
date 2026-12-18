"""Lottery execution engine based on the A-Res weighted random sampling algorithm."""

import heapq
import math
import random
import sys
import threading
from datetime import datetime


class LotteryEngine:
    """Runs prize draws without user input."""

    WEIGHT_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5
    SLOW_DRAW_SECONDS = 3.0

    def __init__(self):
        self.started_at = None
        self.status = "idle"
        self.confirmed = False

    def execute_lottery(self, employees, prizes):
        """
        Draw winners for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()
        self.status = "running"

        results = {}
        winner_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({position}/{total})...")

            pool = [
                e for e in employees
                if prize["allow_duplicate"] or e["employee_id"] not in winner_ids
            ]
            eligible = []
            for employee in pool:
                weight = self.compute_weight(employee, rule)
                if weight > 0:
                    eligible.append((employee, weight))

            if len(eligible) < quantity:
                print(
                    f"Not enough candidates for {name}: {quantity} required, "
                    f"{len(eligible)} available. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._timed(lambda: self.a_res_sample(eligible, quantity))
            results[name] = winners
            winner_ids.update(w["employee_id"] for w in winners)

        self.status = "finished"
        return results

    @staticmethod
    def a_res_sample(weighted_items, k):
        """
        A-Res weighted sampling without replacement.
        Each item gets key = u^(1/w) with u ~ U(0,1); the k largest keys are selected.
        The logarithm log(u)/w is used for numerical stability (same ordering).
        weighted_items: list of (item, weight) with weight > 0.
        """
        keyed = []
        for index, (_, weight) in enumerate(weighted_items):
            u = random.random()
            if u <= 0.0:
                u = sys.float_info.min
            keyed.append((math.log(u) / weight, index))
        top = heapq.nlargest(k, keyed)
        return [weighted_items[index][0] for _, index in top]

    @staticmethod
    def compute_weight(employee, rule):
        """
        equal: weight 1 for everyone (uniform probability).
        score: weight proportional to participation points.
        tenure: weight proportional to length of employment.
        Normalised probability = individual value / total value, which is equivalent
        to using the raw values as A-Res weights.
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(max(0, employee["score"]))
        if rule == "tenure":
            return float(max(0, employee["tenure"]))
        raise ValueError(f"Unknown weight rule: {rule}")

    @staticmethod
    def detect_repeat_risk(prizes):
        """Repeated winners are possible when several prizes exist and any prize allows repeats."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    def _timed(self, func):
        timer = threading.Timer(self.SLOW_DRAW_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("No employees available for the draw.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record is missing key: {key}")
        if not prizes or len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"Prize count must be between 1 and {self.MAX_PRIZES}.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{prize['name']}' must be a positive integer.")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule for prize '{prize['name']}'.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate of prize '{prize['name']}' must be a boolean.")
