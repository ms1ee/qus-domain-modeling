"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import sys
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input.

    Weighted sampling uses Algorithm A-Res: for every candidate with weight w,
    a key k = u ** (1 / w) is computed with u uniform in (0, 1); the candidates
    with the largest keys are selected. Keys are computed in log space as
    log(u) / w for numerical stability, which yields the same ordering.

    Individual selection probability is proportional to the metric value
    (individual metric / total metric), which is what the weight normalisation
    in the PRD expresses.
    """

    WAIT_NOTICE_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def execute_lottery(self, employees, prizes):
        """Run the draw for all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns a dict mapping prize name to the list of winning employee dicts.
        A prize whose draw could not be completed maps to an empty list.
        """
        results = {}
        excluded_ids = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            winners = self._run_with_wait_notice(
                self._draw_prize, employees, prize, excluded_ids
            )
            results[name] = winners

            if winners and not prize["allow_duplicate"]:
                for winner in winners:
                    excluded_ids.add(winner["employee_id"])

        return results

    def _run_with_wait_notice(self, func, *args):
        """Execute func and show a wait message if it takes longer than the threshold."""
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    def _draw_prize(self, employees, prize, excluded_ids):
        """Perform a weighted sampling without replacement for one prize."""
        name = prize["name"]
        quantity = prize["quantity"]
        weight_rule = prize["weight_rule"]

        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError(f"Invalid quantity for prize '{name}': {quantity}")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule for prize '{name}': {weight_rule}")

        candidates = []
        for employee in employees:
            if employee["employee_id"] in excluded_ids:
                continue
            weight = self._weight(employee, weight_rule)
            if weight > 0:
                candidates.append((employee, weight))

        if len(candidates) < quantity:
            print(
                f"Warning: not enough candidates for '{name}' "
                f"(required {quantity}, available {len(candidates)}). "
                f"The draw for this prize has been terminated."
            )
            return []

        keyed = []
        for employee, weight in candidates:
            u = random.random()  # uniform in [0, 1)
            if u <= 0.0:
                u = sys.float_info.min  # avoid log(0)
            key = math.log(u) / weight  # equivalent ordering to u ** (1 / weight)
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    @staticmethod
    def _weight(employee, weight_rule):
        """Return the raw weight of an employee under the given rule."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")
