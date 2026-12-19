"""Weighted random sampling lottery engine using the A-Res algorithm."""
import math
import random
import threading
from datetime import datetime

WAIT_NOTICE_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."

# Weight functions. Individual weight = individual metric / total metric, which
# is proportional to the raw metric; A-Res only needs the relative weights.
WEIGHT_FUNCTIONS = {
    "equal": lambda emp: 1.0,
    "score": lambda emp: float(emp["score"]),
    "tenure": lambda emp: float(emp["tenure"]),
}


class LotteryEngine:
    """Runs prize draws in order without any user interaction."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.executed_at = None
        self.status = "NOT_STARTED"

    def execute_lottery(self, employees, prizes):
        """Draw every prize in list order.

        Returns a dict mapping prize name to the list of winning employee dicts.
        A prize whose candidate pool is too small is terminated and maps to [].
        """
        self.executed_at = datetime.now()
        self.status = "RUNNING"
        results = {}
        already_won = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            rule = prize["weight_rule"]
            if rule not in WEIGHT_FUNCTIONS:
                raise ValueError(f"Unknown weight rule: {rule}")
            print(f"Drawing {name} ({position}/{total})...", flush=True)
            pool = self._candidate_pool(employees, prize, already_won)
            quantity = int(prize["quantity"])
            if len(pool) < quantity:
                print(f"Draw for '{name}' terminated: need {quantity} winner(s) "
                      f"but only {len(pool)} candidate(s) are available.", flush=True)
                results[name] = []
                continue
            weight_fn = WEIGHT_FUNCTIONS[rule]
            weights = [weight_fn(emp) for emp in pool]
            winners = self._timed_draw(pool, weights, quantity)
            results[name] = winners
            for winner in winners:
                already_won.add(winner["employee_id"])
        self.status = "COMPLETED"
        return results

    def _candidate_pool(self, employees, prize, already_won):
        allow_repeat = bool(prize.get("allow_duplicate", False))
        weight_fn = WEIGHT_FUNCTIONS[prize["weight_rule"]]
        pool = []
        for emp in employees:
            if not allow_repeat and emp["employee_id"] in already_won:
                continue
            if weight_fn(emp) <= 0:
                continue
            pool.append(emp)
        return pool

    def _timed_draw(self, pool, weights, quantity):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, lambda: print(WAIT_MESSAGE, flush=True))
        timer.daemon = True
        timer.start()
        try:
            return self.a_res_sample(pool, weights, quantity)
        finally:
            timer.cancel()

    def a_res_sample(self, items, weights, k):
        """A-Res weighted sampling without replacement.

        Each item gets key u^(1/w) with u ~ U(0,1); the k largest keys are selected.
        The logarithm log(u)/w is used for numerical stability (same ordering).
        """
        keyed = []
        for item, weight in zip(items, weights):
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, item))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in keyed[:k]]
