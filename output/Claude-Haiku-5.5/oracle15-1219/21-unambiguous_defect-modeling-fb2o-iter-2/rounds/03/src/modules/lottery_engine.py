"""Lottery execution using the A-Res weighted random sampling algorithm.

A-Res (Efraimidis & Spirakis): for each candidate with weight w, draw u ~ U(0,1]
and compute key = u ** (1 / w). The k candidates with the largest keys form a
weighted sample without replacement. The logarithm form ln(u) / w is used for
numerical stability; it preserves the same ordering.
"""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw for all configured prizes without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self):
        self.messages = []
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule", "allow_duplicate".

        Returns a dict mapping prize name -> list of winning employee dicts,
        in prize draw order. A prize whose draw could not be completed maps to
        an empty list and a message is stored in self.messages.
        """
        self._validate_prizes(prizes)
        self._validate_employees(employees)
        self.messages = []
        results = {}
        total = len(prizes)
        all_winner_ids = set()
        blocked_ids = set()

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({index}/{total})...", flush=True)

            if prize["allow_duplicate"]:
                eligible = [e for e in employees if e["employee_id"] not in blocked_ids]
            else:
                eligible = [e for e in employees if e["employee_id"] not in all_winner_ids]

            winners = self._timed_draw(eligible, quantity, prize["weight_rule"])
            if winners is None:
                message = (f"Not enough candidates for {name}: need {quantity}, "
                           f"available {len(eligible)}. Draw for this prize terminated.")
                self.messages.append(message)
                print(message, flush=True)
                results[name] = []
                continue

            results[name] = winners
            for winner in winners:
                all_winner_ids.add(winner["employee_id"])
                if not prize["allow_duplicate"]:
                    blocked_ids.add(winner["employee_id"])

        return results

    def _timed_draw(self, candidates, quantity, weight_rule):
        """Run one draw, printing a wait message if it takes longer than 3 seconds."""
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample_a_res(candidates, quantity, weight_rule)
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait():
        print("Drawing, please wait...", flush=True)

    def _weighted_sample_a_res(self, candidates, quantity, weight_rule):
        """A-Res weighted sampling without replacement. Returns None if impossible."""
        keyed = []
        for employee in candidates:
            weight = self._weight(employee, weight_rule)
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # u in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        if len(keyed) < quantity:
            return None
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"unknown weight rule: {weight_rule}")

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("at least one prize is required")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError("a maximum of 5 prizes is allowed")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("prize name is required")
            if name in names:
                raise ValueError(f"duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"quantity of {name} must be a positive integer")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight rule for {name}")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of {name} must be a boolean")

    @staticmethod
    def _validate_employees(employees):
        required = ("name", "employee_id", "score", "tenure")
        for employee in employees:
            for key in required:
                if key not in employee:
                    raise ValueError(f"employee record missing key: {key}")
