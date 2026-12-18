"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        self._rng = random.Random()

    @staticmethod
    def _weight(employee: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则: {weight_rule}")

    def _a_res_key(self, weight: float) -> float:
        """A-Res key: u^(1/w), computed in log space as log(u)/w.

        Larger keys are preferred. u is drawn from (0, 1].
        """
        u = 1.0 - self._rng.random()
        return math.log(u) / weight

    def _draw(self, candidates: list, prize: dict):
        """Select prize['quantity'] winners from candidates.

        Returns None if there are not enough eligible candidates.
        """
        rule = prize["weight_rule"]
        quantity = prize["quantity"]
        weighted = []
        for emp in candidates:
            weight = self._weight(emp, rule)
            if weight > 0:
                weighted.append((self._a_res_key(weight), emp))

        if len(weighted) < quantity:
            return None

        top = heapq.nlargest(quantity, weighted, key=lambda item: item[0])
        return [emp for _, emp in top]

    def _draw_with_wait_notice(self, candidates: list, prize: dict):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._draw(candidates, prize)
        finally:
            timer.cancel()

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """Run the draw in prize order.

        employee: dict with keys name, employee_id, score, tenure
        prize: dict with keys name, quantity, weight_rule, allow_duplicate
        Returns: dict mapping prize name -> list of winning employees.
        """
        results = {}
        won_ids = set()
        total = len(prizes)

        for idx, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({idx}/{total})...")

            if prize["allow_duplicate"]:
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in won_ids]

            winners = self._draw_with_wait_notice(candidates, prize)
            if winners is None:
                print(
                    f"提示：{name} 的可用候选人数不足（需要 {prize['quantity']} 人），"
                    "本奖项抽奖已终止。"
                )
                results[name] = []
                continue

            results[name] = winners
            for winner in winners:
                won_ids.add(winner["employee_id"])

        return results
