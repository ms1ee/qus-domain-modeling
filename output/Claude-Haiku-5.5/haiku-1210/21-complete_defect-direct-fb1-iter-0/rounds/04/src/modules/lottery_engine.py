"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw for each prize in order."""

    WAIT_NOTICE_SECONDS = 3.0
    ORDINALS = ["First", "Second", "Third", "Fourth", "Fifth"]
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # By default use the module-level random functions so that the global
        # random state (random.seed, patches, etc.) controls the draw.
        self._rng = rng if rng is not None else random

    def execute_lottery(self, employees, prizes):
        """Run the draw without user input.

        Returns a dict mapping prize name to the list of winning employees
        (the original employee objects), in the order the prizes were supplied.
        A prize whose candidates are insufficient maps to an empty list and a
        prompt is printed.

        Repeat rules:
        - Winners of a prize with allow_duplicate=False are removed from the
          candidate pool for all subsequent prizes.
        - A prize with allow_duplicate=False excludes every employee who has
          already won any earlier prize.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        removed_ids = set()          # winners of non-duplicate prizes: removed for later prizes
        previous_winner_ids = set()  # every winner drawn so far
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            print(f"Drawing {self._label(position)} ({position}/{total})...")

            candidates = [e for e in pool if e["employee_id"] not in removed_ids]
            if not prize["allow_duplicate"]:
                candidates = [
                    e for e in candidates if e["employee_id"] not in previous_winner_ids
                ]

            winners = self._draw_with_notice(candidates, prize)
            if winners is None:
                print(f"Not enough candidates for prize '{prize['name']}'. "
                      f"The draw for this prize is terminated.")
                results[prize["name"]] = []
                continue

            results[prize["name"]] = winners
            for winner in winners:
                previous_winner_ids.add(winner["employee_id"])
            if not prize["allow_duplicate"]:
                removed_ids.update(w["employee_id"] for w in winners)

        return results

    # ----------------------------------------------------------- internals
    def _label(self, position):
        if position <= len(self.ORDINALS):
            return f"{self.ORDINALS[position - 1]} Prize"
        return f"Prize #{position}"

    def _draw_with_notice(self, pool, prize):
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._draw(pool, prize)
        finally:
            timer.cancel()

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...")

    def _metric(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _draw(self, pool, prize):
        """A-Res weighted sampling without replacement.

        Each candidate i with normalized weight w_i = metric_i / total_metric
        receives key = u_i ** (1 / w_i), computed as log(u_i) / w_i for
        numerical stability (same ordering). The k candidates with the largest
        keys are selected.
        """
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        metrics = [self._metric(e, rule) for e in pool]
        total_metric = sum(metrics)
        if total_metric <= 0:
            return None
        weights = [m / total_metric for m in metrics]

        keyed = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # u in (0, 1]
            keyed.append((math.log(u) / weight, index))

        if len(keyed) < quantity:
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [pool[index] for _, index in keyed[:quantity]]

    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Invalid quantity for prize '{name}'.")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be a bool for prize '{name}'.")
