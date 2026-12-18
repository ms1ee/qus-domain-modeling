"""Weighted multi-prize lottery engine based on the A-Res algorithm."""

import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
SLOW_DRAW_THRESHOLD_SECONDS = 3.0
SLOW_DRAW_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Weighted sampling uses the A-Res algorithm (Efraimidis & Spirakis):
    each candidate receives key = u ** (1 / w) with u ~ U(0, 1], and the
    candidates with the largest keys are selected. The implementation
    works in log space (log(u) / w), which is monotonic with the key and
    avoids numerical underflow for very small weights.
    """

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule", "allow_duplicate".
        Returns a dict mapping prize name -> list of winner dicts (in prize order).
        """
        self._validate_prizes(prizes)
        results = {}
        pool = [dict(employee) for employee in employees]
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({index}/{total})...")
            winners = self._draw_with_progress(pool, prize)
            results[prize["name"]] = winners

            # Winners of a prize that forbids repeated wins leave the candidate pool.
            if winners and not prize["allow_duplicate"]:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]

        return results

    # ------------------------------------------------------------------ internals
    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("奖项名称不能为空。")
            if name in names:
                raise ValueError(f"奖项名称重复：{name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"奖项“{name}”的数量必须为正整数。")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"奖项“{name}”的加权规则无效。")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项“{name}”的重复中奖设置必须为布尔值。")

    def _draw_with_progress(self, pool, prize):
        timer = threading.Timer(SLOW_DRAW_THRESHOLD_SECONDS, print, args=(SLOW_DRAW_MESSAGE,))
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(pool, prize)
        finally:
            timer.cancel()

    def _weighted_sample(self, pool, prize):
        quantity = prize["quantity"]
        rule = prize["weight_rule"]

        candidates = []
        for employee in pool:
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((employee, weight))

        if len(candidates) < quantity:
            print(
                f"候选人不足：奖项“{prize['name']}”需要 {quantity} 人，"
                f"当前可抽取 {len(candidates)} 人，本奖项抽取已终止。"
            )
            return []

        keyed = []
        for employee, weight in candidates:
            u = 1.0 - self._rng.random()  # in (0, 1], avoids log(0)
            key = math.log(u) / weight    # log-space equivalent of u ** (1 / weight)
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [dict(employee) for _, employee in keyed[:quantity]]

    @staticmethod
    def _weight(employee, rule):
        if rule == "equal":
            return 1.0
        raw = employee["score"] if rule == "score" else employee["tenure"]
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return 0.0
        if math.isnan(value) or value <= 0:
            return 0.0
        return value
