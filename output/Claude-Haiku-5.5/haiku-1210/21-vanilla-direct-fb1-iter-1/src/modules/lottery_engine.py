"""Lottery execution engine using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without any user interaction."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Draw winners for each prize in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Weighting: individual weight = individual metric / total metric, which is
        proportional to the metric; A-Res uses the proportional weights directly.

        Repeat rules:
          - A prize with allow_duplicate=False excludes everyone who has already won
            any earlier prize.
          - A prize with allow_duplicate=True excludes only those who won an earlier
            prize that disallowed repeats (those winners are removed from the pool).

        Returns a dict mapping prize name -> list of winning employee dicts (draw order).
        A prize whose draw cannot be completed maps to an empty list.
        """
        self._validate_prizes(prizes)

        results = {}
        removed_from_pool = set()   # winners of no-repeat prizes; removed for all later prizes
        previous_winners = set()    # everyone who has won so far
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({index}/{total})...")

            excluded = removed_from_pool if allow_duplicate else previous_winners
            candidates = [emp for emp in employees if emp["employee_id"] not in excluded]

            winners = self._run_draw(candidates, quantity, prize["weight_rule"], name)
            if winners is None:
                results[name] = []
                continue

            results[name] = winners
            for winner in winners:
                winner_id = winner["employee_id"]
                previous_winners.add(winner_id)
                if not allow_duplicate:
                    removed_from_pool.add(winner_id)

        return results

    def _validate_prizes(self, prizes):
        """Basic validation of prize configuration."""
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in names:
                raise ValueError(f"Duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a boolean.")

    def _weight(self, employee, weight_rule):
        """Return the raw metric used as the sampling weight."""
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _run_draw(self, candidates, quantity, weight_rule, prize_name):
        """Run one prize draw. Returns the list of winners, or None if it cannot be completed."""
        weighted = []
        for employee in candidates:
            weight = self._weight(employee, weight_rule)
            if weight > 0:
                weighted.append((employee, weight))

        if len(weighted) < quantity:
            print(f"Not enough eligible candidates for {prize_name}: "
                  f"need {quantity}, available {len(weighted)}. Draw terminated.")
            return None

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res(weighted, quantity)
        finally:
            timer.cancel()
        return selected

    def _a_res(self, weighted, k):
        """
        Algorithm A-Res: for each item compute key = u^(1/w) (u uniform in (0,1]),
        computed in log space as log(u)/w for numerical stability; keep the k largest keys.
        """
        keyed = []
        for employee, weight in weighted:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]
