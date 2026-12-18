"""Weighted random sampling lottery engine (A-Res algorithm)."""

import heapq
import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Executes multi-prize weighted draws without user interaction."""

    def __init__(self, seed=None):
        # Without an explicit seed, use the global random module so that
        # random.seed() / random.random() patches apply to draws.
        self._rng = random.Random(seed) if seed is not None else random

    def execute_lottery(self, employees, prizes) -> dict:
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule,
                allow_duplicate.
        Returns a dict mapping prize name to the list of winning employees.
        A prize that cannot be filled maps to an empty list.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...", flush=True)
            winners = self._draw_with_wait_notice(pool, prize)
            if winners is None:
                available = len(self._eligible(pool, prize["weight_rule"]))
                print(
                    f"Not enough candidates for {name}: need {prize['quantity']}, "
                    f"only {available} available. The draw for this prize is terminated.",
                    flush=True,
                )
                results[name] = []
                continue
            results[name] = winners
            if not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]
        return results

    # ------------------------------------------------------------ validation
    def _validate_prizes(self, prizes) -> None:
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
                raise ValueError(f"Invalid quantity for prize {name}.")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule for prize {name}.")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"allow_duplicate must be bool for prize {name}.")

    # --------------------------------------------------------------- drawing
    def _draw_with_wait_notice(self, pool, prize):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._draw_prize(pool, prize)
        finally:
            timer.cancel()

    def _notify_wait(self) -> None:
        print("Drawing, please wait...", flush=True)

    def _weight(self, employee: dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _eligible(self, pool, rule: str) -> list:
        """Return (employee, weight) pairs with positive weight."""
        candidates = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((employee, weight))
        return candidates

    def _random_key(self, weight: float) -> float:
        """A-Res key: log(u^(1/w)) = log(u) / w, where u is uniform in (0, 1]."""
        u = self._rng.random()
        while u <= 0.0:
            u = self._rng.random()
        return math.log(u) / weight

    def _draw_prize(self, pool, prize):
        """Select winners with A-Res. Returns None if candidates are insufficient."""
        quantity = prize["quantity"]
        candidates = self._eligible(pool, prize["weight_rule"])
        if len(candidates) < quantity:
            return None
        keyed = [
            (self._random_key(weight), index)
            for index, (_, weight) in enumerate(candidates)
        ]
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [candidates[index][0] for _, index in top]
