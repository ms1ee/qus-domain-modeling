"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

PRIZE_WAIT_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes prize draws in the given order without any user input."""

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winning employees (in prize order).
        """
        self._validate_inputs(employees, prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]

            print(f"Drawing {name} ({position}/{total})...")
            candidates = [e for e in pool if self._weight(e, rule) > 0]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: required {quantity}, "
                    f"available {len(candidates)}. Draw terminated for this prize."
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(self._weighted_sample, candidates, quantity, rule)
            results[name] = winners
            for winner in winners:
                print(f"  Winner: {winner['name']} ({winner['employee_id']})")

            if not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _run_with_wait_notice(self, func, *args):
        timer = threading.Timer(PRIZE_WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return max(0.0, float(employee["score"]))
        if rule == "tenure":
            return max(0.0, float(employee["tenure"]))
        raise ValueError(f"Unknown weight rule: {rule}")

    def _weighted_sample(self, candidates, quantity, rule):
        """A-Res: key_i = u_i ** (1 / w_i) (computed in log space); keep the k largest keys.

        The selection probability of each employee is proportional to its weight,
        i.e. individual weight = individual metric value / total metric value.
        """
        keyed = []
        for employee in candidates:
            weight = self._weight(employee, rule)
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("No employees available for the draw.")
        if not prizes:
            raise ValueError("No prizes configured.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record missing key '{key}'.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record missing key '{key}'.")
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
