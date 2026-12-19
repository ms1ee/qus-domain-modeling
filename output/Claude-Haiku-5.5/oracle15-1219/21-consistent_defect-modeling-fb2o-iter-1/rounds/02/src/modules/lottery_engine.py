"""Lottery engine: weighted random sampling with the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Executes multi-prize draws without user input."""

    ALGORITHM = "A-Res"
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        self.algorithm = self.ALGORITHM
        self.started_at = None
        self.completed_at = None

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winner employee dicts.

        Winners remain in the candidate pool. A person who already won is only
        eligible for later prizes whose allow_duplicate flag is True.
        """
        self.started_at = datetime.now()
        results = {}
        drawn_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [
                emp for emp in employees
                if allow_duplicate or emp["employee_id"] not in drawn_ids
            ]
            if len(candidates) < quantity:
                print(
                    f"[提示] 候选人不足（需要 {quantity} 人，剩余 {len(candidates)} 人），"
                    f"奖项「{name}」抽取终止。"
                )
                results[name] = []
                continue

            timer = threading.Timer(
                self.WAIT_THRESHOLD_SECONDS,
                lambda: print("Drawing, please wait..."),
            )
            timer.daemon = True
            timer.start()
            try:
                winners = self._weighted_sample(candidates, quantity, rule)
            finally:
                timer.cancel()

            for winner in winners:
                drawn_ids.add(winner["employee_id"])
            results[name] = winners

        self.completed_at = datetime.now()
        print("Lottery draw completed.")
        return results

    def _weighted_sample(self, candidates, quantity, rule):
        """Select `quantity` distinct candidates using A-Res keys u^(1/w).

        Candidates with zero weight have selection probability 0; they are used
        only when there are not enough candidates with positive weight.
        """
        weights = self._compute_weights(candidates, rule)
        positive = []
        zero = []
        for emp, weight in zip(candidates, weights):
            if weight > 0:
                u = 1.0 - random.random()  # (0, 1]
                # log(u)/w is monotonic with u^(1/w); larger is better.
                positive.append((math.log(u) / weight, emp))
            else:
                zero.append(emp)

        positive.sort(key=lambda item: item[0], reverse=True)
        selected = [emp for _, emp in positive[:quantity]]
        if len(selected) < quantity:
            random.shuffle(zero)
            selected.extend(zero[: quantity - len(selected)])
        return selected

    def _compute_weights(self, candidates, rule):
        """Compute normalized weights: individual metric value / total metric value."""
        count = len(candidates)
        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            # Probability inversely proportional to participation points.
            # Points below 1 are treated as 1 so the metric 1/points is always defined.
            raw = [1.0 / max(int(emp["score"]), 1) for emp in candidates]
        elif rule == "tenure":
            # Probability proportional to length of employment.
            raw = [float(max(0, emp["tenure"])) for emp in candidates]
        else:
            raise ValueError(f"未知的权重规则：{rule}")

        total = sum(raw)
        if total <= 0:
            return [1.0 / count] * count
        return [value / total for value in raw]
