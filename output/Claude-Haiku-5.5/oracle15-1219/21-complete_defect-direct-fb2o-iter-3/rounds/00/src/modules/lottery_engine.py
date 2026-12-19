"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import heapq
import math
import random
import threading


class LotteryEngine:
    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Run the draw without user input.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns an ordered dict {prize name: [winning employee dicts]}.
        """
        self._validate_inputs(employees, prizes)
        results = {}
        blocked = set()      # employee IDs barred from further prizes
        all_winners = set()  # employee IDs that have won any prize so far
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            allow_dup = bool(prize["allow_duplicate"])
            print(f"Drawing {name} ({position}/{total})...")

            candidates = [e for e in employees if e["employee_id"] not in blocked]
            if not allow_dup:
                candidates = [e for e in candidates if e["employee_id"] not in all_winners]

            weighted = [(e, self._weight(e, prize["weight_rule"])) for e in candidates]
            eligible = [(e, w) for e, w in weighted if w > 0]
            quantity = prize["quantity"]

            if len(eligible) < quantity:
                print(
                    f"Insufficient candidates for {name}: need {quantity}, "
                    f"only {len(eligible)} available. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            winners = self._weighted_sample(eligible, quantity)
            results[name] = winners
            print(f"{name} completed: {len(winners)} winner(s).")

            for winner in winners:
                emp_id = winner["employee_id"]
                all_winners.add(emp_id)
                if not allow_dup:
                    blocked.add(emp_id)

        return results

    # ----------------------------------------------------------------- helpers
    def _weight(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _uniform(self):
        """Return a uniform random number in the open interval (0, 1)."""
        u = self._rng.random()
        while u <= 0.0:
            u = self._rng.random()
        return u

    def _weighted_sample(self, eligible, quantity):
        """
        A-Res weighted sampling without replacement.
        Each item gets key = u^(1/p), where p = w / sum(w) is its normalized weight
        (individual weight = individual metric / total metric). The `quantity` items with
        the largest keys win. The comparison is performed on log(key) = log(u) / p for
        numerical stability; the ranking is identical.
        """
        total_weight = sum(w for _, w in eligible)
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            keyed = []
            for employee, weight in eligible:
                probability = weight / total_weight
                u = self._uniform()
                keyed.append((math.log(u) / probability, employee))
            top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
            return [employee for _, employee in top]
        finally:
            timer.cancel()

    def _validate_inputs(self, employees, prizes):
        if not isinstance(employees, list):
            raise ValueError("employees 必须为列表。")
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"员工记录缺少字段: {key}")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项配置缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 {prize['name']} 的数量必须为正整数。")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"奖项 {prize['name']} 的权重规则无效。")
