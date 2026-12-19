"""Weighted random sampling lottery engine using the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs multi-prize draws without user input.

    Employee dict keys: name, employee_id, score, tenure.
    Prize dict keys: name, quantity, weight_rule, allow_duplicate.

    A-Res (Efraimidis & Spirakis): for each candidate with weight w > 0 draw
    u ~ U(0,1] and compute key = u^(1/w); the k candidates with the largest keys
    are selected. The computation is done in log space (log(u)/w) for stability.
    Individual weight = metric / total metric (normalisation does not change the
    ordering used by A-Res, so the raw metric is used directly).
    """

    ALGORITHM = "A-Res"
    VALID_RULES = ("equal", "score", "tenure")
    WAIT_NOTICE_SECONDS = 3.0
    MAX_PRIZES = 5

    def __init__(self):
        self.algorithm = self.ALGORITHM
        self.started_at = None
        self.completed_at = None
        self.results = {}

    def execute_lottery(self, employees, prizes) -> dict:
        """Run the draw. Returns {prize name: [employee dicts]} in draw order."""
        self._validate_prizes(prizes)
        self.started_at = datetime.now()
        pool = list(employees)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total})...")

            eligible = [e for e in pool if self._weight(e, prize["weight_rule"]) > 0]
            if len(eligible) < quantity:
                print(
                    f"候选人不足，{name} 的抽奖已终止"
                    f"（需要 {quantity} 人，当前可抽取 {len(eligible)} 人）。"
                )
                results[name] = []
                continue

            winners = self._run_weighted_sampling(eligible, prize)
            results[name] = winners

            if not prize["allow_duplicate"]:
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        self.completed_at = datetime.now()
        self.results = results
        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _run_weighted_sampling(self, candidates, prize) -> list:
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        notice = threading.Timer(
            self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        notice.daemon = True
        notice.start()
        try:
            keyed = []
            for employee in candidates:
                weight = self._weight(employee, rule)
                keyed.append((self._a_res_key(weight), employee))
            keyed.sort(key=lambda item: item[0], reverse=True)
            return [employee for _, employee in keyed[:quantity]]
        finally:
            notice.cancel()

    @staticmethod
    def _a_res_key(weight: float) -> float:
        """log(u^(1/w)) = log(u) / w, with u uniform in (0, 1]."""
        u = 1.0 - random.random()
        return math.log(u) / weight

    @staticmethod
    def _weight(employee, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则: {rule}")

    def _validate_prizes(self, prizes) -> None:
        if not prizes:
            raise ValueError("至少需要配置一个奖项")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("奖项名称不能为空")
            if name in names:
                raise ValueError(f"奖项名称 '{name}' 重复")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 '{name}' 的数量必须为正整数")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"奖项 '{name}' 的权重规则无效")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项 '{name}' 的重复中奖设置必须为布尔值")
