"""Lottery execution: weighted random sampling with the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw without user input.

    Employee dict keys: name, employee_id, score, tenure.
    Prize dict keys: name, quantity, weight_rule ("equal" | "score" | "tenure"),
    allow_duplicate (bool).

    allow_duplicate=False on a prize means its winners are removed from the
    candidate pool for all subsequent prizes. Within one prize, nobody wins twice.
    Employees whose weight is zero (e.g. zero points under the points rule) are
    not eligible under that weight rule.
    """

    WEIGHT_RULES = ("equal", "score", "tenure")
    LONG_DRAW_NOTICE_SECONDS = 3.0

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        results = {}
        excluded = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            weight_rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            if weight_rule not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {weight_rule}")
            if quantity <= 0:
                raise ValueError(f"Prize quantity must be positive: {name}")

            print(f"Drawing {name} ({position}/{total})...")

            candidates = []
            for index, employee in enumerate(employees):
                if index in excluded:
                    continue
                weight = self._weight_of(employee, weight_rule)
                if weight > 0:
                    candidates.append((index, weight))

            if len(candidates) < quantity:
                print(
                    f"Warning: only {len(candidates)} eligible candidate(s) remain for "
                    f"'{name}' (needs {quantity}). The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            winner_indices = self._timed_draw(candidates, quantity)
            results[name] = [employees[index] for index in winner_indices]

            if not allow_duplicate:
                excluded.update(winner_indices)

            print(f"Completed {name}: {len(winner_indices)} winner(s).")

        return results

    @staticmethod
    def _weight_of(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _timed_draw(self, candidates, quantity):
        timer = threading.Timer(self.LONG_DRAW_NOTICE_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...")

    def _a_res_sample(self, candidates, quantity):
        """
        Algorithm A-Res (Efraimidis & Spirakis): for each item with weight w,
        draw u ~ U(0,1] and compute key = u^(1/w). The k items with the largest
        keys form a weighted sample without replacement. The logarithmic form
        log(u)/w is used to avoid numerical underflow; it preserves the ordering.
        """
        keyed = []
        for index, weight in candidates:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:quantity]]
