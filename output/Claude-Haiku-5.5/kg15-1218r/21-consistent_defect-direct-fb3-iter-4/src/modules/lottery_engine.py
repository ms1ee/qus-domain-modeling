"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading
import time


class LotteryEngine:
    """Runs multi-prize weighted draws."""

    SLOW_DRAW_THRESHOLD = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    SLOW_DRAW_MESSAGE = "Drawing, please wait..."

    def execute_lottery(self, employees, prizes):
        """Run the draw without user input.

        Returns a dict mapping prize name to the list of winning employees.
        Winners stay in the candidate pool; a prize with allow_duplicate=False
        excludes everyone who already won an earlier prize. If a prize cannot
        be filled, its draw is terminated and an empty list is recorded.
        """
        self._validate_prizes(prizes)
        results: dict = {}
        winner_ids: set = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            selected = self._run_with_wait_notice(
                self._draw_prize, employees, prize, winner_ids
            )
            if selected is None:
                print(f"Not enough candidates left for '{name}'. The draw for this prize was terminated.")
                results[name] = []
                continue
            results[name] = selected
            winner_ids.update(str(emp["employee_id"]) for emp in selected)

        return results

    # ----------------------------------------------------------------- helpers
    def _run_with_wait_notice(self, func, *args):
        """Run a draw, showing the wait message once if it exceeds the threshold."""
        notified = threading.Event()

        def notify():
            if not notified.is_set():
                notified.set()
                print(self.SLOW_DRAW_MESSAGE)

        timer = threading.Timer(self.SLOW_DRAW_THRESHOLD, notify)
        timer.daemon = True
        timer.start()
        start = time.perf_counter()
        try:
            result = func(*args)
        finally:
            timer.cancel()
        elapsed = time.perf_counter() - start
        if elapsed > self.SLOW_DRAW_THRESHOLD:
            notify()
        return result

    def _draw_prize(self, employees, prize, winner_ids):
        allow_duplicate = prize["allow_duplicate"]
        quantity = prize["quantity"]
        candidates = [
            emp for emp in employees
            if allow_duplicate or str(emp["employee_id"]) not in winner_ids
        ]
        if len(candidates) < quantity:
            return None

        weights = self._compute_weights(candidates, prize["weight_rule"])

        # A-Res: key = u^(1/w) with u ~ U(0,1); select the top-k keys.
        # Computed in log domain: key = ln(u) / w, which preserves the ordering
        # and avoids numerical underflow for very small weights.
        keyed = []
        for index, weight in enumerate(weights):
            u = random.random()
            if u <= 0.0:
                u = 1e-300
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)

        return [candidates[index] for _, index in keyed[:quantity]]

    def _compute_weights(self, candidates, rule):
        """Return normalized individual weights for the given rule.

        equal:   every employee has weight 1/N.
        score:   metric = 1/points, weight = metric / sum(metrics).
        tenure:  metric = months employed, weight = metric / sum(metrics).
        """
        if rule not in self.VALID_RULES:
            raise ValueError(f"Invalid weight rule: {rule!r}")

        count = len(candidates)
        if count == 0:
            return []

        if rule == "equal":
            metrics = [1.0] * count
        elif rule == "score":
            # Probability inversely proportional to participation points.
            # Points below 1 are treated as 1 to avoid division by zero.
            metrics = [1.0 / max(float(emp["score"]), 1.0) for emp in candidates]
        else:  # "tenure"
            metrics = [max(float(emp["tenure"]), 0.0) for emp in candidates]

        total = sum(metrics)
        if total <= 0:
            metrics = [1.0] * count
            total = float(count)
        # Individual weight = individual metric value / total metric value
        return [max(m / total, 1e-12) for m in metrics]

    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError(f"Invalid or duplicate prize name: {name!r}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"Prize '{name}' quantity must be a positive integer")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"Prize '{name}' has invalid weight rule")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"Prize '{name}' allow_duplicate must be a boolean")
