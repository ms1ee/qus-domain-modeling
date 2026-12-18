"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
import time
from datetime import datetime

WEIGHT_RULES = ("equal", "score", "tenure")
SLOW_DRAW_WARNING_SECONDS = 3.0
MIN_POSITIVE_WEIGHT = 1e-300
MIN_UNIFORM = 1e-300
SLOW_DRAW_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Executes multi-prize weighted draws without user input.

    Algorithm: A-Res (Efraimidis & Spirakis). Each candidate i with weight w_i gets
    key = u_i ** (1 / w_i), where u_i ~ U(0, 1); the top-k keys are selected.
    Computed in log-space as log(u_i) / w_i for numerical stability.

    Weights:
      equal  -> every candidate has the same weight.
      score  -> weight inversely proportional to participation points (1 / points),
                normalized over the candidates.
      tenure -> weight = individual tenure / total tenure.

    Repeated-winning exclusion: winners stay in the candidate pool. If a prize does
    not allow repeated wins, employees who already won an earlier prize are excluded
    from that prize's candidates. Within a single prize, every selected winner is
    distinct. A prize is terminated when the eligible candidates are fewer than its
    quantity.
    """

    ALGORITHM = "A-Res"

    def __init__(self, rng=None, warning_seconds=SLOW_DRAW_WARNING_SECONDS):
        # When no generator is injected, the module-level random functions are used
        # so that random.seed() and random-number patching behave as expected.
        self._rng = rng
        self._warning_seconds = warning_seconds
        self.algorithm = self.ALGORITHM
        self.executed_at = None
        self.completed = False
        self.termination_messages = {}

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns {prize name: list of winner employee dicts}. A terminated prize maps to
        an empty list and its message is stored in self.termination_messages.
        """
        self._validate_inputs(employees, prizes)
        self.executed_at = datetime.now()
        self.completed = False
        self.termination_messages = {}

        results = {}
        winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            # Winners remain in the pool; they are excluded only when repeats are disallowed.
            candidates = [
                employee for employee in employees
                if prize["allow_duplicate"] or employee["employee_id"] not in winner_ids
            ]

            if len(candidates) < quantity:
                message = (
                    f"候选人不足：奖项「{name}」需要 {quantity} 人，"
                    f"当前可抽取候选人仅 {len(candidates)} 人，本奖项抽奖已终止。"
                )
                self.termination_messages[name] = message
                print(message)
                results[name] = []
                continue

            winners = self._draw_with_timer(candidates, quantity, prize["weight_rule"])
            for winner in winners:
                winner_ids.add(winner["employee_id"])
            results[name] = winners

        self.completed = True
        return results

    # ------------------------------------------------------------ internals
    @staticmethod
    def _validate_inputs(employees, prizes):
        names = set()
        for prize in prizes:
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            if isinstance(prize["quantity"], bool) or not isinstance(prize["quantity"], int) \
                    or prize["quantity"] <= 0:
                raise ValueError("奖项数量必须为正整数。")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError(f"未知权重规则：{prize['weight_rule']}")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"员工数据缺少字段：{key}")

    def _uniform(self):
        """Return a uniform random number in (0, 1)."""
        generator = self._rng.random if self._rng is not None else random.random
        u = float(generator())
        if u <= 0.0:
            u = MIN_UNIFORM
        elif u >= 1.0:
            u = 1.0 - 1e-16
        return u

    def _draw_with_timer(self, candidates, quantity, weight_rule):
        lock = threading.Lock()
        state = {"shown": False}

        def show_once():
            with lock:
                if state["shown"]:
                    return
                state["shown"] = True
            print(SLOW_DRAW_MESSAGE)

        timer = threading.Timer(self._warning_seconds, show_once)
        timer.daemon = True
        start = time.perf_counter()
        timer.start()
        try:
            winners = self._weighted_sample(candidates, quantity, weight_rule)
        finally:
            timer.cancel()
        elapsed = time.perf_counter() - start
        if elapsed > self._warning_seconds:
            show_once()
        return winners

    def _weighted_sample(self, candidates, quantity, weight_rule):
        weights = self._compute_weights(candidates, weight_rule)
        keys = []
        for weight in weights:
            u = self._uniform()
            # Zero weights get a tiny positive weight instead of -inf so that
            # ties are broken randomly rather than by list position.
            effective = weight if weight > 0.0 else MIN_POSITIVE_WEIGHT
            keys.append(math.log(u) / effective)
        order = sorted(range(len(candidates)), key=lambda i: keys[i], reverse=True)
        return [candidates[i] for i in order[:quantity]]

    @staticmethod
    def _compute_weights(candidates, weight_rule):
        count = len(candidates)
        if weight_rule == "equal":
            return [1.0] * count
        if weight_rule == "score":
            points = [float(e["score"]) for e in candidates]
            positive = [p for p in points if p > 0.0]
            # Employees with zero (or negative) points get the smallest positive
            # reference value so that 1/points stays finite.
            floor = min(positive) if positive else 1.0
            raw = [1.0 / (p if p > 0.0 else floor) for p in points]
        else:
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]
        total = sum(raw)
        if total <= 0.0:
            return [1.0] * count
        return [value / total for value in raw]
