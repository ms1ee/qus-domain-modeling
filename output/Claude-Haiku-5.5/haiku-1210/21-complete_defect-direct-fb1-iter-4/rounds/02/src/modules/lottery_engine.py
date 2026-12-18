"""Lottery execution using the A-Res weighted random sampling algorithm."""

import heapq
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_MESSAGE_DELAY_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Runs the draws for all prizes in order without requiring user input."""

    def __init__(self, seed=None):
        if seed is not None:
            random.seed(seed)

    def execute_lottery(self, employees, prizes):
        """Run the draw.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns a dict mapping prize name to the list of winning employees,
        in prize order. Prizes that cannot be filled receive an empty list.

        Repeat-win rule: when a prize has allow_duplicate=False, its winners are
        removed from the candidate pool of every subsequent prize. Winners of
        prizes with allow_duplicate=True stay in the pool.
        """
        self._validate_employees(employees)
        self._validate_prizes(prizes)

        results = {}
        removed_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            rule = prize["weight_rule"]

            print(f"Drawing {name} ({index}/{total})...")

            pool = [e for e in employees if e["employee_id"] not in removed_ids]
            candidates = [e for e in pool if self._metric(e, rule) > 0]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for '{name}': need {quantity}, "
                    f"only {len(candidates)} available. Draw for this prize terminated."
                )
                results[name] = []
                continue

            winners = self._draw_with_timer(candidates, quantity, rule)
            results[name] = winners
            if not prize["allow_duplicate"]:
                removed_ids.update(w["employee_id"] for w in winners)
            print(f"{name} drawn: {len(winners)} winner(s).")

        return results

    # ------------------------------------------------------------ internals
    def _draw_with_timer(self, candidates, quantity, rule):
        """Run one draw; show a wait message if it takes longer than 3 seconds."""
        timer = threading.Timer(WAIT_MESSAGE_DELAY_SECONDS, print, args=(WAIT_MESSAGE,))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, quantity, rule)
        finally:
            timer.cancel()

    def _a_res_sample(self, candidates, quantity, rule):
        """A-Res weighted sampling without replacement.

        For each item i with normalized weight w_i = metric_i / total_metric,
        draw u_i ~ U(0,1) and compute key_i = u_i ** (1 / w_i). The `quantity`
        items with the largest keys are selected. The logarithmic form
        ln(u_i) / w_i is used for numerical stability (same ordering).
        """
        metrics = [float(self._metric(e, rule)) for e in candidates]
        total_metric = sum(metrics)

        keyed = []
        for index, (employee, metric) in enumerate(zip(candidates, metrics)):
            weight = metric / total_metric
            u = random.random()
            while u <= 0.0:
                u = random.random()
            key = math.log(u) / weight
            keyed.append((key, index, employee))

        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [item[2] for item in top]

    @staticmethod
    def _metric(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        if rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的加权规则: {rule}")

    @staticmethod
    def _validate_employees(employees):
        if not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"员工记录缺少字段: {key}")

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("未配置任何奖项，无法抽奖。")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项记录缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 {prize['name']} 的数量必须为正整数。")
            if prize["weight_rule"] not in WEIGHT_RULES:
                raise ValueError(f"奖项 {prize['name']} 的加权规则无效。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"奖项 {prize['name']} 的重复中奖设置必须为布尔值。")
