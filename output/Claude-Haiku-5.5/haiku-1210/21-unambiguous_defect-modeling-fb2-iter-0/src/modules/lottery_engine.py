"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Employee dict keys: "name", "employee_id", "score", "tenure".
    Prize dict keys: "name", "quantity", "weight_rule" ("equal" | "score" | "tenure"),
    "allow_duplicate" (bool).
    """

    SLOW_DRAW_THRESHOLD_SECONDS = 3.0
    MAX_PRIZES = 5
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
    REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")
    ALGORITHM_NAME = "A-Res (Efraimidis-Spirakis weighted random sampling)"

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.status = "not_started"
        self.algorithm = self.ALGORITHM_NAME
        self.executed_at = None
        self.messages = []

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order and return {prize name: [winner employee dicts]}."""
        self._validate_inputs(employees, prizes)
        self.executed_at = datetime.now()
        self.status = "running"
        self.messages = []
        results = {}
        excluded_ids = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            eligible = [e for e in candidates if self._weight_of(e, rule) > 0]
            if len(eligible) < quantity:
                message = (
                    f"Prize '{name}' cannot be drawn: only {len(eligible)} eligible candidate(s) "
                    f"remain but {quantity} winner(s) are required. Draw for this prize terminated."
                )
                print(message)
                self.messages.append(message)
                results[name] = []
                self.status = "completed_with_warnings"
                continue

            winners = self._run_timed(eligible, quantity, rule)
            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        if self.status == "running":
            self.status = "completed"
        return results

    def _run_timed(self, candidates, quantity, rule):
        timer = threading.Timer(
            self.SLOW_DRAW_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, quantity, rule)
        finally:
            timer.cancel()

    def _weighted_sample(self, candidates, quantity, rule):
        """A-Res: key_i = u_i^(1/w_i), keep the k largest keys.

        Computed in log space as ln(u_i) / w_i, which preserves the same ordering.
        """
        weights = [self._weight_of(e, rule) for e in candidates]
        total_weight = sum(weights)
        keyed = []
        for employee, weight in zip(candidates, weights):
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee, weight))
        keyed.sort(key=lambda item: item[0], reverse=True)

        winners = []
        for _, employee, weight in keyed[:quantity]:
            winner = dict(employee)
            winner["probability"] = weight / total_weight  # normalized individual weight
            winner["drawn_at"] = datetime.now()
            winners.append(winner)
        return winners

    @staticmethod
    def _weight_of(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("No employees available for the lottery.")
        if not prizes:
            raise ValueError("No prizes configured.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        for employee in employees:
            for key in self.REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"Employee record is missing key '{key}'.")
        names = set()
        for prize in prizes:
            for key in self.REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"Prize record is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name '{prize['name']}'.")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{prize['name']}' quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{prize['name']}' has an invalid weight rule.")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"Prize '{prize['name']}' allow_duplicate must be a boolean.")
