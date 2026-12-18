"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import heapq
import math
import random
import threading
import time


class LotteryEngine:
    """Runs prize draws in order without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")
    MIN_WEIGHT = 1e-12
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw every prize in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns an ordered dict mapping prize name -> list of winning employee dicts.

        Winners always stay in the candidate pool. A person who has already won a
        prize is excluded only from prizes whose allow_duplicate is False; prizes
        with allow_duplicate True may include previous winners.
        Within one prize, each employee can win at most once.
        """
        results = {}
        already_won = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = self._validate_quantity(name, prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])
            if rule not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {rule}")

            print(f"Drawing {name} ({index}/{total})...", flush=True)
            candidates = [
                e for e in employees
                if allow_duplicate or e["employee_id"] not in already_won
            ]
            if len(candidates) < quantity:
                print(
                    f"Warning: not enough candidates for {name} "
                    f"(required {quantity}, available {len(candidates)}). "
                    f"Draw for this prize has been terminated.",
                    flush=True,
                )
                results[name] = []
                continue

            winners = self._timed_draw(candidates, quantity, rule)
            results[name] = winners
            already_won.update(w["employee_id"] for w in winners)
        return results

    @staticmethod
    def _validate_quantity(name, quantity):
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError(f"Prize '{name}' must have a positive integer quantity.")
        return quantity

    def _timed_draw(self, candidates, quantity, rule):
        """Run one draw, showing the wait message if the draw exceeds the threshold."""
        notice_lock = threading.Lock()
        notice_state = {"shown": False}

        def show_wait_message():
            with notice_lock:
                if not notice_state["shown"]:
                    notice_state["shown"] = True
                    print(self.WAIT_MESSAGE, flush=True)

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, show_wait_message)
        timer.daemon = True
        start = time.monotonic()
        timer.start()
        try:
            winners = self._weighted_sample(candidates, quantity, rule)
        finally:
            timer.cancel()
        elapsed = time.monotonic() - start
        if elapsed > self.WAIT_THRESHOLD_SECONDS:
            show_wait_message()
        return winners

    def _weighted_sample(self, candidates, quantity, rule):
        """A-Res: key = u^(1/w) for u ~ U(0,1); select the k largest keys.

        Computed in log space as ln(u)/w, which preserves the ordering and avoids underflow.
        """
        weights = self.compute_weights(candidates, rule)
        keys = []
        for weight in weights:
            u = 1.0 - self._rng.random()  # (0, 1]
            keys.append(math.log(u) / weight)
        top_indices = heapq.nlargest(quantity, range(len(candidates)), key=lambda i: keys[i])
        return [dict(candidates[i]) for i in top_indices]

    def compute_weights(self, candidates, rule):
        """Normalized sampling weights for the candidates under the given rule.

        equal:  every employee has the same weight.
        score:  weight proportional to 1 / points (points below 1 are treated as 1).
        tenure: weight = tenure / total tenure.
        """
        n = len(candidates)
        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            metrics = [1.0 / max(e["score"], 1) for e in candidates]
        elif rule == "tenure":
            metrics = [float(max(e["tenure"], 0)) for e in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(metrics)
        if total <= 0:
            return [1.0 / n] * n
        return [max(m / total, self.MIN_WEIGHT) for m in metrics]
