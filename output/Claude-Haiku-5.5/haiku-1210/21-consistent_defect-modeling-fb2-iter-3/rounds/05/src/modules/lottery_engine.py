"""Lottery execution: weighted random sampling with the A-Res algorithm."""

import math
import random
import threading
import time


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    MAX_PRIZES = 5
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_NOTICE_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, seed=None):
        # A dedicated generator when seeded; otherwise the global random module,
        # resolved at call time so that patches/seeding of `random` take effect.
        self._seed = seed
        self._rng = random.Random(seed) if seed is not None else None

    def _uniform(self) -> float:
        """Return a uniform random number in [0, 1)."""
        if self._rng is not None:
            return self._rng.random()
        return random.random()

    def execute_lottery(self, employees, prizes):
        """
        Draw prizes in the given order.

        Within a prize, sampling is without replacement (A-Res). Employees who
        already won an earlier prize are excluded from later prizes whose
        allow_duplicate flag is False. Prizes with allow_duplicate True keep
        all employees in the candidate pool.

        Returns an ordered dict: prize name -> list of winner dicts. Each winner
        dict is a copy of the original employee dict (name, employee_id, score,
        tenure). If a prize cannot be filled, its list is empty.
        """
        self._validate(employees, prizes)
        results = {}
        winner_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...")
            pool = self._prepare_pool(employees, prize, winner_ids)
            if len(pool) < quantity:
                print(
                    f"Prompt: not enough candidates for {name} "
                    f"(need {quantity}, available {len(pool)}). "
                    "Draw terminated for this prize."
                )
                results[name] = []
                continue
            winners = self._timed_draw(pool, quantity)
            results[name] = winners
            winner_ids.update(winner["employee_id"] for winner in winners)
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

    def _prepare_pool(self, employees, prize, winner_ids) -> list:
        """
        Build the candidate pool as (employee_copy, weight) pairs, in input order.
        Only candidates with a positive weight are included.
        Normalised weights sum to 1 over the pool.
        """
        allow_duplicate = bool(prize.get("allow_duplicate", False))
        candidates = []
        for employee in employees:
            if not allow_duplicate and employee["employee_id"] in winner_ids:
                continue
            candidates.append(dict(employee))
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
        """
        Run the weighted draw. Shows the wait message once if the draw is still
        running after 3 seconds, or if the measured draw time exceeds 3 seconds.
        """
        lock = threading.Lock()
        notified = {"done": False}

        def notify():
            with lock:
                if not notified["done"]:
                    notified["done"] = True
                    print(self.WAIT_MESSAGE)

        notice = threading.Timer(self.WAIT_NOTICE_SECONDS, notify)
        notice.daemon = True

        start = time.perf_counter()
        notice.start()
        try:
            winners = self._a_res_sample(pool, quantity)
        finally:
            notice.cancel()
        elapsed = time.perf_counter() - start

        if elapsed > self.WAIT_NOTICE_SECONDS:
            notify()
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
            u = self._uniform()
            if u <= 0.0:
                u = 1e-300
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:quantity]]
