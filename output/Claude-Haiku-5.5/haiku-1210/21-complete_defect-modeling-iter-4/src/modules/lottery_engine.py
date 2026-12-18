"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    MAX_PRIZES = 5
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw winners for each prize in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns {prize name: [employee dicts]} in prize order.
        """
        self._validate_inputs(employees, prizes)

        pool = list(employees)
        results = {}
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [emp for emp in pool if self._weight(emp, rule) > 0]
            if len(candidates) < quantity:
                print(
                    f"Draw terminated for {name}: {quantity} winner(s) required, "
                    f"but only {len(candidates)} eligible candidate(s) remain."
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(self._a_res_sample, candidates, quantity, rule)
            results[name] = winners
            print(f"{name}: {len(winners)} winner(s) drawn.")

            if not prize["allow_duplicate"]:
                won_ids = {id(emp) for emp in winners}
                pool = [emp for emp in pool if id(emp) not in won_ids]

        return results

    def _a_res_sample(self, candidates, quantity, weight_rule):
        """A-Res: key = u^(1/w); keep the `quantity` largest keys.

        Computed in log domain: log(key) = log(u) / w, which preserves ordering
        and avoids numerical underflow.
        """
        keyed = []
        for emp in candidates:
            weight = self._weight(emp, weight_rule)
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, emp))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]

    def _run_with_wait_notice(self, func, *args):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return func(*args)
        finally:
            timer.cancel()

    @staticmethod
    def _weight(emp, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(emp["score"])
        if weight_rule == "tenure":
            return float(emp["tenure"])
        raise ValueError(f"未知的权重规则：{weight_rule}")

    def _validate_inputs(self, employees, prizes):
        if not employees:
            raise ValueError("员工名单为空，无法抽奖")
        if not prizes:
            raise ValueError("未配置任何奖项")
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError("奖项数量不能超过 5 个")

        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("奖项名称不能为空")
            if name in names:
                raise ValueError(f"奖项名称必须唯一：{name}")
            names.add(name)

            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 {name} 的数量必须为正整数")

            if prize.get("weight_rule") not in self.WEIGHT_RULES:
                raise ValueError(f"奖项 {name} 的权重规则无效")

            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项 {name} 的重复中奖设置必须为布尔值")

        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"员工记录缺少字段：{key}")
