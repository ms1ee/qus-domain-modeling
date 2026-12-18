"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import math
import random
import sys
import threading
import time


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, rng=None):
        """Create the engine.

        rng may be None (use the module-level random functions), an object with
        a random() method (such as random.Random or the random module), or a
        callable returning uniform numbers.
        """
        self._rng = rng

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule", "allow_duplicate".

        Winners remain in the candidate pool for subsequent prizes when repeated
        wins are allowed. When a prize does not allow repeated wins, anyone who
        already won an earlier prize is automatically excluded from its pool.
        Within a single prize each person is selected at most once. If the pool
        has fewer people than the number of items, the draw for that prize is
        terminated and it receives an empty list.

        Returns a dict mapping prize name to the list of winning employees.
        """
        results = {}
        winner_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            print(f"Drawing {name} ({index}/{total})...")

            if allow_duplicate:
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in winner_ids]

            if quantity <= 0 or len(pool) < quantity:
                print(f"Not enough candidates for {name}: need {quantity}, "
                      f"available {len(pool)}. Draw for this prize is terminated.")
                results[name] = []
                continue

            weights = self.compute_weights(pool, prize["weight_rule"])
            candidates = list(zip(pool, weights))
            selected = self._draw_with_notice(candidates, quantity)
            results[name] = list(selected)
            for employee in selected:
                winner_ids.add(employee["employee_id"])
        return results

    def compute_weights(self, pool, weight_rule):
        """Compute normalized weights (metric value / total metric value).

        If every metric is zero, all candidates receive equal weights so that
        the draw can still proceed.
        """
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError(f"unknown weight rule: {weight_rule}")
        count = len(pool)
        if count == 0:
            return []
        if weight_rule == "equal":
            metrics = [1.0] * count
        elif weight_rule == "score":
            # Probability inversely proportional to participation points.
            # Points below 1 are treated as 1 to avoid division by zero.
            metrics = [1.0 / max(float(e["score"]), 1.0) for e in pool]
        else:
            # Probability proportional to length of employment.
            metrics = [max(0.0, float(e["tenure"])) for e in pool]
        total = sum(metrics)
        if total <= 0:
            return [1.0 / count] * count
        return [m / total for m in metrics]

    def _draw_with_notice(self, candidates, quantity):
        """Perform the draw, showing a wait notice if it takes over 3 seconds.

        The notice is printed once: either by a background timer while the draw
        is still running, or after the draw if its measured duration exceeded
        the threshold.
        """
        notified = threading.Event()
        lock = threading.Lock()

        def notify():
            with lock:
                if not notified.is_set():
                    notified.set()
                    print(self.WAIT_MESSAGE)

        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, notify)
        timer.daemon = True
        start = time.time()
        timer.start()
        try:
            selected = self._a_res(candidates, quantity)
        finally:
            timer.cancel()
        elapsed = time.time() - start
        if elapsed > self.WAIT_NOTICE_SECONDS:
            notify()
        return selected

    def _next_uniform(self):
        """Uniform random number in (0, 1)."""
        rng = self._rng
        if rng is None:
            u = random.random()
        elif hasattr(rng, "random"):
            u = rng.random()
        elif callable(rng):
            u = rng()
        else:
            raise TypeError("rng must provide random() or be callable")
        u = float(u)
        if u <= 0.0:
            u = sys.float_info.min
        elif u >= 1.0:
            u = 1.0 - sys.float_info.epsilon / 2
        return u

    def _a_res(self, candidates, quantity):
        """Efraimidis-Spirakis A-Res: key = ln(u) / w, keep the k largest keys.

        Equivalent to the key u^(1/w) with the k largest values. Candidates with
        zero weight receive a tiny positive weight, so they are selected only
        after all positively weighted candidates.
        """
        keyed = []
        for position, (employee, weight) in enumerate(candidates):
            u = self._next_uniform()
            w = max(float(weight), sys.float_info.min)
            key = math.log(u) / w
            keyed.append((key, position, employee))
        keyed.sort(key=lambda item: (-item[0], item[1]))
        return [employee for _, _, employee in keyed[:quantity]]
