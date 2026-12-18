"""Weighted random draw engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    SLOW_DRAW_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    WEIGHT_RULE_ALIASES = {
        "equal": "equal",
        "uniform": "equal",
        "score": "score",
        "points": "score",
        "tenure": "tenure",
    }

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
        normalized = self._normalize_prizes(prizes)
        results = {}
        blocked_ids = set()   # winners of prizes that disallow repeat wins
        winner_ids = set()    # everyone who has won any prize so far
        total = len(normalized)

        for index, prize in enumerate(normalized, start=1):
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
    def _normalize_prizes(self, prizes):
        names = set()
        normalized = []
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
            raw_rule = prize.get("weight_rule")
            rule = self.WEIGHT_RULE_ALIASES.get(raw_rule) if isinstance(raw_rule, str) else None
            if rule is None:
                raise ValueError(f"Prize '{name}' has an invalid weight rule.")
            allow_dup = prize.get("allow_duplicate")
            if not isinstance(allow_dup, bool):
                raise ValueError(f"Prize '{name}' allow_duplicate must be a boolean.")
            normalized.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": allow_dup,
            })
        return normalized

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
