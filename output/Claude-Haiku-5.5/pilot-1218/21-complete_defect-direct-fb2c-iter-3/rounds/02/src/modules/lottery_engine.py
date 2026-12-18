"""Lottery engine: weighted random sampling with the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    LONG_WAIT_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")
    EMPLOYEE_KEYS = ("name", "employee_id", "score", "tenure")
    PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order without user input.

        Returns a dict mapping prize name to the list of winning employee dicts.
        If a prize cannot be filled, its draw is terminated and it maps to an empty list.
        """
        employees = list(employees)
        prizes = list(prizes)
        self._validate_inputs(employees, prizes)

        results = {}
        winner_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            pool = [
                emp for emp in employees
                if prize["allow_duplicate"] or emp["employee_id"] not in winner_ids
            ]
            winners = self._draw_prize(pool, prize)
            if winners is None:
                results[name] = []
                print(
                    f"Draw for {name} terminated: not enough candidates "
                    f"(required {prize['quantity']}, available {len(pool)})."
                )
                continue
            results[name] = winners
            winner_ids.update(winner["employee_id"] for winner in winners)
        print("Lottery finished.")
        return results

    # ----------------------------------------------------------- internals
    def _draw_prize(self, pool, prize):
        quantity = prize["quantity"]
        weights = self._compute_weights(pool, prize["weight_rule"])
        eligible = [(emp, weight) for emp, weight in zip(pool, weights) if weight > 0]
        if len(eligible) < quantity:
            return None

        timer = threading.Timer(self.LONG_WAIT_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            selected = self._a_res_sample(
                [emp for emp, _ in eligible],
                [weight for _, weight in eligible],
                quantity,
            )
        finally:
            timer.cancel()
        return selected

    def _compute_weights(self, pool, rule):
        """Normalized weights: individual metric / total metric (uniform for 'equal')."""
        if not pool:
            return []
        if rule == "equal":
            return [1.0 / len(pool)] * len(pool)
        key = "score" if rule == "score" else "tenure"
        raw = [float(emp[key]) for emp in pool]
        total = sum(raw)
        if total <= 0:
            print(f"Note: all {key} values are zero; falling back to uniform weighting.")
            return [1.0 / len(pool)] * len(pool)
        return [value / total for value in raw]

    def _a_res_sample(self, items, weights, k):
        """A-Res weighted sampling without replacement.

        For each item, key = u^(1/w) with u ~ U(0,1]. The k items with the largest keys
        are selected. The logarithm log(u)/w is used, which induces the same ordering
        while avoiding floating-point underflow.
        """
        keyed = []
        for item, weight in zip(items, weights):
            if weight <= 0:
                continue
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, item))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in keyed[:k]]

    def _print_wait_message(self):
        print("Drawing, please wait...")

    def _validate_inputs(self, employees, prizes):
        if not prizes:
            raise ValueError("至少需要一个奖项。")
        for emp in employees:
            missing = [key for key in self.EMPLOYEE_KEYS if key not in emp]
            if missing:
                raise ValueError(f"员工数据缺少字段: {', '.join(missing)}")
        names = set()
        for prize in prizes:
            missing = [key for key in self.PRIZE_KEYS if key not in prize]
            if missing:
                raise ValueError(f"奖项数据缺少字段: {', '.join(missing)}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 {prize['name']} 的名额必须为正整数")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"奖项 {prize['name']} 的加权规则无效: {prize['weight_rule']}")
