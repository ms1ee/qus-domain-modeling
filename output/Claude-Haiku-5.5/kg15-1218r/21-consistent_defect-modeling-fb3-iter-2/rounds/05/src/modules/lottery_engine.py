"""Weighted random sampling lottery engine (A-Res algorithm)."""

import math
import random
import threading
import time
from datetime import datetime


VALID_WEIGHT_RULES = ("equal", "score", "tenure")
LONG_DRAW_THRESHOLD_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Executes multi-prize draws without any user input."""

    def __init__(self):
        self.draw_id = None
        self.started_at = None
        self.status = "idle"
        self.warnings = []

    def execute_lottery(self, employees, prizes):
        """
        Run the draw in prize order.
        Returns dict: prize name -> list of winning employee dicts.

        Winners always remain in the candidate pool (they are never removed).
        A prize with allow_duplicate=False automatically excludes employees
        who already won an earlier prize; a prize with allow_duplicate=True
        does not exclude them. Within one prize, nobody is selected twice.
        """
        self._validate(employees, prizes)

        self.started_at = datetime.now()
        self.draw_id = "DRAW_" + self.started_at.strftime("%Y%m%d_%H%M%S")
        self.status = "running"
        self.warnings = []

        results = {}
        won_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...", flush=True)

            allow_duplicate = bool(prize["allow_duplicate"])
            candidates = [
                employee
                for employee in employees
                if allow_duplicate or employee["employee_id"] not in won_ids
            ]
            quantity = prize["quantity"]

            if len(candidates) < quantity:
                message = (
                    f"Not enough candidates for '{name}': need {quantity}, "
                    f"have {len(candidates)}. Draw for this prize terminated."
                )
                print(message, flush=True)
                self.warnings.append(message)
                results[name] = []
                continue

            weights = self._compute_weights(candidates, prize["weight_rule"])
            winners = self._draw_with_progress(candidates, quantity, weights)
            results[name] = winners
            won_ids.update(winner["employee_id"] for winner in winners)

        self.status = "completed"
        return results

    # ------------------------------------------------------------------ #
    # Sampling
    # ------------------------------------------------------------------ #
    def _draw_with_progress(self, candidates, quantity, weights):
        """
        Perform one weighted draw. Shows WAIT_MESSAGE once if the draw takes
        longer than LONG_DRAW_THRESHOLD_SECONDS: a background timer reports it
        while the draw is still running, and an elapsed-time check reports it
        after the draw if the timer did not fire in time.
        """
        lock = threading.Lock()
        notified = [False]

        def notify():
            with lock:
                if not notified[0]:
                    notified[0] = True
                    print(WAIT_MESSAGE, flush=True)

        timer = threading.Timer(LONG_DRAW_THRESHOLD_SECONDS, notify)
        timer.daemon = True
        start = time.time()
        timer.start()
        try:
            winners = self.weighted_sample_without_replacement(candidates, quantity, weights)
        finally:
            timer.cancel()

        elapsed = time.time() - start
        if elapsed > LONG_DRAW_THRESHOLD_SECONDS:
            notify()
        return winners

    @staticmethod
    def weighted_sample_without_replacement(candidates, k, weights):
        """
        A-Res (Efraimidis & Spirakis): for each item with weight w > 0 draw
        u ~ U(0, 1] and compute key = u ** (1 / w); keep the k items with the
        largest keys. Computed in log space to avoid floating-point underflow:
        ln(key) = ln(u) / w, which preserves the ordering exactly.
        Items with zero weight are ranked last.
        """
        keyed = []
        for candidate, weight in zip(candidates, weights):
            if weight > 0:
                u = 1.0 - random.random()  # in (0, 1]
                key = math.log(u) / weight
            else:
                key = -math.inf
            keyed.append((key, candidate))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(candidate) for _, candidate in keyed[:k]]

    @staticmethod
    def _compute_weights(candidates, weight_rule):
        """
        Individual weight = individual metric value / total metric value.
          equal:  metric = 1 for everyone (uniform)
          score:  metric = 1 / participation points (inversely proportional)
          tenure: metric = length of employment in months
        """
        count = len(candidates)
        if weight_rule == "equal":
            metrics = [1.0] * count
        elif weight_rule == "score":
            points = [float(c["score"]) for c in candidates]
            if all(p > 0 for p in points):
                metrics = [1.0 / p for p in points]
            else:
                metrics = [1.0 / (p + 1.0) for p in points]
        elif weight_rule == "tenure":
            metrics = [max(float(c["tenure"]), 0.0) for c in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        total = sum(metrics)
        if total <= 0:
            return [1.0 / count] * count
        return [metric / total for metric in metrics]

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _validate(employees, prizes):
        if not employees:
            raise ValueError("Employee list is empty.")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"Employee record missing key: {key}")
        if not prizes:
            raise ValueError("No prizes configured.")
        if len(prizes) > 5:
            raise ValueError("A maximum of 5 prizes is allowed.")

        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
