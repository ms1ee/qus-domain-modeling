"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading

WAIT_THRESHOLD_SECONDS = 3.0


class LotteryEngine:
    """Runs the multi-prize draw without any user input.

    Weighted sampling uses the A-Res algorithm: for each candidate with weight w,
    draw u ~ U(0, 1) and compute key = u ** (1 / w); the top-k keys are selected.
    The implementation uses the equivalent log form log(u) / w for stability.
    """

    def __init__(self, rng: random.Random = None):
        self._rng = rng or random.Random()

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure
        prizes:    list of dicts with keys name, quantity, weight_rule, allow_duplicate
        Returns a dict mapping prize name -> list of winner dicts (in prize order).
        """
        results = {}
        used_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            if prize["allow_duplicate"]:
                candidates = [dict(e) for e in employees]
            else:
                candidates = [dict(e) for e in employees
                              if e["employee_id"] not in used_ids]

            if len(candidates) < quantity:
                print(f"提示：候选人不足，奖项“{name}”需要{quantity}人，"
                      f"剩余候选人{len(candidates)}人，本奖项抽奖已终止。")
                results[name] = []
                continue

            winners = self._draw(candidates, quantity, prize["weight_rule"])
            if len(winners) < quantity:
                print(f"提示：可参与抽奖的候选人（权重大于0）不足，奖项“{name}”"
                      f"抽奖已终止。")
                results[name] = []
                continue

            results[name] = winners
            used_ids.update(w["employee_id"] for w in winners)
            for winner in winners:
                print(f"  Winner: {winner['name']} ({winner['employee_id']})")

        return results

    def _draw(self, candidates: list, quantity: int, weight_rule: str) -> list:
        """Run A-Res sampling for one prize, printing a wait message if slow."""
        timer = threading.Timer(WAIT_THRESHOLD_SECONDS,
                                lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity, weight_rule)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates: list, quantity: int, weight_rule: str) -> list:
        keyed = []
        for position, employee in enumerate(candidates):
            weight = self._weight(employee, weight_rule)
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight  # equivalent to ordering by u ** (1 / weight)
            keyed.append((key, position))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(candidates[position]) for _, position in keyed[:quantity]]

    @staticmethod
    def _weight(employee: dict, weight_rule: str) -> float:
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"unknown weight rule: {weight_rule}")
