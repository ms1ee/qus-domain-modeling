"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
import time
from datetime import datetime

WEIGHT_RULES = ("equal", "score", "tenure")
SLOW_DRAW_SECONDS = 3.0
MAX_PRIZES = 5
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")


class LotteryEngine:
    """Runs multi-prize draws using A-Res weighted sampling without user input.

    A-Res (Efraimidis & Spirakis): for each eligible item with weight w, draw
    u ~ U(0,1] and compute key = u^(1/w); the k items with the largest keys form
    a weighted sample without replacement. The computation is carried out in
    log-space (log(u)/w) for numerical stability, which preserves the ordering.
    Individual weight = metric / total metric, so normalization does not change
    the sampling probabilities and is therefore not applied explicitly.
    """

    def __init__(self):
        self.algorithm = "A-Res"
        self.started_at: datetime | None = None
        self.execution_time_ms: int = 0
        self.last_details: dict[str, list[dict]] = {}

    def execute_lottery(self, employees, prizes):
        """Run the draw and return {prize name: [employee, ...]} in draw order.

        If a prize has not enough eligible candidates, that prize's draw is
        terminated (it is recorded with no winners) and the draw stops; prizes
        after it are not drawn.
        """
        self._validate(employees, prizes)

        self.started_at = datetime.now()
        begin = time.perf_counter()
        self.last_details = {}
        results: dict[str, list[dict]] = {}
        pool = list(employees)
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            eligible = []
            for employee in pool:
                weight = self.weight_of(employee, prize["weight_rule"])
                if weight > 0:
                    eligible.append((employee, weight))

            if len(eligible) < quantity:
                print(
                    f"Warning: not enough eligible candidates for {name} "
                    f"(needed {quantity}, available {len(eligible)}). "
                    f"The draw has been terminated."
                )
                results[name] = []
                self.last_details[name] = []
                break

            selected = self._select_with_progress(eligible, quantity)
            winners = [employee for _, _, employee in selected]
            results[name] = winners
            self.last_details[name] = [
                {
                    "index": position,
                    "weight_value": weight,
                    "random_key": math.exp(key),
                    "employee_id": employee["employee_id"],
                }
                for position, (key, weight, employee) in enumerate(selected, start=1)
            ]

            if not prize["allow_duplicate"]:
                winner_ids = {id(winner) for winner in winners}
                pool = [employee for employee in pool if id(employee) not in winner_ids]

        self.execution_time_ms = int((time.perf_counter() - begin) * 1000)
        print(f"Draw completed in {self.execution_time_ms} ms.")
        return results

    @staticmethod
    def weight_of(employee: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则: {weight_rule}")

    def _select_with_progress(self, eligible, quantity):
        timer = threading.Timer(SLOW_DRAW_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self.a_res_sample(eligible, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def a_res_sample(eligible, quantity):
        """Return the top `quantity` (log_key, weight, employee) tuples by A-Res key."""
        keyed = []
        for employee, weight in eligible:
            u = 1.0 - random.random()  # uniform in (0, 1]
            log_key = math.log(u) / weight  # log of u^(1/w)
            keyed.append((log_key, weight, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return keyed[:quantity]

    @staticmethod
    def _validate(employees, prizes):
        if not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        for employee in employees:
            for key in REQUIRED_EMPLOYEE_KEYS:
                if key not in employee:
                    raise ValueError(f"员工记录缺少字段: {key}")
        if not prizes:
            raise ValueError("未配置任何奖项。")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"奖项数量不能超过 {MAX_PRIZES} 个。")
        names = set()
        for prize in prizes:
            for key in REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError(f"奖项配置缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项“{prize['name']}”的数量必须为正整数。")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError(f"奖项“{prize['name']}”的权重规则无效: {prize['weight_rule']}")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"奖项“{prize['name']}”的重复中奖设置必须为布尔值。")
