"""Lottery execution engine using weighted random sampling (A-Res)."""

import heapq
import math
import random
import threading


class LotteryEngine:
    """Runs prize draws in order without any user input."""

    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Execute the draw.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".

        Returns a dict mapping prize name -> list of winning employee dicts.

        Rules:
        - Prizes are drawn in the given order.
        - Winners of a prize with allow_duplicate=False are removed from the candidate
          pool of all subsequent prizes.
        - A prize with allow_duplicate=False also excludes everyone who has already won
          any earlier prize.
        - If there are not enough candidates for a prize, that draw is terminated, a
          prompt is printed, and the prize receives an empty list.
        """
        self._validate(employees, prizes)

        results = {}
        all_winners = set()   # employee IDs who have won any prize so far
        blocked = set()       # employee IDs barred from later prizes (from no-repeat prizes)
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            if prize["allow_duplicate"]:
                pool = [e for e in employees if e["employee_id"] not in blocked]
            else:
                pool = [e for e in employees if e["employee_id"] not in all_winners
                        and e["employee_id"] not in blocked]

            candidates = []
            for e in pool:
                weight = self._weight(e, prize["weight_rule"])
                if weight > 0:
                    candidates.append((e, weight))

            quantity = prize["quantity"]
            if len(candidates) < quantity:
                print(
                    f"Insufficient candidates for {name}: required {quantity}, "
                    f"available {len(candidates)}. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._draw(candidates, quantity)
            results[name] = winners

            for w in winners:
                all_winners.add(w["employee_id"])
                if not prize["allow_duplicate"]:
                    blocked.add(w["employee_id"])

        return results

    # ---------------------------------------------------------------- helpers
    def _weight(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则：{weight_rule}")

    def _draw(self, candidates, k):
        """A-Res weighted sampling without replacement.

        Each item receives key = u^(1/w) with u ~ U(0,1]; the k items with the
        largest keys are selected. The log form ln(u)/w is used for numerical
        stability and gives the same ordering.
        """
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for idx, (_, weight) in enumerate(candidates):
                u = 1.0 - self._rng.random()  # (0, 1]
                key = math.log(u) / weight
                keyed.append((key, idx))
            top = heapq.nlargest(k, keyed, key=lambda item: item[0])
            return [candidates[idx][0] for _, idx in top]
        finally:
            timer.cancel()

    def _validate(self, employees, prizes):
        if not isinstance(employees, list):
            raise ValueError("employees 必须为列表。")
        for e in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in e:
                    raise ValueError(f"员工数据缺少字段：{key}")
        if not isinstance(prizes, list) or not prizes:
            raise ValueError("prizes 必须为非空列表。")
        names = set()
        for p in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in p:
                    raise ValueError(f"奖项数据缺少字段：{key}")
            if p["name"] in names:
                raise ValueError(f"奖项名称必须唯一：{p['name']}")
            names.add(p["name"])
            q = p["quantity"]
            if isinstance(q, bool) or not isinstance(q, int) or q <= 0:
                raise ValueError(f"奖项数量必须为正整数：{p['name']}")
            if p["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"未知的权重规则：{p['weight_rule']}")
            if not isinstance(p["allow_duplicate"], bool):
                raise ValueError(f"allow_duplicate 必须为布尔值：{p['name']}")
