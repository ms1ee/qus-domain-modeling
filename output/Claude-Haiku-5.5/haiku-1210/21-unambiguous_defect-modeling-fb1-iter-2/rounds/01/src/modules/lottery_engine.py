"""Weighted random sampling lottery engine (A-Res algorithm)."""

import math
import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
LONG_DRAW_SECONDS = 3.0
MAX_PRIZES = 5


class LotteryEngine:
    """Executes prize draws without user input."""

    def __init__(self):
        self.algorithm = "A-Res"
        self.started_at = None
        self.completed = False
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: dicts with keys name, employee_id, score, tenure.
        prizes: dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns: dict mapping prize name to the list of winning employee dicts.

        Repeat rules:
        - A prize with allow_duplicate=False never awards anyone who has already
          won any prize in this draw.
        - Winners of a prize with allow_duplicate=False are removed from the
          candidate pool for all subsequent prizes.
        """
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()
        self.completed = False

        pool = list(employees)
        results = {}
        all_winner_ids = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            if prize["allow_duplicate"]:
                candidates_pool = pool
            else:
                candidates_pool = [
                    emp for emp in pool if emp["employee_id"] not in all_winner_ids
                ]

            winners = self._run_single_draw(candidates_pool, prize)
            if winners is None:
                print(
                    f"Not enough eligible candidates for {name}; "
                    "the draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = winners
            won_ids = {emp["employee_id"] for emp in winners}
            all_winner_ids.update(won_ids)
            if not prize["allow_duplicate"]:
                pool = [emp for emp in pool if emp["employee_id"] not in won_ids]

        self.completed = True
        return results

    # ------------------------------------------------------------------
    # Draw internals
    # ------------------------------------------------------------------
    def _run_single_draw(self, pool, prize):
        timer = threading.Timer(LONG_DRAW_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            weights = self._compute_weights(pool, prize["weight_rule"])
            candidates = [(emp, w) for emp, w in zip(pool, weights) if w > 0]
            if len(candidates) < prize["quantity"]:
                return None
            return self._a_res_sample(candidates, prize["quantity"])
        finally:
            timer.cancel()

    @staticmethod
    def _compute_weights(pool, weight_rule):
        """Normalized weights: individual value / total value."""
        if weight_rule == "equal":
            return [1.0] * len(pool)
        key = "score" if weight_rule == "score" else "tenure"
        values = [float(emp[key]) for emp in pool]
        total = sum(values)
        if total <= 0:
            return [0.0] * len(pool)
        return [v / total for v in values]

    def _a_res_sample(self, candidates, k):
        """Efficient Weighted Random Sampling without replacement (A-Res).

        Each item gets key = u ** (1 / w) with u uniform in (0, 1].
        The k items with the largest keys are selected. The logarithm
        log(u) / w is used for numerical stability (same ordering).
        """
        keyed = []
        for emp, weight in candidates:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:k]]

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("员工名单为空，无法抽奖")
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"员工记录缺少字段：{key}")
            if float(emp["score"]) < 0 or float(emp["tenure"]) < 0:
                raise ValueError("参与积分和工龄不能为负数")
        if not prizes:
            raise ValueError("未配置任何奖项")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"奖项数量不能超过 {MAX_PRIZES} 个")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项缺少字段：{key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("奖项数量必须为正整数")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError("权重规则必须为 equal、score 或 tenure")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("是否允许重复中奖必须为布尔值")
