"""Weighted random lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes prize draws without any user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule
                ("equal" | "score" | "tenure"), allow_duplicate (bool).

        Returns a dict mapping prize name -> list of winning employees.

        Weights: equal -> 1 for everyone; score -> participation points;
        tenure -> length of employment. The normalised probability of an
        employee is weight_i / sum(weights), which A-Res respects exactly.
        """
        self._validate_prizes(prizes)

        results = {}
        pool = list(employees)
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            winners = self._draw_prize(pool, prize)
            results[name] = winners

            if winners and not prize["allow_duplicate"]:
                won_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in won_ids]

        return results

    # ------------------------------------------------------------ internals
    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError(f"奖项数量必须为正整数：{prize['name']}")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"未知的权重规则：{prize['weight_rule']}")

    @staticmethod
    def _weight_of(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _draw_prize(self, pool, prize):
        rule = prize["weight_rule"]
        quantity = prize["quantity"]

        candidates = []
        for employee in pool:
            weight = self._weight_of(employee, rule)
            if weight > 0:
                candidates.append((employee, weight))

        if len(candidates) < quantity:
            print(f"候选人数不足：{prize['name']} 需要 {quantity} 人，"
                  f"剩余可抽取 {len(candidates)} 人，本奖项抽奖已终止。")
            return []

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait():
        print("Drawing, please wait...")

    @staticmethod
    def _a_res_sample(candidates, k):
        """Efraimidis-Spirakis A-Res weighted sampling without replacement.

        Each item gets key = u^(1/w) with u ~ U(0,1); the k largest keys win.
        The logarithm log(u)/w is used for numerical stability; it preserves
        the same ordering.
        """
        keyed = []
        for employee, weight in candidates:
            u = random.random()
            while u <= 0.0:
                u = random.random()
            key = math.log(u) / weight
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]
