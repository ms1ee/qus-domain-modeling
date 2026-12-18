"""Lottery execution using the A-Res weighted random sampling algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs the draw in prize order without requiring user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    VALID_WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """
        Draw all prizes in order.
        Returns dict: prize name -> list of winning employee dicts.
        """
        self._validate_prizes(prizes)

        results = {}
        excluded_ids = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, 1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            pool = [e for e in employees if e["employee_id"] not in excluded_ids]
            winners = self._draw_with_wait_notice(pool, prize)

            if winners is None:
                print(f"Warning: not enough candidates for {name}. The draw for this prize was terminated.")
                results[name] = []
                continue

            results[name] = winners
            if not prize["allow_duplicate"]:
                excluded_ids.update(w["employee_id"] for w in winners)

        print("Lottery draw completed.")
        return results

    def _validate_prizes(self, prizes):
        names = set()
        for prize in prizes:
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError(f"奖项数量必须为正整数：{prize['name']}")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"无效的权重规则：{prize['weight_rule']}")

    def _draw_with_wait_notice(self, pool, prize):
        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_notice)
        timer.daemon = True
        timer.start()
        try:
            return self._draw(pool, prize)
        finally:
            timer.cancel()

    @staticmethod
    def _print_wait_notice():
        print("Drawing, please wait...")

    def _weight_of(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"无效的权重规则：{weight_rule}")

    def _draw(self, pool, prize):
        """
        A-Res sampling: key_i = u_i ** (1 / w_i), keep the k largest keys.
        Computed in log space as log(u_i) / w_i for numerical stability.
        Returns None if there are not enough eligible candidates.
        """
        quantity = prize["quantity"]
        weight_rule = prize["weight_rule"]

        eligible = []
        for employee in pool:
            weight = self._weight_of(employee, weight_rule)
            if weight > 0:
                eligible.append((employee, weight))

        if len(eligible) < quantity:
            return None

        keyed = []
        for employee, weight in eligible:
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, employee))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]
