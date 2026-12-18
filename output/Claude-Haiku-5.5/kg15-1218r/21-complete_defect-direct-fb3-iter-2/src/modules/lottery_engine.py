"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."

    def __init__(self):
        # Use the module-level random functions so that random.seed() and
        # other random-module configuration apply to the draws.
        self._random = random
        self.wait_threshold = self.WAIT_THRESHOLD_SECONDS

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in the given order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule
                ("equal" | "score" | "tenure"), allow_duplicate (bool).

        Returns dict: prize name -> list of winning employee dicts.
        A prize whose winners are not allowed to repeat removes its winners
        from the candidate pool of all subsequent prizes. If not enough
        eligible candidates remain for a prize, that draw is terminated and
        the prize maps to an empty list.
        """
        self._validate_inputs(employees, prizes)
        results = {}
        excluded = set()
        total_prizes = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({position}/{total_prizes})...")

            candidates = [i for i in range(len(employees)) if i not in excluded]
            weights = self._compute_weights(employees, candidates, prize["weight_rule"])

            if len(weights) < quantity:
                print(
                    f"Notice: not enough eligible candidates for {name} "
                    f"(required {quantity}, available {len(weights)}). "
                    "The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            winners = self._draw_with_progress(weights, prize)
            results[name] = [employees[i] for i in winners]

            if not prize["allow_duplicate"]:
                excluded.update(winners)

            print(f"{name} draw completed: {len(winners)} winner(s).")

        return results

    def _compute_weights(self, employees, candidates, rule):
        """Return dict: candidate index -> normalized weight (metric / total)."""
        raw = {}
        for index in candidates:
            emp = employees[index]
            if rule == "equal":
                value = 1.0
            elif rule == "score":
                value = float(emp["score"])
            else:
                value = float(emp["tenure"])
            if value > 0:
                raw[index] = value
        total = sum(raw.values())
        if total <= 0:
            return {}
        return {index: value / total for index, value in raw.items()}

    def _draw_with_progress(self, weights, prize):
        """Run the weighted draw, showing a wait message if it takes too long."""
        timer = threading.Timer(self.wait_threshold, lambda: print(self.WAIT_MESSAGE))
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(weights, prize["quantity"])
        finally:
            timer.cancel()

    def _weighted_sample(self, weights, k):
        """A-Res weighted sampling without replacement.

        Each item gets key = u ** (1 / w) with u uniform in (0, 1].
        The k items with the largest keys are selected. Since
        log(key) = log(u) / w is monotonic in key, we compare log(u) / w
        to avoid numerical underflow.
        """
        keyed = []
        for index, weight in weights.items():
            u = 1.0 - self._random.random()  # (0, 1]
            keyed.append((math.log(u) / weight, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:k]]

    @staticmethod
    def _validate_inputs(employees, prizes):
        if not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        if not prizes:
            raise ValueError("未配置任何奖项。")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or not isinstance(name, str):
                raise ValueError("奖项名称不能为空。")
            if name in names:
                raise ValueError(f"奖项名称重复：{name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"奖项「{name}」的数量必须为正整数。")
            if prize.get("weight_rule") not in LotteryEngine.WEIGHT_RULES:
                raise ValueError(f"奖项「{name}」的权重规则无效。")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项「{name}」的重复中奖设置必须为布尔值。")
