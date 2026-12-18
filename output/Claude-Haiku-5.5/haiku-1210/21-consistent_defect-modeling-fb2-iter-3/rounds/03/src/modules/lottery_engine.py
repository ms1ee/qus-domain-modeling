"""Lottery execution: weighted random sampling with the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    MAX_PRIZES = 5
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self, seed=None):
        # Use a dedicated generator when seeded, otherwise the global random module.
        self._rng = random.Random(seed) if seed is not None else random

    def execute_lottery(self, employees, prizes):
        """
        Draw prizes in the given order.

        Winners always remain in the candidate pool for subsequent prizes, as
        specified by the PRD. Within a single prize, sampling is without
        replacement (A-Res). Returns an ordered dict: prize name -> list of
        winner dicts. Each winner dict is a copy of the original employee dict
        (name, employee_id, score, tenure). If a prize cannot be filled, its
        list is empty.
        """
        self._validate(employees, prizes)
        results = {}
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...")
            pool = self._prepare_pool(employees, prize)
            if len(pool) < quantity:
                print(
                    f"Prompt: not enough candidates for {name} "
                    f"(need {quantity}, available {len(pool)}). "
                    "Draw terminated for this prize."
                )
                results[name] = []
                continue
            results[name] = self._timed_draw(pool, quantity)
        return results

    def _validate(self, employees, prizes) -> None:
        if not isinstance(employees, (list, tuple)):
            raise ValueError("employees must be a list of employee dictionaries.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"employee record is missing key: {key}")
        if not prizes:
            raise ValueError("at least one prize is required.")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"at most {self.MAX_PRIZES} prizes are allowed.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule"):
                if key not in prize:
                    raise ValueError(f"prize record is missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("prize quantity must be a positive integer.")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight_rule: {prize['weight_rule']}")

    def _prepare_pool(self, employees, prize) -> list:
        """
        Build the candidate pool as (employee_copy, weight) pairs.
        Only candidates with a positive weight are included.
        Normalised weights sum to 1 over the pool.
        """
        candidates = [dict(employee) for employee in employees]
        if not candidates:
            return []

        rule = prize["weight_rule"]
        if rule == "equal":
            raw = [1.0] * len(candidates)
        elif rule == "score":
            # Probability inversely proportional to participation points.
            # Points are floored at 1 so that a zero value does not divide by zero.
            raw = [1.0 / max(candidate["score"], 1) for candidate in candidates]
        else:
            # Probability proportional to length of employment.
            raw = [float(max(candidate["tenure"], 0)) for candidate in candidates]

        total = sum(raw)
        if total <= 0:
            return []

        pool = []
        for candidate, value in zip(candidates, raw):
            if value > 0:
                pool.append((candidate, value / total))
        return pool

    def _timed_draw(self, pool, quantity) -> list:
        """Run the weighted draw and print a notice if it takes longer than 3 seconds."""
        notice = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        notice.daemon = True
        notice.start()
        try:
            winners = self._a_res_sample(pool, quantity)
        finally:
            notice.cancel()
        return winners

    def _a_res_sample(self, pool, quantity) -> list:
        """
        A-Res weighted sampling without replacement (Efraimidis & Spirakis).
        Each item gets key u^(1/w) with u ~ U(0,1); the k largest keys are selected.
        Computed in log space: log(u)/w preserves the same ordering.
        Returns copies of the employee dicts with their original keys only.
        """
        keyed = []
        for employee, weight in pool:
            u = self._rng.random()
            if u <= 0.0:
                u = 1e-300
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:quantity]]
