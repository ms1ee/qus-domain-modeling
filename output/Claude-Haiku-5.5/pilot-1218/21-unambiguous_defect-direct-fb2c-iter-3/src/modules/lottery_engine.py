"""Lottery execution using weighted random sampling (Algorithm A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw for all prizes in order without requiring user input.

    Weighted sampling uses A-Res: each candidate i with weight w_i receives key
    u_i ** (1 / w_i), where u_i is uniform in (0, 1]; the k candidates with the
    largest keys are selected. Working with log(u_i) / w_i preserves the
    ordering and avoids numerical underflow. Normalizing weights to
    w_i / sum(w) does not change the ordering, so it is not needed.
    """

    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self, rng=None):
        self._rng = rng or random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with "name", "employee_id", "score", "tenure".
        prizes: list of dicts with "name", "quantity", "weight_rule",
                "allow_duplicate".

        Returns a dict mapping prize name to the list of winners (in draw
        order). A prize that cannot be filled is mapped to an empty list.
        """
        self._validate_prizes(prizes)

        results = {}
        removed_ids = set()  # winners of non-repeatable prizes
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = [
                e for e in employees if e["employee_id"] not in removed_ids
            ]
            winners = self._draw_prize(candidates, prize)

            if winners is None:
                print(
                    f"[提示] 奖项“{name}”候选人不足，抽奖已终止，该奖项无人中奖。"
                )
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                removed_ids.update(w["employee_id"] for w in winners)

        return results

    def _draw_prize(self, candidates, prize):
        """Draw one prize. Returns the winners, or None if candidates are insufficient."""
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        pool = []
        for employee in candidates:
            weight = self._weight(employee, rule)
            if weight > 0:
                pool.append((employee, weight))

        if len(pool) < quantity:
            return None

        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS, lambda: print(self.WAIT_MESSAGE)
        )
        timer.daemon = True
        timer.start()
        try:
            selected = self._weighted_sample(pool, quantity)
        finally:
            timer.cancel()
        return selected

    def _weighted_sample(self, pool, k):
        """A-Res weighted sampling without replacement."""
        keyed = []
        for employee, weight in pool:
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            key = math.log(u) / weight  # monotone equivalent of u ** (1 / weight)
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:k]]

    def _weight(self, employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _validate_prizes(self, prizes):
        seen_names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name:
                raise ValueError("奖项名称无效。")
            if name in seen_names:
                raise ValueError(f"奖项名称“{name}”重复。")
            seen_names.add(name)

            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项“{name}”的数量必须为正整数。")
            if prize.get("weight_rule") not in self.WEIGHT_RULES:
                raise ValueError(f"奖项“{name}”的加权方式无效。")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项“{name}”的重复中奖设置必须为布尔值。")
