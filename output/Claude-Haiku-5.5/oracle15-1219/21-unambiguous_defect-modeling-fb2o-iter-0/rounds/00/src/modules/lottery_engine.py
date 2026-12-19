"""Lottery execution engine using weighted random sampling (Algorithm A-Res)."""

import heapq
import math
import random
import threading
from datetime import datetime

WAIT_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5


class LotteryEngine:
    """Runs the draw without user input.

    Weighting (normalised form): individual weight = individual metric / total metric.
    A-Res (Efraimidis & Spirakis) assigns each candidate the key u^(1/w), u ~ U(0,1),
    and keeps the k candidates with the largest keys. This is computed in log space
    as log(u)/w to avoid numeric underflow.
    """

    ALGORITHM = "A-Res"

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.status = "idle"
        self.started_at = None
        self.completed_at = None

    # ------------------------------------------------------------------ public API
    def execute_lottery(self, employees, prizes):
        """Run all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict: prize name -> list of winning employee dicts (in draw order).
        """
        self._validate_inputs(employees, prizes)
        self.status = "running"
        self.started_at = datetime.now()

        results = {}
        previous_winner_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print("Drawing {} ({}/{})...".format(name, position, total))

            pool = self._build_pool(employees, prize, previous_winner_ids)
            if len(pool) < quantity:
                print("Not enough candidates for '{}': need {}, available {}. "
                      "The draw for this prize has been terminated.".format(name, quantity, len(pool)))
                results[name] = []
                continue

            winners = self._run_with_wait_notice(
                self._weighted_sample_without_replacement, pool, quantity, prize["weight_rule"])
            results[name] = winners
            for winner in winners:
                previous_winner_ids.add(winner["employee_id"])

        self.status = "completed"
        self.completed_at = datetime.now()
        print("Lottery finished.")
        return results

    # ------------------------------------------------------------------ internals
    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("The employee list is empty.")
        if not prizes:
            raise ValueError("At least one prize must be configured.")
        if len(prizes) > MAX_PRIZES:
            raise ValueError("A maximum of {} prizes is allowed.".format(MAX_PRIZES))
        names = set()
        for prize in prizes:
            if prize["name"] in names:
                raise ValueError("Prize names must be unique: {}".format(prize["name"]))
            names.add(prize["name"])
            quantity = prize["quantity"]
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError("Number of items must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError("Invalid weight rule: {}".format(prize["weight_rule"]))
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("allow_duplicate must be a boolean.")

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _build_pool(self, employees, prize, previous_winner_ids):
        """Candidates with positive weight, excluding earlier winners when repeats are not allowed."""
        pool = []
        for employee in employees:
            if not prize["allow_duplicate"] and employee["employee_id"] in previous_winner_ids:
                continue
            if self._weight(employee, prize["weight_rule"]) > 0:
                pool.append(employee)
        return pool

    def _weighted_sample_without_replacement(self, pool, quantity, rule):
        keyed = []
        for index, employee in enumerate(pool):
            weight = self._weight(employee, rule)
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, index, employee))
        top = heapq.nlargest(quantity, keyed, key=lambda item: (item[0], -item[1]))
        return [dict(employee) for _, _, employee in top]

    @staticmethod
    def _run_with_wait_notice(function, *args):
        timer = threading.Timer(WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return function(*args)
        finally:
            timer.cancel()
