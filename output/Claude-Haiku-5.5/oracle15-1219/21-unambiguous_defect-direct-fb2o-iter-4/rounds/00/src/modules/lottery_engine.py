"""Lottery execution engine using the A-Res weighted random sampling algorithm."""

import math
import random
import threading


WAIT_THRESHOLD_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize weighted draws without any user input."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.messages = []

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def execute_lottery(self, employees, prizes):
        """
        Draw all prizes in the given order.

        employee: dict with keys "name", "employee_id", "score", "tenure"
        prize: dict with keys "name", "quantity", "weight_rule"
               ("equal" | "score" | "tenure"), "allow_duplicate" (bool)

        Winners of a prize whose allow_duplicate is False are removed from the
        candidate pool for all subsequent prizes. If a prize cannot be filled
        from the remaining candidates, its draw is terminated and it gets an
        empty list.

        Returns dict mapping prize name -> list of winning employee dicts.
        """
        self.messages = []
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_one(pool, prize)
            if winners is None:
                results[name] = []
                continue
            results[name] = winners
            if not prize["allow_duplicate"]:
                won_ids = {id(w) for w in winners}
                pool = [e for e in pool if id(e) not in won_ids]

        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _validate_prizes(self, prizes):
        seen = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("Prize name is required.")
            if name in seen:
                raise ValueError(f"Duplicate prize name: {name}")
            seen.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"Quantity of prize '{name}' must be a positive integer.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize '{name}'.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate of prize '{name}' must be a boolean.")

    def _compute_weights(self, pool, weight_rule):
        """Normalized weights: individual metric / total metric."""
        if weight_rule == "equal":
            raw = [1.0] * len(pool)
        elif weight_rule == "score":
            raw = [max(0.0, float(e["score"])) for e in pool]
        else:
            raw = [max(0.0, float(e["tenure"])) for e in pool]
        total = sum(raw)
        if total <= 0.0:
            return [0.0] * len(pool)
        return [r / total for r in raw]

    def _draw_one(self, pool, prize):
        """Draw one prize from the pool. Returns list of winners or None if impossible."""
        name = prize["name"]
        quantity = prize["quantity"]
        weights = self._compute_weights(pool, prize["weight_rule"])
        candidates = [(e, w) for e, w in zip(pool, weights) if w > 0.0]

        if len(candidates) < quantity:
            message = (
                f"Not enough candidates for '{name}': need {quantity}, "
                f"available {len(candidates)}. Draw terminated for this prize."
            )
            self.messages.append(message)
            print(f"WARNING: {message}")
            return None

        timer = threading.Timer(
            WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()
        return selected

    def _a_res_sample(self, candidates, k):
        """
        A-Res (Efraimidis-Spirakis) weighted sampling without replacement.
        Each item gets key = u^(1/w) with u ~ U(0,1]; the k largest keys are chosen.
        Computed in log space as log(u)/w for numerical stability.
        """
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]
