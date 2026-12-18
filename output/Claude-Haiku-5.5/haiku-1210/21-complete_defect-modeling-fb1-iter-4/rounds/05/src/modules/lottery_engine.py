"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
import time
from datetime import datetime

WEIGHT_RULES = ("equal", "score", "tenure")
SLOW_DRAW_SECONDS = 3.0
REQUIRED_EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
SLOW_MESSAGE = "Drawing, please wait..."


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

        If a prize lacks enough eligible candidates, the draw for that prize is
        terminated: it is recorded with no winners and a warning is printed.
        Remaining prizes are still drawn.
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
            weight_rule = prize.get("weight_rule", "equal")
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            print(f"Drawing {name} ({index}/{total})...")

            eligible = []
            for employee in pool:
                weight = self.weight_of(employee, weight_rule)
                if weight > 0:
                    eligible.append((employee, weight))

            if len(eligible) < quantity:
                print(
                    f"Warning: not enough eligible candidates for {name} "
                    f"(needed {quantity}, available {len(eligible)}). "
                    f"The draw for this prize has been terminated."
                )
                results[name] = []
                self.last_details[name] = []
                continue

            selected, slow = self._select_with_progress(eligible, quantity)
            if slow:
                print(SLOW_MESSAGE)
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

            if not allow_duplicate:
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
        """Run one A-Res draw; return (selected, slow_flag).

        The "please wait" message is printed by a timer while the draw is still
        running. If the timer did not fire but the draw took longer than the
        threshold, the caller prints the message once after the draw.
        """
        printed = threading.Event()

        def notify():
            if not printed.is_set():
                printed.set()
                print(SLOW_MESSAGE)

        timer = threading.Timer(SLOW_DRAW_SECONDS, notify)
        timer.daemon = True
        start = time.perf_counter()
        timer.start()
        try:
            selected = self.a_res_sample(eligible, quantity)
        finally:
            timer.cancel()
        elapsed = time.perf_counter() - start
        if elapsed > SLOW_DRAW_SECONDS and not printed.is_set():
            printed.set()
            return selected, True
        return selected, False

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
        names = set()
        for prize in prizes:
            if "name" not in prize or "quantity" not in prize:
                raise ValueError("奖项配置缺少 name 或 quantity 字段。")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项“{prize['name']}”的数量必须为正整数。")
            weight_rule = prize.get("weight_rule", "equal")
            if weight_rule not in WEIGHT_RULES:
                raise ValueError(f"奖项“{prize['name']}”的权重规则无效: {weight_rule}")
            if not isinstance(prize.get("allow_duplicate", False), bool):
                raise ValueError(f"奖项“{prize['name']}”的重复中奖设置必须为布尔值。")
