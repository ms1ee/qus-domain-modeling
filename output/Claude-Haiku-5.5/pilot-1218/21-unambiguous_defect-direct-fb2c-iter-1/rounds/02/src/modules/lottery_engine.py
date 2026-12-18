"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw for each prize in order without user input.

    Weighted sampling without replacement uses Algorithm A-Res
    (Efraimidis & Spirakis): each candidate receives the key u^(1/w),
    where u is uniform in (0, 1] and w is the weight; the k candidates with
    the largest keys are selected. Keys are computed in log space as
    log(u) / w to avoid numerical underflow.
    """

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_FIELDS = {"score": "score", "tenure": "tenure"}
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns a dict mapping prize name to the list of winning employees.
        Winners of a prize whose allow_duplicate is False are removed from the
        candidate pool for subsequent prizes. If a prize has too few candidates,
        its draw is terminated, an empty list is recorded, and drawing continues.
        """
        self._validate_prizes(prizes)
        results = {}
        pool = list(employees)
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            winners, eligible_count = self._run_with_wait_notice(pool, prize)
            if winners is None:
                print(
                    f"Not enough candidates for '{name}': need {prize['quantity']}, "
                    f"have {eligible_count}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                won_ids = {emp["employee_id"] for emp in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in won_ids]

        return results

    def _run_with_wait_notice(self, pool, prize):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(pool, prize)
        finally:
            timer.cancel()

    def _weighted_sample(self, pool, prize):
        """Return (winners, eligible_count); winners is None if not enough candidates."""
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        keyed = []
        for emp in pool:
            if rule == "equal":
                weight = 1.0
            else:
                weight = float(emp[self.WEIGHT_FIELDS[rule]])
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, emp))

        eligible_count = len(keyed)
        if eligible_count < quantity:
            return None, eligible_count

        keyed.sort(key=lambda item: item[0], reverse=True)
        winners = [emp for _, emp in keyed[:quantity]]
        return winners, eligible_count

    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            if int(prize["quantity"]) <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
