"""Weighted random sampling lottery engine (A-Res algorithm)."""

import heapq
import math
import random
import threading
import time
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize draws without any user interaction."""

    WAIT_THRESHOLD_SECONDS = 3.0
    MIN_WEIGHT = 1e-12
    ORDINAL_LABELS = ["First Prize", "Second Prize", "Third Prize", "Fourth Prize", "Fifth Prize"]
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.draw_id = None
        self.algorithm = "A-Res"
        self.started_at = None
        self.duration_ms = 0
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule,
                allow_duplicate (defaults to False when absent).

        Returns a dict mapping prize name -> list of winning employee dicts.
        Winners stay in the candidate pool. A previous winner may only be
        drawn again for a prize that allows repeated wins. If a prize has
        not enough candidates, its draw is terminated and it receives no
        winners.
        """
        employees = list(employees or [])
        prizes = list(prizes or [])
        self._validate_prizes(prizes)

        self.started_at = datetime.now()
        self.draw_id = f"DRAW-{self.started_at:%Y%m%d%H%M%S}"
        start = time.perf_counter()

        results = {}
        won_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes):
            label = self._prize_label(index, prize["name"])
            print(f"Drawing {label} ({index + 1}/{total})...")

            quantity = int(prize["quantity"])
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            candidates = [
                emp for emp in employees
                if allow_duplicate or emp["employee_id"] not in won_ids
            ]

            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {label}: need {quantity}, "
                    f"have {len(candidates)}. The draw for this prize is terminated."
                )
                results[prize["name"]] = []
                continue

            winners = self._draw_with_progress(candidates, quantity, prize["weight_rule"])
            results[prize["name"]] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        self.duration_ms = int((time.perf_counter() - start) * 1000)
        return results

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _validate_prizes(self, prizes):
        for prize in prizes:
            if "name" not in prize or "quantity" not in prize or "weight_rule" not in prize:
                raise ValueError("Prize must contain name, quantity and weight_rule")
            try:
                quantity = int(prize["quantity"])
            except (TypeError, ValueError):
                raise ValueError("Prize quantity must be a positive integer")
            if quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")

    def _prize_label(self, index, name):
        if index < len(self.ORDINAL_LABELS):
            return self.ORDINAL_LABELS[index]
        return name

    def _draw_with_progress(self, candidates, quantity, rule):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, quantity, rule)
        finally:
            timer.cancel()

    def _weighted_sample(self, candidates, k, rule):
        """A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) with u ~ U(0,1]; the k largest keys win.
        The log form log(u)/w is used for numerical stability.
        """
        weights = self._compute_weights(candidates, rule)
        keyed = []
        for index, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # in (0, 1]
            keyed.append((math.log(u) / weight, index))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [candidates[index] for _, index in top]

    def _compute_weights(self, candidates, rule):
        if rule == "equal":
            raw = [1.0 for _ in candidates]
        elif rule == "score":
            # Probability inversely proportional to participation points.
            # Points below 1 are floored at 1 so the weight stays finite.
            raw = [1.0 / max(float(emp["score"]), 1.0) for emp in candidates]
        elif rule == "tenure":
            # Probability proportional to length of employment.
            raw = [float(max(emp["tenure"], 0)) for emp in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(raw)
        if total <= 0:
            raw = [1.0 for _ in candidates]
            total = float(len(candidates))
        # Normalise so that weight = individual metric / total metric.
        return [max(w / total, self.MIN_WEIGHT) for w in raw]
