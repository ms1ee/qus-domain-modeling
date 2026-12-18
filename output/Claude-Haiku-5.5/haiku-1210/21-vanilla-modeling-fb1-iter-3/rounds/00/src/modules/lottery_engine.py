"""Lottery engine: weighted random sampling with the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    SUPPORTED_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.warnings = []

    def execute_lottery(self, employees, prizes):
        """Execute the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Repeat-win policy:
          - allow_duplicate True: the prize's candidate pool contains all employees,
            including people who already won earlier prizes.
          - allow_duplicate False: the candidate pool excludes everyone who has already
            won any earlier prize, so winners are removed from subsequent pools.
        Within a single prize, one person can win at most once.

        Returns an ordered dict-like mapping {prize name: list of winning employee dicts}.
        If a prize cannot be filled, its list is empty and a warning is recorded.
        """
        self.warnings = []
        results = {}
        winner_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            allow_duplicate = bool(prize["allow_duplicate"])
            weight_fn = self._weight_function(prize["weight_rule"])

            if quantity <= 0:
                raise ValueError(f"Prize '{name}' must have a positive quantity.")

            print(f"Drawing {name} ({position}/{total})...")

            if allow_duplicate:
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in winner_ids]

            eligible = sum(1 for e in pool if weight_fn(e) > 0)
            if eligible < quantity:
                message = (
                    f"Warning: prize '{name}' terminated. Need {quantity} winner(s), "
                    f"but only {eligible} eligible candidate(s) remain."
                )
                self.warnings.append(message)
                print(message)
                results[name] = []
                continue

            winners = self._draw_with_notice(pool, quantity, weight_fn)
            results[name] = winners
            for winner in winners:
                winner_ids.add(winner["employee_id"])

        return results

    def _draw_with_notice(self, pool, quantity, weight_fn):
        """Run A-Res and print a waiting notice if it takes longer than 3 seconds."""
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(pool, quantity, weight_fn)
        finally:
            timer.cancel()

    def _a_res(self, pool, quantity, weight_fn):
        """Weighted random sampling without replacement using the A-Res algorithm.

        Each item with weight w gets key = u^(1/w), u ~ Uniform(0, 1].
        The `quantity` items with the largest keys are selected.
        Computed in log space for numerical stability: log(key) = log(u) / w.
        """
        keyed = []
        for index, employee in enumerate(pool):
            weight = weight_fn(employee)
            if weight <= 0:
                continue
            u = 1.0 - random.random()  # in (0, 1]
            log_key = math.log(u) / weight
            keyed.append((log_key, index, employee))
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in keyed[:quantity]]

    @staticmethod
    def _weight_function(rule):
        if rule == "equal":
            return lambda employee: 1.0
        if rule == "score":
            return lambda employee: float(employee["score"])
        if rule == "tenure":
            return lambda employee: float(employee["tenure"])
        raise ValueError(f"Unsupported weight rule: {rule}")
