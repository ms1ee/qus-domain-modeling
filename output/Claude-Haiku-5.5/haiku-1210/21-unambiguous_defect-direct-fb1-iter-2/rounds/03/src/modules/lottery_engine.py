"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        self._rng = random.Random()

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule,
                allow_duplicate.

        Returns a dict mapping prize name -> list of winning employee dicts,
        in draw order.

        Repeat rules:
        - Winners of a prize with allow_duplicate=False are removed from the
          candidate pool for all subsequent prizes.
        - A prize with allow_duplicate=False never awards an employee who has
          already won any earlier prize.
        - Within a single prize, an employee can never win twice.
        """
        results = {}
        blocked_ids = set()      # winners of no-repeat prizes: never eligible again
        previous_winner_ids = set()  # winners of any earlier prize
        total_prizes = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize.get("weight_rule", "equal")
            allow_duplicate = bool(prize.get("allow_duplicate", False))

            if rule not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            print(f"Drawing {name} ({index}/{total_prizes})...")

            excluded = set(blocked_ids)
            if not allow_duplicate:
                excluded |= previous_winner_ids
            pool = [e for e in employees if e["employee_id"] not in excluded]

            if quantity <= 0 or len(pool) < quantity:
                print(
                    f"Insufficient candidates for {name}: need {quantity}, "
                    f"available {len(pool)}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            weights = self._compute_weights(pool, rule)
            winners = self._run_with_progress(list(zip(pool, weights)), quantity)
            results[name] = winners

            for winner in winners:
                previous_winner_ids.add(winner["employee_id"])
                if not allow_duplicate:
                    blocked_ids.add(winner["employee_id"])

            print(f"{name} draw completed: {len(winners)} winner(s).")

        return results

    # ------------------------------------------------------------------ #
    # Weights
    # ------------------------------------------------------------------ #
    def _compute_weights(self, pool, rule):
        """Individual weight = individual metric / total metric."""
        if not pool:
            return []

        if rule == "score":
            raw = [float(max(e["score"], 0)) for e in pool]
        elif rule == "tenure":
            raw = [float(max(e["tenure"], 0)) for e in pool]
        else:
            raw = [1.0] * len(pool)

        total = sum(raw)
        if total <= 0:
            if rule != "equal":
                print(
                    f"Warning: total {rule} metric is zero for the remaining candidates; "
                    "falling back to uniform weighting."
                )
            raw = [1.0] * len(pool)
            total = float(len(pool))

        return [value / total for value in raw]

    # ------------------------------------------------------------------ #
    # Drawing
    # ------------------------------------------------------------------ #
    def _run_with_progress(self, weighted_candidates, quantity):
        """Run A-Res while printing a waiting message if it takes too long."""
        finished = threading.Event()

        def notify_if_slow():
            if not finished.wait(self.WAIT_THRESHOLD_SECONDS):
                print("Drawing, please wait...")

        watcher = threading.Thread(target=notify_if_slow, daemon=True)
        watcher.start()
        try:
            winners = self._a_res(weighted_candidates, quantity)
        finally:
            finished.set()
            watcher.join()
        return winners

    def _a_res(self, weighted_candidates, k):
        """Efraimidis-Spirakis A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) with u ~ U(0,1]. The k items with the
        largest keys are selected. Computed in log space for numerical
        stability: key = ln(u) / w (monotonically equivalent). Items with
        zero weight get key -inf, so they are only chosen after all
        positive-weight items.
        """
        keyed = []
        for index, (employee, weight) in enumerate(weighted_candidates):
            u = self._rng.random()
            while u == 0.0:
                u = self._rng.random()
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = -math.inf
            keyed.append((key, -index, employee))

        keyed.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [employee for _key, _idx, employee in keyed[:k]]
