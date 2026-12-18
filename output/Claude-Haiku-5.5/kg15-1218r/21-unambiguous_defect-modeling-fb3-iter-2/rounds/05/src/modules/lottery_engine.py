"""Weighted random draw engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without any user input."""

    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        self._validate(employees, prizes)
        results = {}
        winner_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({position}/{total})...")
            winners = self._draw_one(employees, prize, winner_ids)
            results[prize["name"]] = winners
            winner_ids.update(winner["employee_id"] for winner in winners)
        return results

    # ----- single prize -------------------------------------------------
    def _draw_one(self, employees, prize, winner_ids):
        quantity = prize["quantity"]
        candidates = []
        weights = []
        for employee in employees:
            # Repeated wins are blocked for this prize only if it disallows them.
            if not prize["allow_duplicate"] and employee["employee_id"] in winner_ids:
                continue
            weight = self._weight(employee, prize["weight_rule"])
            if weight <= 0:
                continue
            candidates.append(employee)
            weights.append(weight)

        if len(candidates) < quantity:
            print(
                f"Prize '{prize['name']}': only {len(candidates)} eligible candidate(s) "
                f"for {quantity} winner(s). Draw terminated for this prize."
            )
            return []

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            winners = self._weighted_sample(candidates, weights, quantity)
        finally:
            timer.cancel()
        return winners

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _weighted_sample(self, candidates, weights, k):
        """
        A-Res weighted sampling without replacement.
        Each item gets key = u^(1/w) with u ~ U(0,1); the k largest keys are selected.
        log(key) = log(u) / w is used to avoid numeric underflow.
        """
        keyed = []
        for index, weight in enumerate(weights):
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, index))
        keyed.sort(reverse=True)
        return [candidates[index] for _, index in keyed[:k]]

    # ----- validation ---------------------------------------------------
    def _validate(self, employees, prizes):
        if not isinstance(employees, list) or not employees:
            raise ValueError("Employee list is empty.")
        required_keys = ("name", "employee_id", "score", "tenure")
        for employee in employees:
            if not isinstance(employee, dict) or any(key not in employee for key in required_keys):
                raise ValueError("Each employee must provide name, employee_id, score and tenure.")
        if not isinstance(prizes, list) or not prizes or len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"Prize count must be between 1 and {self.MAX_PRIZES}.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")
