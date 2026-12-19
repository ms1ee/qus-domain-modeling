"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs prize draws in order without any user input."""

    ALGORITHM_NAME = "A-Res"
    WAIT_NOTICE_SECONDS = 3.0
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self.algorithm = self.ALGORITHM_NAME
        self.started_at = None
        self.completed_at = None
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        Returns a dict mapping prize name to a list of winning employee dicts.
        Winners of a prize with allow_duplicate == False are removed from the
        candidate pool for all subsequent prizes. If a prize cannot be filled,
        its draw is terminated and its winner list is empty.
        """
        self._validate(employees, prizes)
        self.started_at = datetime.now()
        results = {}
        excluded = set()
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")
            candidates = [i for i in range(len(employees)) if i not in excluded]
            chosen = self._draw_one_prize(employees, candidates, prize)
            if chosen is None:
                print(f"Not enough eligible candidates for {name}. Draw terminated.")
                results[name] = []
                continue
            results[name] = [dict(employees[i]) for i in chosen]
            if not prize["allow_duplicate"]:
                excluded.update(chosen)
        self.completed_at = datetime.now()
        return results

    def _draw_one_prize(self, employees, candidates, prize):
        """Return the chosen employee indices, or None if not enough candidates."""
        quantity = prize["quantity"]
        rule = prize["weight_rule"]
        weighted = []
        for index in candidates:
            weight = self._raw_weight(employees[index], rule)
            if weight > 0:
                weighted.append((index, weight))
        if len(weighted) < quantity:
            return None

        # Normalise weights: w_i = metric_i / total_metric (A-Res is scale invariant).
        total_weight = sum(weight for _, weight in weighted)
        notice = threading.Timer(
            self.WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        notice.daemon = True
        notice.start()
        try:
            keyed = []
            for index, weight in weighted:
                normalised = weight / total_weight
                u = self._rng.random()
                while u <= 0.0:
                    u = self._rng.random()
                # A-Res key = u^(1/w); log(key) = log(u)/w keeps numbers stable.
                keyed.append((math.log(u) / normalised, index))
            keyed.sort(key=lambda item: item[0], reverse=True)
            chosen = [index for _, index in keyed[:quantity]]
        finally:
            notice.cancel()
        return chosen

    @staticmethod
    def _raw_weight(employee, rule):
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(max(0, employee["score"]))
        return float(max(0, employee["tenure"]))

    def _validate(self, employees, prizes):
        if not employees:
            raise ValueError("员工名单为空")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"员工数据缺少字段: {key}")
        if not prizes:
            raise ValueError("没有配置任何奖项")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项数据缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("奖项数量必须为正整数")
            if prize["weight_rule"] not in self.VALID_RULES:
                raise ValueError(f"无效的权重规则: {prize['weight_rule']}")
