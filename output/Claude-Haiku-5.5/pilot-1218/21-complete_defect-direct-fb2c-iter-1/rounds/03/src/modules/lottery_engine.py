"""Lottery execution engine based on weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self):
        self.warnings = []

    def execute_lottery(self, employees, prizes):
        """
        Draw prizes in the given order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns a dict mapping prize name -> list of winner employee dicts.
        """
        self.warnings = []
        pool = [dict(employee) for employee in employees]
        results = {}
        total_prizes = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            allow_duplicate = bool(prize["allow_duplicate"])

            print(f"Drawing {name} ({index}/{total_prizes})...")

            candidates = self._build_candidates(pool, prize["weight_rule"])
            if len(candidates) < quantity:
                message = (
                    f"奖项 '{name}' 候选人不足（需要 {quantity} 人，剩余 {len(candidates)} 人），"
                    f"本奖项抽奖已终止。"
                )
                print(message)
                self.warnings.append(message)
                results[name] = []
                continue

            winners = self._draw_with_wait_notice(candidates, quantity)
            results[name] = winners

            if not allow_duplicate:
                won_ids = {winner["employee_id"] for winner in winners}
                pool = [employee for employee in pool if employee["employee_id"] not in won_ids]

        return results

    def _draw_with_wait_notice(self, candidates, quantity):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, quantity)
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait_message():
        print(LotteryEngine.WAIT_MESSAGE)

    @staticmethod
    def _metric_for_rule(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的加权规则：{weight_rule}")

    def _build_candidates(self, pool, weight_rule):
        """
        Return (employee, weight) pairs with positive weight.

        The weight of an individual is metric / total metric (normalised). A-Res only depends
        on relative weights, so the raw metric is used directly; this yields identical
        selection probabilities. Zero-weight employees can never be selected.
        """
        candidates = []
        for employee in pool:
            weight = self._metric_for_rule(employee, weight_rule)
            if weight > 0:
                candidates.append((employee, weight))
        return candidates

    @staticmethod
    def _weighted_sample(candidates, quantity):
        """
        Algorithm A-Res (Efraimidis & Spirakis): for each item compute
        key = u^(1/w) with u ~ U(0,1], keep the k items with the largest keys.
        Computed in log space as log(u)/w to avoid numerical underflow.
        """
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - random.random()  # value in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:quantity]]
