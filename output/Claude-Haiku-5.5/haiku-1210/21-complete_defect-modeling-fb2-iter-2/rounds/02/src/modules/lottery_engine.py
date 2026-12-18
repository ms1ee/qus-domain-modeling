"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs prize draws without user input.

    A-Res: for each eligible candidate with weight w, draw u ~ U(0, 1) and compute
    key = u ** (1 / w). The k candidates with the largest keys are selected. The
    logarithmic form ln(u) / w is used internally to avoid numeric underflow.
    Randomness comes from the global `random` module so that random.seed() makes
    draws reproducible.
    """

    ALGORITHM_NAME = "A-Res"
    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.algorithm = self.ALGORITHM_NAME
        self.executed_at = None
        self.status = "idle"
        self.terminated_prizes = []

    def execute_lottery(self, employees, prizes):
        """Run the draw for each prize in order.

        Returns a dict mapping prize name to the list of winning employee dicts.
        Prizes that cannot be filled are mapped to an empty list and recorded in
        self.terminated_prizes.
        """
        prize_list = self._validate_prizes(prizes)
        employee_list = self._validate_employees(employees)

        self.executed_at = datetime.now()
        self.status = "running"
        self.terminated_prizes = []
        pool = list(employee_list)
        results = {}
        total = len(prize_list)

        try:
            for index, prize in enumerate(prize_list, start=1):
                name = prize["name"]
                print(f"Drawing {name} ({index}/{total})...")
                winners = self._draw_prize(pool, prize)
                if winners is None:
                    print(
                        f"Not enough candidates for {name}: draw terminated for this prize."
                    )
                    results[name] = []
                    self.terminated_prizes.append(name)
                    continue
                results[name] = winners
                if not prize["allow_duplicate"]:
                    winner_ids = {id(winner) for winner in winners}
                    pool = [employee for employee in pool if id(employee) not in winner_ids]
            self.status = "completed_with_warnings" if self.terminated_prizes else "completed"
        except Exception:
            self.status = "failed"
            raise
        return results

    def _draw_prize(self, pool, prize):
        """Return the selected winners for one prize, or None if candidates are insufficient."""
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee in pool:
                weight = self._weight_of(employee, rule)
                if weight <= 0:
                    continue
                u = random.random()  # in [0, 1)
                if u <= 0.0:
                    log_key = float("-inf")
                else:
                    log_key = math.log(u) / weight  # ln(u ** (1 / w))
                keyed.append((log_key, employee))
            if len(keyed) < quantity:
                return None
            keyed.sort(key=lambda item: item[0], reverse=True)
            return [employee for _, employee in keyed[:quantity]]
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...")

    @staticmethod
    def _weight_of(employee, rule):
        if rule == "equal":
            return 1.0
        value = employee["score"] if rule == "score" else employee["tenure"]
        try:
            weight = float(value)
        except (TypeError, ValueError):
            return 0.0
        if math.isfinite(weight) and weight > 0:
            return weight
        return 0.0

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        validated = []
        names = set()
        for prize in prizes:
            try:
                name = str(prize["name"]).strip()
                quantity = prize["quantity"]
                rule = prize["weight_rule"]
            except (KeyError, TypeError):
                raise ValueError("Each prize must provide name, quantity and weight_rule.")
            if not name:
                raise ValueError("Prize name cannot be empty.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{name}' must have a positive integer quantity.")
            if rule not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule: {rule}")
            validated.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": bool(prize.get("allow_duplicate", False)),
            })
        return validated

    @staticmethod
    def _validate_employees(employees):
        employee_list = list(employees or [])
        for employee in employee_list:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record is missing key: {key}")
        return employee_list
