"""Weighted random sampling lottery engine (Algorithm A-Res)."""
import math
import random
import threading


class LotteryEngine:
    WAIT_NOTICE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order without user input.

        Returns a dict mapping prize name to the list of winning employees.
        A prize whose allow_duplicate flag is False removes its winners from the
        candidate pool for all subsequent prizes. If a prize has too few eligible
        candidates, its draw is terminated and it maps to an empty list.
        """
        self._validate_employees(employees)
        self._validate_prizes(prizes)

        pool = list(employees)
        results = {}
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            eligible_count, winners = self._run_with_wait_notice(
                lambda p=prize: self._select(pool, p))

            if winners is None:
                print(f"Warning: not enough eligible candidates for {name} "
                      f"(required {quantity}, available {eligible_count}). "
                      f"The draw for this prize is terminated.")
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                won_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]
        return results

    def _run_with_wait_notice(self, func):
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _select(self, pool, prize):
        """Return (eligible_count, winners). winners is None if not enough candidates."""
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        candidates = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((employee, weight))
        if len(candidates) < quantity:
            return len(candidates), None

        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            # A-Res key u^(1/w); log is monotonic so log(u)/w gives the same ordering.
            keyed.append((math.log(u) / weight, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        winners = [employee for _, employee in keyed[:quantity]]
        return len(candidates), winners

    def _validate_employees(self, employees):
        if not isinstance(employees, (list, tuple)):
            raise ValueError("employees must be a list of dicts")
        for employee in employees:
            if not isinstance(employee, dict):
                raise ValueError("each employee must be a dict")
            for key in self.REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"employee is missing key '{key}'")

    def _validate_prizes(self, prizes):
        if not isinstance(prizes, (list, tuple)):
            raise ValueError("prizes must be a list of dicts")
        names = set()
        for prize in prizes:
            if not isinstance(prize, dict):
                raise ValueError("each prize must be a dict")
            name = prize.get("name")
            if not name or name in names:
                raise ValueError("prize names must be non-empty and unique")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"quantity of prize '{name}' must be a positive integer")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight_rule for prize '{name}'")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a bool")
