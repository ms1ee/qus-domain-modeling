"""Weighted random sampling lottery engine (A-Res algorithm)."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Employee dict keys: "name", "employee_id", "score", "tenure".
    Prize dict keys: "name", "quantity", "weight_rule"
    ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

    Repeat-win rules:
    - A winner of a prize whose allow_duplicate is False is removed from the
      candidate pool for all subsequent prizes.
    - A prize whose allow_duplicate is False also excludes every earlier winner
      and draws without replacement with A-Res; if there are not enough
      candidates the prize's draw is terminated.
    - A prize whose allow_duplicate is True may include earlier winners, except
      those blocked by a previous no-repeat prize. If there are fewer candidates
      than winners, the employees may win repeatedly within that prize (draw with
      replacement, weighted by the same rule).
    """

    ALGORITHM_NAME = "A-Res"
    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self):
        self.algorithm = self.ALGORITHM_NAME
        self.started_at = None
        self.completed_at = None
        self.status = "pending"

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order and return {prize name: [employee, ...]}."""
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()
        self.status = "running"
        results = {}
        all_winner_ids = set()
        blocked_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            allow_duplicate = bool(prize["allow_duplicate"])
            quantity = int(prize["quantity"])
            weight_rule = prize["weight_rule"]
            pool = []
            for employee in employees:
                employee_id = employee["employee_id"]
                if employee_id in blocked_ids:
                    continue
                if not allow_duplicate and employee_id in all_winner_ids:
                    continue
                pool.append(employee)
            candidates = []
            for employee in pool:
                weight = self._weight(employee, weight_rule)
                if weight > 0:
                    candidates.append((employee, weight))
            if len(candidates) < quantity and not allow_duplicate:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"available {len(candidates)}. Draw for this prize is terminated.")
                results[name] = []
                continue
            if not candidates:
                print(f"No eligible candidates for {name}. Draw for this prize is terminated.")
                results[name] = []
                continue
            if len(candidates) < quantity:
                winners = self._run_with_wait_notice(
                    self._weighted_sample_with_replacement, candidates, quantity)
            else:
                winners = self._run_with_wait_notice(
                    self._weighted_sample, candidates, quantity)
            results[name] = winners
            for winner in winners:
                all_winner_ids.add(winner["employee_id"])
                if not allow_duplicate:
                    blocked_ids.add(winner["employee_id"])
        self.completed_at = datetime.now()
        self.status = "completed"
        return results

    def _run_with_wait_notice(self, func, *args):
        """Print a wait message if a single draw takes longer than the threshold."""
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, print,
                                args=("Drawing, please wait...",))
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    @staticmethod
    def _weighted_sample(candidates, k):
        """A-Res: key = u^(1/w); keep the k largest keys.

        Computed as log(u)/w, which preserves the ordering of u^(1/w) and
        avoids floating point underflow.
        """
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - random.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]

    @staticmethod
    def _weighted_sample_with_replacement(candidates, k):
        """Weighted draws with replacement, used when repeats are allowed."""
        population = [employee for employee, _ in candidates]
        weights = [weight for _, weight in candidates]
        return random.choices(population, weights=weights, k=k)

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _validate_inputs(self, employees, prizes):
        required_employee_keys = ("employee_id", "score", "tenure")
        for employee in employees:
            for key in required_employee_keys:
                if key not in employee:
                    raise ValueError(f"Employee record is missing key '{key}'.")
            if employee["score"] < 0 or employee["tenure"] < 0:
                raise ValueError("Participation points and tenure must be non-negative.")
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if name is None or name == "":
                raise ValueError("Prize name must not be empty.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            try:
                quantity = int(prize.get("quantity"))
            except (TypeError, ValueError):
                raise ValueError(f"Quantity of prize '{name}' must be an integer.") from None
            if quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
