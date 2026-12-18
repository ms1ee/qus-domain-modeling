"""Lottery execution based on A-Res weighted random sampling."""

import heapq
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_NOTICE_SECONDS = 3.0


class LotteryEngine:
    """Runs weighted draws without any user input."""

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in the given order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name to the list of winning employees.

        Winners of a prize with allow_duplicate False are removed from the
        candidate pool for subsequent prizes. If a prize has too few eligible
        candidates, its draw is terminated and it receives an empty list.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_with_wait_notice(pool, prize)
            if winners is None:
                print(f"Not enough eligible candidates for '{name}'. "
                      f"The draw for this prize has been terminated.")
                results[name] = []
                continue
            results[name] = winners
            if not prize.get("allow_duplicate", False):
                winner_ids = {emp["employee_id"] for emp in winners}
                pool = [emp for emp in pool if emp["employee_id"] not in winner_ids]
        return results

    def _draw_with_wait_notice(self, pool, prize):
        timer = threading.Timer(WAIT_NOTICE_SECONDS, self._notify_wait)
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(pool, prize)
        finally:
            timer.cancel()

    @staticmethod
    def _notify_wait():
        print("Drawing, please wait...")

    def _weighted_sample(self, pool, prize):
        """A-Res: key = u^(1/w) with u ~ U(0,1); select the k largest keys.

        Computed in log space: key = ln(u) / w, which preserves the ordering.
        Employees with non-positive weight are never selected.
        Returns None if there are fewer eligible candidates than the quantity.
        """
        weight_of = self._weight_function(prize["weight_rule"])
        quantity = prize["quantity"]
        keyed = []
        for emp in pool:
            weight = weight_of(emp)
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, emp))
        if len(keyed) < quantity:
            return None
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [emp for _, emp in top]

    @staticmethod
    def _weight_function(rule):
        """Individual metric value; normalized weight = metric / total metric."""
        if rule == "equal":
            return lambda emp: 1.0
        if rule == "score":
            return lambda emp: float(emp["score"])
        if rule == "tenure":
            return lambda emp: float(emp["tenure"])
        raise ValueError(f"未知的权重规则: {rule}")

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("至少需要配置一个奖项")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("奖项名称不能为空")
            if name in names:
                raise ValueError(f"奖项名称必须唯一: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"奖项 {name} 的数量必须为正整数")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"奖项 {name} 的权重规则无效")
