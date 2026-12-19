"""Weighted random lottery draws using the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the lottery without any user input.

    Weighted sampling uses Efraimidis-Spirakis A-Res: for each candidate with
    weight w, draw u ~ Uniform(0, 1] and compute key = u^(1/w); the k candidates
    with the largest keys are selected. Computed in log space as
    log(u) / w, which preserves the ordering. Normalising weights to
    individual / total (as in the PRD formula) does not change the ordering,
    so the unnormalised metric value is used directly.
    """

    WAIT_MESSAGE_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run draws in prize order.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule", "allow_duplicate".
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...")

            eligible_count = len(self._eligible(pool, prize["weight_rule"]))
            if eligible_count < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {eligible_count} available. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._timed_weighted_sample(pool, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                winner_ids = {id(emp) for emp in winners}
                pool = [emp for emp in pool if id(emp) not in winner_ids]

        return results

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _validate_prizes(self, prizes):
        seen = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Each prize must have a name.")
            if name in seen:
                raise ValueError(f"Duplicate prize name: {name}")
            seen.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Prize '{name}' quantity must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"Prize '{name}' allow_duplicate must be a boolean.")

    # ------------------------------------------------------------------
    # Weights and sampling
    # ------------------------------------------------------------------
    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return max(0.0, float(employee["score"]))
        return max(0.0, float(employee["tenure"]))

    def _eligible(self, pool, rule):
        return [emp for emp in pool if self._weight(emp, rule) > 0]

    def _weighted_sample(self, pool, prize):
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        keyed = []
        for emp in pool:
            weight = self._weight(emp, rule)
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # in (0, 1], avoids log(0)
            key = math.log(u) / weight  # monotone equivalent of u ** (1 / weight)
            keyed.append((key, emp))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]

    def _timed_weighted_sample(self, pool, prize):
        finished = threading.Event()

        def notify_if_slow():
            if not finished.wait(self.WAIT_MESSAGE_SECONDS):
                print("Drawing, please wait...", flush=True)

        watcher = threading.Thread(target=notify_if_slow, daemon=True)
        watcher.start()
        try:
            winners = self._weighted_sample(pool, prize)
        finally:
            finished.set()
            watcher.join()
        return winners
