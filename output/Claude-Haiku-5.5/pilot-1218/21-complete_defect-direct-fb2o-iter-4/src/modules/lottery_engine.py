"""Weighted random sampling lottery engine (A-Res algorithm)."""

import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        # By default use the global random module so that random.seed() controls draws.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict mapping prize name to list of winning employees.
        """
        pool = list(employees)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            candidates = self._candidates(pool, prize["weight_rule"])
            quantity = prize["quantity"]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {len(candidates)}. Draw for this prize terminated."
                )
                results[name] = []
                continue

            winners = self._weighted_sample(candidates, quantity)
            results[name] = winners

            if not prize["allow_duplicate"]:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in winner_ids]

        return results

    def _candidates(self, pool, weight_rule):
        """Return (employee, weight) pairs with positive weight.

        Raw metric values are used as A-Res weights. The selection probability
        of each employee is proportional to this metric (individual value /
        total value), so normalizing would not change the outcome.
        """
        return [
            (emp, weight)
            for emp, weight in ((emp, self._raw_metric(emp, weight_rule)) for emp in pool)
            if weight > 0
        ]

    @staticmethod
    def _raw_metric(emp, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(emp["score"])
        if weight_rule == "tenure":
            return float(emp["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _weighted_sample(self, candidates, quantity):
        """A-Res (Efraimidis-Spirakis): key = u^(1/w) with u ~ U(0,1); keep the k largest keys."""
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for emp, weight in candidates:
                u = self._rng.random()
                key = u ** (1.0 / weight)
                keyed.append((key, emp))
            keyed.sort(key=lambda item: item[0], reverse=True)
            return [emp for _, emp in keyed[:quantity]]
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")
