"""Weighted random sampling draw engine (A-Res algorithm)."""

import math
import random
import threading
from datetime import datetime


VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_NOTICE_SECONDS = 3.0


class LotteryEngine:
    """Runs the lottery without user input.

    Employee dict keys: name, employee_id, score, tenure.
    Prize dict keys: name, quantity, weight_rule, allow_duplicate.

    Candidate rules: a prize with allow_duplicate False excludes everyone who has already
    won an earlier prize; a prize with allow_duplicate True keeps all employees in the pool.
    Winners are never removed from the employee list itself.
    """

    def __init__(self):
        self.algorithm = "A-Res (weighted random sampling)"
        self.started_at = None
        self.completed_at = None
        self.status = "NOT_STARTED"
        self.wait_notice_seconds = WAIT_NOTICE_SECONDS

    def execute_lottery(self, employees, prizes):
        self._validate_prizes(prizes)
        self.started_at = datetime.now()
        self.status = "RUNNING"
        results = {}
        drawn_ids = set()
        total = len(prizes)
        try:
            for position, prize in enumerate(prizes, start=1):
                print(f"Drawing {prize['name']} ({position}/{total})...", flush=True)
                winners = self._draw_prize(employees, prize, drawn_ids)
                results[prize["name"]] = winners
                for winner in winners:
                    drawn_ids.add(winner["employee_id"])
            self.status = "COMPLETED"
        except Exception:
            self.status = "FAILED"
            raise
        finally:
            self.completed_at = datetime.now()
        return results

    def compute_weights(self, employees, rule):
        """Normalized weights: individual metric value / total metric value.

        equal: every employee has metric 1.
        score: metric inversely proportional to participation points (1 / points).
               If any employee has zero points, 1 / (points + 1) is used instead.
        tenure: metric proportional to length of employment (months).
        """
        n = len(employees)
        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            points = [max(int(e["score"]), 0) for e in employees]
            if n and all(p > 0 for p in points):
                metrics = [1.0 / p for p in points]
            else:
                metrics = [1.0 / (p + 1) for p in points]
        elif rule == "tenure":
            metrics = [float(max(int(e["tenure"]), 0)) for e in employees]
        else:
            raise ValueError(f"Unknown weight rule: {rule}")

        total = sum(metrics)
        if total <= 0:
            metrics = [1.0] * n
            total = float(n)
        return [m / total for m in metrics]

    def _draw_prize(self, employees, prize, drawn_ids):
        name = prize["name"]
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        allow_duplicate = prize["allow_duplicate"]

        if allow_duplicate:
            pool = list(employees)
        else:
            pool = [e for e in employees if e["employee_id"] not in drawn_ids]

        if len(pool) < quantity:
            print(
                f"Not enough candidates for {name}: need {quantity}, available {len(pool)}. "
                f"Draw terminated for this prize."
            )
            return []

        timer = threading.Timer(self.wait_notice_seconds, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            weights = self.compute_weights(pool, rule)
            winners = self._a_res_sample(pool, weights, quantity)
        finally:
            timer.cancel()

        if len(winners) < quantity:
            print(
                f"Not enough candidates for {name}: drew {len(winners)} of {quantity}. "
                f"Draw terminated for this prize."
            )
            return []

        print(f"{name}: {len(winners)} winner(s) drawn.", flush=True)
        return winners

    def _a_res_sample(self, candidates, weights, k):
        """A-Res: key = u^(1/w); keep the k largest keys. Computed as log(u)/w for stability.

        Candidates with zero weight cannot receive an A-Res key. They are only used to fill
        remaining seats, in uniformly random order, if fewer than k positive-weight candidates exist.
        """
        keyed = []
        zero_weight = []
        for index, weight in enumerate(weights):
            if weight <= 0:
                zero_weight.append(index)
                continue
            u = 1.0 - random.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        chosen = [index for _, index in keyed[:k]]

        if len(chosen) < k and zero_weight:
            random.shuffle(zero_weight)
            chosen.extend(zero_weight[: k - len(chosen)])

        return [candidates[index] for index in chosen]

    def _notify_wait(self):
        print("Drawing, please wait...", flush=True)

    def _validate_prizes(self, prizes):
        if not prizes:
            raise ValueError("At least one prize is required.")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"Prize is missing key: {key}")
            if prize["name"] in names:
                raise ValueError(f"Duplicate prize name: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("Prize quantity must be a positive integer.")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError(f"Invalid weight rule: {prize['weight_rule']}")
