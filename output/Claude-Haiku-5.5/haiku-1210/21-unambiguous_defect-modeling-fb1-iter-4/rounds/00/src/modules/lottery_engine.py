"""Lottery execution using weighted random sampling (A-Res)."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Weight of an individual = individual metric / total metric, which is
        proportional to the metric; A-Res keys are computed from the raw metric.

        Repeat rule:
          - A prize with allow_duplicate=False excludes every employee who has
            already won any prize.
          - A prize with allow_duplicate=True excludes only employees who have
            won a prize that disallowed repeats.

        Returns {prize name: [winning employee dicts]} in draw order. A prize
        whose candidate pool is too small is terminated and maps to [].
        """
        self._validate_inputs(employees, prizes)

        results = {}
        all_won = set()
        blocked = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...")

            excluded = blocked if prize["allow_duplicate"] else all_won
            candidates = []
            for employee in employees:
                if employee["employee_id"] in excluded:
                    continue
                weight = self._weight(employee, prize["weight_rule"])
                if weight > 0:
                    candidates.append((employee, weight))

            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._draw_with_wait_notice(candidates, quantity)
            results[name] = winners

            for winner in winners:
                all_won.add(winner["employee_id"])
                if not prize["allow_duplicate"]:
                    blocked.add(winner["employee_id"])

            print(f"{name} draw completed: {len(winners)} winner(s).")

        return results

    def _draw_with_wait_notice(self, candidates, quantity):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, quantity):
        """A-Res: key = u^(1/w) with u ~ U(0,1]; keep the k largest keys.

        Computed in log space (log(u)/w) to avoid numerical underflow; the
        ordering is identical to ordering by u^(1/w).
        """
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    def _weight(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("No employees supplied to the draw.")
        if not prizes:
            raise ValueError("No prizes supplied to the draw.")
        seen_ids = set()
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record missing key: {key}")
            if employee["employee_id"] in seen_ids:
                raise ValueError(f"Duplicate employee ID: {employee['employee_id']}")
            seen_ids.add(employee["employee_id"])
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize record missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
