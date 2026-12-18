"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
import time
from datetime import datetime


class LotteryEngine:
    """Executes multi-prize weighted draws without user input.

    Employee dict keys: "name", "employee_id", "score", "tenure".
    Prize dict keys: "name", "quantity", "weight_rule" ("equal" | "score" | "tenure"),
    "allow_duplicate" (bool).
    """

    ALGORITHM_NAME = "A-Res"
    SLOW_DRAW_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self):
        self._rng = random.Random()
        self.algorithm = self.ALGORITHM_NAME
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Run the draw for all prizes in order and return {prize name: [employee, ...]}."""
        employees = list(employees or [])
        prizes = list(prizes or [])
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()

        pool = list(employees)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            winners = self._run_single_draw(pool, prize)
            if winners is None:
                print(
                    f"Not enough eligible candidates for {name}. The draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                won_ids = {emp["employee_id"] for emp in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in won_ids]

        self.completed_at = datetime.now()
        return results

    def _validate_inputs(self, employees, prizes):
        """Validate the employees and prizes passed to the engine.

        An empty employee list or prize list is allowed; it simply yields no winners.
        """
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"employee is missing key '{key}'")

        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"prize is missing key '{key}'")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"quantity of prize '{prize['name']}' must be a positive integer")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight_rule for prize '{prize['name']}'")

    def _run_single_draw(self, pool, prize):
        """Draw one prize from the pool. Returns the winners list, or None if candidates are insufficient."""
        quantity = prize["quantity"]
        state = {"notified": False}
        lock = threading.Lock()

        def notify_wait():
            with lock:
                if state["notified"]:
                    return
                state["notified"] = True
            self._print_wait_message()

        start = time.perf_counter()
        timer = threading.Timer(self.SLOW_DRAW_THRESHOLD_SECONDS, notify_wait)
        timer.daemon = True
        timer.start()
        try:
            raw_weights = [self._raw_weight(emp, prize["weight_rule"]) for emp in pool]
            total_weight = sum(raw_weights)
            if total_weight <= 0:
                return None

            eligible = []
            for emp, weight in zip(pool, raw_weights):
                if weight > 0:
                    eligible.append((emp, weight / total_weight))

            if len(eligible) < quantity:
                return None

            return self._a_res_select(eligible, quantity)
        finally:
            timer.cancel()
            elapsed = time.perf_counter() - start
            if elapsed > self.SLOW_DRAW_THRESHOLD_SECONDS:
                notify_wait()

    @staticmethod
    def _raw_weight(employee, weight_rule):
        """Return the raw metric used as the basis of the individual weight."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _a_res_select(self, eligible, quantity):
        """Weighted sampling without replacement using the A-Res algorithm.

        Each item receives key = u^(1/w) with u ~ Uniform(0,1]. The k items with the largest keys
        are selected. The logarithm log(u)/w is used for numerical stability; it preserves the order.
        """
        keyed = []
        for index, (_, weight) in enumerate(eligible):
            u = 1.0 - self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, index))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [eligible[index][0] for _, index in keyed[:quantity]]

    @staticmethod
    def _print_wait_message():
        print(LotteryEngine.WAIT_MESSAGE, flush=True)
