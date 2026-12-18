"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading


WAIT_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs prize draws without user input.

    A-Res (Efraimidis-Spirakis): for each candidate with weight w, draw u ~ U(0,1)
    and compute key = u^(1/w). The candidates with the largest keys are selected.
    Computed in log form as log(u) / w for numerical stability.
    """

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in the given order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule",
                "allow_duplicate".
        Returns a dict mapping prize name to the list of winning employee dicts.
        A prize whose draw could not be completed maps to an empty list.
        """
        results = {}
        excluded = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            if rule not in VALID_WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            print(f"Drawing {name} ({position}/{total_prizes})...")

            candidates = [index for index in range(len(employees)) if index not in excluded]
            if len(candidates) < quantity:
                print(
                    f"Draw terminated for {name}: not enough candidates "
                    f"(needed {quantity}, available {len(candidates)})."
                )
                results[name] = []
                continue

            selected = self._run_with_wait_notice(employees, candidates, prize)
            if selected is None:
                print(
                    f"Draw terminated for {name}: not enough candidates with positive weight."
                )
                results[name] = []
                continue

            results[name] = [employees[index] for index in selected]

            if not prize.get("allow_duplicate", False):
                excluded.update(selected)

        return results

    def _run_with_wait_notice(self, employees, candidates, prize):
        """Run one draw; show a waiting message if it takes longer than 3 seconds."""
        timer = threading.Timer(WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._select_winners(employees, candidates, prize)
        finally:
            timer.cancel()

    def _select_winners(self, employees, candidates, prize):
        """Select winners with A-Res. Returns a list of indices or None."""
        quantity = int(prize["quantity"])
        rule = prize["weight_rule"]

        keyed = []
        for index in candidates:
            weight = self._weight(employees[index], rule)
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, index))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]

    @staticmethod
    def _weight(employee, rule):
        """Return the raw weight of an employee under the given rule.

        Normalized weights (individual / total) are proportional to these raw values,
        and A-Res selection depends only on relative weights.
        """
        if rule == "equal":
            return 1.0
        if rule == "score":
            return max(0.0, float(employee["score"]))
        if rule == "tenure":
            return max(0.0, float(employee["tenure"]))
        raise ValueError(f"Unknown weight rule: {rule}")
