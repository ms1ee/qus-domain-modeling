"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading

WEIGHT_FUNCTIONS = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without user input.

    Employees are dicts with keys "name", "employee_id", "score", "tenure".
    Prizes are dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
    """

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self):
        pass

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        Returns a dict mapping prize name -> list of winning employee dicts,
        in the order the prizes were drawn.
        """
        candidates = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            winners = self._draw_prize(candidates, prize)
            results[name] = winners

            if winners and not prize.get("allow_duplicate", False):
                winner_ids = {w["employee_id"] for w in winners}
                candidates = [e for e in candidates if e["employee_id"] not in winner_ids]

        return results

    def _draw_prize(self, candidates, prize):
        """Run one A-Res weighted sampling draw for a single prize."""
        name = prize["name"]
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        if rule not in WEIGHT_FUNCTIONS:
            raise ValueError(f"未知的权重规则：{rule}")

        if quantity > len(candidates):
            print(
                f"提示：奖项“{name}”候选人不足（需要 {quantity} 人，剩余 {len(candidates)} 人），"
                "本奖项抽奖已终止。"
            )
            return []

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for index, employee in enumerate(candidates):
                weight = self._weight(employee, rule)
                if weight <= 0:
                    # Zero-weight candidates can never be selected.
                    continue
                u = random.random()
                while u <= 0.0:
                    u = random.random()
                # A-Res key: u^(1/w); computed in log space as ln(u)/w to avoid underflow.
                key = math.log(u) / weight
                keyed.append((key, index))
        finally:
            timer.cancel()

        if len(keyed) < quantity:
            print(
                f"提示：奖项“{name}”可用候选人不足（具有有效权重的候选人 {len(keyed)} 人），"
                "本奖项抽奖已终止。"
            )
            return []

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidates[index] for _, index in keyed[:quantity]]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    @staticmethod
    def _print_wait_message():
        print("Drawing, please wait...")
