"""Weighted lottery engine based on the A-Res (Algorithm A-Res) weighted sampling method."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input."""

    ALGORITHM_NAME = "A-Res"
    PROGRESS_WAIT_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self, random_source=None):
        self._random = random_source if random_source is not None else random.Random()
        self.algorithm = self.ALGORITHM_NAME
        self.started_at = None
        self.completed_at = None
        self.status = "not_started"

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns a dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()
        self.completed_at = None
        self.status = "running"
        results = {}
        prior_winner_ids = set()
        disallowed_winner_ids = set()
        total = len(prizes)
        try:
            for position, prize in enumerate(prizes, start=1):
                name = prize["name"]
                print(f"Drawing {name} ({position}/{total})...")

                if prize["allow_duplicate"]:
                    excluded = set(disallowed_winner_ids)
                else:
                    excluded = set(prior_winner_ids)

                candidates = self._build_candidates(employees, excluded, prize["weight_rule"])
                quantity = prize["quantity"]
                if len(candidates) < quantity:
                    print(
                        f"Draw for {name} terminated: {quantity} winner(s) required, "
                        f"but only {len(candidates)} candidate(s) remain."
                    )
                    results[name] = []
                    continue

                winners = self._draw_with_progress(candidates, quantity, prize["weight_rule"])
                results[name] = winners

                for winner in winners:
                    prior_winner_ids.add(winner["employee_id"])
                    if not prize["allow_duplicate"]:
                        disallowed_winner_ids.add(winner["employee_id"])

            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        finally:
            self.completed_at = datetime.now()
        return results

    # ------------------------------------------------------------ helpers
    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("Employee list is empty.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record missing key: {key}")
        if not prizes:
            raise ValueError("No prizes configured.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError(f"Prize quantity must be a positive integer: {prize['name']}")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")

    @staticmethod
    def _metric(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _build_candidates(self, employees, excluded, weight_rule):
        pool = []
        for employee in employees:
            if employee["employee_id"] in excluded:
                continue
            # Employees with zero metric value cannot be selected by weighted sampling.
            if self._metric(employee, weight_rule) > 0:
                pool.append(employee)
        return pool

    def _draw_with_progress(self, candidates, quantity, weight_rule):
        timer = threading.Timer(self.PROGRESS_WAIT_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, quantity, weight_rule)
        finally:
            timer.cancel()

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...")

    def _weighted_sample(self, candidates, quantity, weight_rule):
        """A-Res: key_i = u_i^(1/w_i), keep the k items with the largest keys.

        Computed in log space for numerical stability: key_i = ln(u_i) / w_i.
        Individual weight = metric value / total metric value of the candidate pool.
        """
        metrics = [self._metric(employee, weight_rule) for employee in candidates]
        total_metric = sum(metrics)
        keyed = []
        for employee, metric in zip(candidates, metrics):
            weight = metric / total_metric
            u = 1.0 - self._random.random()  # u in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]
