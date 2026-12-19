"""Weighted random sampling lottery engine (A-Res algorithm)."""

import math
import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
DEFAULT_SLOW_THRESHOLD_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Runs multi-prize weighted draws without any user interaction.

    Algorithm A-Res: for each candidate with weight w, draw u ~ U(0,1] and
    compute key = u^(1/w). The ``quantity`` candidates with the largest keys
    are selected, which yields selection probabilities proportional to w
    (without replacement within a prize).

    Candidate pool rules for a prize:
      * allow_duplicate is True  -> everyone with positive weight is eligible,
        including people who already won an earlier prize.
      * allow_duplicate is False -> people who already won any earlier prize
        are removed from the pool.
    """

    def __init__(self, rng=None, slow_threshold=DEFAULT_SLOW_THRESHOLD_SECONDS,
                 output_func=print):
        self._rng = rng if rng is not None else random.Random()
        self._slow_threshold = slow_threshold
        self._print = output_func
        self.algorithm = "A-Res"
        self.status = "idle"
        self.started_at = None

    def execute_lottery(self, employees, prizes) -> dict:
        """Run the draw and return {prize name: [employee, ...]} in prize order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule"
               ("equal" | "score" | "tenure"), "allow_duplicate" (bool).
        """
        self._validate(employees, prizes)
        self.started_at = datetime.now()
        self.status = "running"

        results = {}
        won = set()  # indices into ``employees`` of people who already won
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            self._print(f"Drawing {name} ({position}/{total})...")
            quantity = prize["quantity"]
            candidates = self._candidate_indices(employees, prize, won)
            if len(candidates) < quantity:
                self._print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue
            selected = self._run_with_wait_notice(
                lambda: self._a_res_select(employees, candidates, prize, quantity)
            )
            results[name] = [employees[index] for index in selected]
            won.update(selected)

        self.status = "completed"
        return results

    # ------------------------------------------------------------ internals
    def _candidate_indices(self, employees, prize, won) -> list:
        pool = []
        for index, employee in enumerate(employees):
            if not prize["allow_duplicate"] and index in won:
                continue
            if self._weight(employee, prize["weight_rule"]) <= 0:
                continue
            pool.append(index)
        return pool

    def _a_res_select(self, employees, candidates, prize, quantity) -> list:
        keyed = []
        for index in candidates:
            weight = self._weight(employees[index], prize["weight_rule"])
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            # log(u^(1/w)) = log(u) / w; larger key is preferred.
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]

    @staticmethod
    def _weight(employee, weight_rule) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _run_with_wait_notice(self, func):
        timer = threading.Timer(self._slow_threshold,
                                lambda: self._print(WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    @staticmethod
    def _validate(employees, prizes) -> None:
        if not employees:
            raise ValueError("employees must not be empty.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"employee is missing key '{key}'.")
        if not prizes:
            raise ValueError("prizes must not be empty.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"prize is missing key '{key}'.")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight rule: {prize['weight_rule']}")
