"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime

ALGORITHM_NAME = "A-Res (Weighted Reservoir Sampling)"
WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    def __init__(self):
        self._random = random.Random()
        self.algorithm = ALGORITHM_NAME
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        Args:
            employees: list of dicts with keys "name", "employee_id", "score", "tenure".
            prizes: list of dicts with keys "name", "quantity", "weight_rule"
                    ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns:
            dict mapping prize name -> list of winning employee dicts (in prize order).
        """
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()

        results = {}
        excluded_ids = set()
        total_prizes = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            eligible = [e for e in candidates
                        if self.weight_of(e, prize["weight_rule"]) > 0]
            quantity = prize["quantity"]
            if len(eligible) < quantity:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"only {len(eligible)} available. The draw for this prize is terminated.")
                results[name] = []
                continue

            winners = self._draw_with_notice(eligible, prize)
            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        self.completed_at = datetime.now()
        print("Draw completed.")
        return results

    def weight_of(self, employee, weight_rule):
        """Return the raw (unnormalized) weight of an employee under the given rule."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def a_res_sample(self, candidates, k, weight_rule):
        """Select k items by A-Res: key = u^(1/w), keep the k largest keys.

        Computed in log space (log(u) / w) for numerical stability; the ordering is identical.
        """
        keyed = []
        for employee in candidates:
            weight = self.weight_of(employee, weight_rule)
            if weight <= 0:
                continue
            u = 1.0 - self._random.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:k]]

    def _draw_with_notice(self, eligible, prize):
        timer = threading.Timer(WAIT_NOTICE_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self.a_res_sample(eligible, prize["quantity"], prize["weight_rule"])
        finally:
            timer.cancel()

    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("No employees available for the lottery.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record is missing key '{key}'.")
        if not prizes:
            raise ValueError("At least one prize is required.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes are allowed.")

        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")
