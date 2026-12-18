"""Weighted random sampling lottery engine based on the A-Res algorithm."""
import math
import random
import sys
import threading
from datetime import datetime


class LotteryEngine:
    """Runs the lottery without user input using Efraimidis-Spirakis A-Res sampling."""

    ALGORITHM_NAME = "A-Res"
    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self.algorithm_name = self.ALGORITHM_NAME
        self.status = "idle"
        self.started_at = None
        self.completed_at = None
        self.draw_timeout_warning_shown = False
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order. Returns {prize name: [employee, ...]}."""
        self._validate_prizes(prizes)
        self.started_at = datetime.now()
        self.completed_at = None
        self.status = "running"
        self.draw_timeout_warning_shown = False
        pool = list(employees)
        results = {}
        total = len(prizes)
        try:
            for index, prize in enumerate(prizes, start=1):
                name = prize["name"]
                quantity = int(prize["quantity"])
                print(f"Drawing {name} ({index}/{total})...")
                if len(pool) < quantity:
                    print(
                        f"Warning: not enough candidates for '{name}' "
                        f"(required {quantity}, remaining {len(pool)}). "
                        "The draw for this prize is terminated."
                    )
                    results[name] = []
                    continue
                winners = self._timed_draw(pool, prize)
                results[name] = winners
                if not prize["allow_duplicate"]:
                    won_ids = {w["employee_id"] for w in winners}
                    pool = [e for e in pool if e["employee_id"] not in won_ids]
            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        finally:
            self.completed_at = datetime.now()
        return results

    def _timed_draw(self, pool, prize):
        """Run one prize draw and print a wait notice if it takes too long."""
        done = threading.Event()

        def notify():
            if not done.is_set():
                self.draw_timeout_warning_shown = True
                print("Drawing, please wait...")

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, notify)
        timer.daemon = True
        timer.start()
        try:
            winners = self.draw_prize(pool, prize)
        finally:
            done.set()
            timer.cancel()
        return winners

    def draw_prize(self, candidates, prize):
        """
        Weighted sampling without replacement (A-Res).
        Each candidate gets key = u^(1/w) with u ~ U(0,1); the top-k keys win.
        Computed in log space as ln(u)/w for numerical stability (same ordering).
        Weights are proportional to the metric (normalised weight = metric / total).
        """
        quantity = int(prize["quantity"])
        weights = [self._weight(e, prize["weight_rule"]) for e in candidates]
        positive_count = sum(1 for w in weights if w > 0)
        if positive_count < quantity:
            print(
                "Note: fewer candidates with positive weight than needed; "
                "uniform weighting is applied for this prize."
            )
            weights = [1.0] * len(candidates)
        keyed = []
        for employee, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = self._rng.random()
            if u <= 0.0:
                u = sys.float_info.min
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(max(0, employee["score"]))
        if weight_rule == "tenure":
            return float(max(0, employee["tenure"]))
        raise ValueError(f"Unknown weight rule: {weight_rule}")

    def _validate_prizes(self, prizes):
        required = ("name", "quantity", "weight_rule", "allow_duplicate")
        for prize in prizes:
            for key in required:
                if key not in prize:
                    raise ValueError(f"Prize is missing key: {key}")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"Unknown weight rule: {prize['weight_rule']}")
