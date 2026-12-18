"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    ALGORITHM = "A-Res"
    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()
        self.algorithm = self.ALGORITHM
        self.status = "idle"
        self.executed_at = None
        self.results = {}

    def execute_lottery(self, employees, prizes):
        """Draw prizes in the given order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns dict[prize name, list[employee]].
        """
        self._validate(employees, prizes)
        self.status = "running"
        self.executed_at = datetime.now()
        results = {}
        removed = set()
        total = len(prizes)
        try:
            for position, prize in enumerate(prizes, 1):
                name = prize["name"]
                quantity = prize["quantity"]
                print(f"Drawing {name} ({position}/{total})...")

                eligible = []
                weights = []
                for index, employee in enumerate(employees):
                    if index in removed:
                        continue
                    weight = self._weight(employee, prize["weight_rule"])
                    if weight > 0:
                        eligible.append(index)
                        weights.append(weight)

                if len(eligible) < quantity:
                    print(f"Not enough candidates for {name}: need {quantity}, "
                          f"only {len(eligible)} available. The draw for this prize is terminated.")
                    results[name] = []
                    continue

                winners = self._draw_with_notice(eligible, weights, quantity)
                results[name] = [employees[i] for i in winners]
                if not prize["allow_duplicate"]:
                    removed.update(winners)
            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        self.results = results
        return results

    def _draw_with_notice(self, eligible, weights, quantity):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(eligible, weights, quantity)
        finally:
            timer.cancel()

    def _a_res(self, indices, weights, k):
        """A-Res: key_i = u_i ** (1 / w_i); keep the k items with the largest keys.

        Computed in log space (log(u) / w) to avoid numerical underflow; the ordering is identical.
        """
        keyed = []
        for index, weight in zip(indices, weights):
            u = 1.0 - self._rng.random()  # u in (0, 1]
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:k]]

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _validate(self, employees, prizes):
        if not employees:
            raise ValueError("候选名单为空，无法抽奖。")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"员工数据缺少字段: {key}")
        if not prizes:
            raise ValueError("没有可执行的奖项。")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项数据缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 {prize['name']} 的数量必须为正整数。")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"奖项 {prize['name']} 的权重规则无效。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"奖项 {prize['name']} 的重复中奖设置必须为布尔值。")
