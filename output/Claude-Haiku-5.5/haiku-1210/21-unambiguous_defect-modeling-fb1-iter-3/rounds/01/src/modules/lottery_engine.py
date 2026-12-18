"""Weighted random draw engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    SLOW_DRAW_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        # Use the random module by default so random.seed() and patching work.
        self._rng = rng or random

    def execute_lottery(self, employees, prizes):
        """
        Run the draw in prize order without user input.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns: dict mapping prize name -> list of winning employee dicts.

        Repeat-win rules:
        - Winners of a prize with allow_duplicate=False are removed from the candidate
          pool for all subsequent prizes.
        - A prize with allow_duplicate=False never awards anyone who already won
          any earlier prize.
        """
        self._validate_prizes(prizes)
        results = {}
        blocked_ids = set()   # winners of prizes that disallow repeat wins
        winner_ids = set()    # everyone who has won any prize so far
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            allow_dup = prize["allow_duplicate"]
            pool = [
                e for e in employees
                if e["employee_id"] not in blocked_ids
                and (allow_dup or e["employee_id"] not in winner_ids)
            ]
            winners = self._run_weighted_draw(pool, prize)
            if winners is None:
                results[name] = []
                continue
            results[name] = winners
            ids = [w["employee_id"] for w in winners]
            winner_ids.update(ids)
            if not allow_dup:
                blocked_ids.update(ids)

        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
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
                raise ValueError(f"Prize '{name}' quantity must be a positive integer.")
            if prize.get("weight_rule") not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"Prize '{name}' allow_duplicate must be a boolean.")

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _run_weighted_draw(self, pool, prize):
        name = prize["name"]
        quantity = prize["quantity"]
        weight_rule = prize["weight_rule"]

        if len(pool) < quantity:
            print(
                f"Not enough candidates for {name}: need {quantity}, "
                f"available {len(pool)}. Draw for this prize terminated."
            )
            return None

        timer = threading.Timer(self.SLOW_DRAW_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            keyed = self._compute_keys(pool, weight_rule)
        finally:
            timer.cancel()

        if len(keyed) < quantity:
            print(
                f"Not enough eligible candidates with positive weight for {name}: "
                f"need {quantity}, eligible {len(keyed)}. Draw for this prize terminated."
            )
            return None

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in keyed[:quantity]]

    def _compute_keys(self, pool, weight_rule):
        """
        A-Res: key = u^(1/w) for u ~ U(0,1). Taking logs keeps numbers stable:
        log(key) = log(u) / w. The top-k keys give the weighted sample without replacement.
        """
        keyed = []
        for emp in pool:
            weight = self._weight(emp, weight_rule)
            if weight <= 0 or not math.isfinite(weight):
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, emp))
        return keyed

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")
