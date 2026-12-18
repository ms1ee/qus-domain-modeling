"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes multi-prize weighted lotteries without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate(prizes)

        results = {}
        pool = list(range(len(employees)))
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({position}/{total_prizes})...")

            if len(pool) < quantity:
                print(
                    f"Not enough candidates for '{name}': need {quantity}, "
                    f"only {len(pool)} left. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            winner_indices = self._draw(employees, pool, rule, quantity)
            results[name] = [employees[i] for i in winner_indices]

            if not allow_duplicate:
                removed = set(winner_indices)
                pool = [i for i in pool if i not in removed]

        return results

    def _validate(self, prizes):
        for prize in prizes:
            if int(prize["quantity"]) <= 0:
                raise ValueError(f"Prize '{prize['name']}' must have a positive quantity")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")

    def _weights(self, employees, pool, rule):
        if rule == "equal":
            return [1.0] * len(pool)
        field = "score" if rule == "score" else "tenure"
        raw = [float(employees[i][field]) for i in pool]
        total = sum(raw)
        if total <= 0:
            return [1.0] * len(pool)
        return [value / total for value in raw]

    def _start_wait_notice(self):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        return timer

    def _draw(self, employees, pool, rule, quantity):
        """A-Res: key = u^(1/w); the k largest keys are selected."""
        weights = self._weights(employees, pool, rule)
        timer = self._start_wait_notice()
        try:
            keyed = []
            for index, weight in zip(pool, weights):
                u = 1.0 - self._rng.random()  # u in (0, 1]
                if weight > 0:
                    key = math.log(u) / weight  # monotonic transform of u^(1/w)
                else:
                    key = float("-inf")
                keyed.append((key, index))
            keyed.sort(key=lambda item: item[0], reverse=True)
            return [index for _, index in keyed[:quantity]]
        finally:
            timer.cancel()
