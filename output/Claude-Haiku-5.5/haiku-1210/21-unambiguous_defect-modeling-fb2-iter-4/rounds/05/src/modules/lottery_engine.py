"""Lottery execution engine using the A-Res weighted random sampling algorithm."""

import math
import random
import threading
from datetime import datetime

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
MAX_PRIZES = 5
WAIT_NOTICE_SECONDS = 3.0
WAIT_MESSAGE = "Drawing, please wait..."


class LotteryEngine:
    """Runs weighted draws without any user input.

    A-Res (Efraimidis & Spirakis): each candidate i with weight w_i receives key
    u_i ** (1 / w_i), where u_i is uniform in (0, 1]; the k largest keys are selected.
    Keys are computed in log space as log(u_i) / w_i for numerical stability,
    which yields the same ordering. The module-level random generator is used so
    that the draw can be reproduced with random.seed().
    """

    def __init__(self):
        self.algorithm = "A-Res (weighted random sampling without replacement)"
        self.executed_at = None
        self.status = "not_started"
        self.selection_weights = {}

    def execute_lottery(self, employees, prizes):
        """Run the draw in prize order.

        employees: list of dicts with keys "name", "employee_id", "score", "tenure".
        prizes: list of dicts with keys "name", "quantity", "weight_rule"
                ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Returns a dict mapping prize name -> list of winning employee dicts (draw order).
        """
        self._validate(employees, prizes)
        self.executed_at = datetime.now()
        self.status = "running"
        self.selection_weights = {}

        pool = list(employees)
        results = {}
        total = len(prizes)
        try:
            for position, prize in enumerate(prizes, start=1):
                name = prize["name"]
                print(f"Drawing {name} ({position}/{total})...")

                notice = threading.Timer(WAIT_NOTICE_SECONDS, print, args=(WAIT_MESSAGE,))
                notice.daemon = True
                notice.start()
                try:
                    winners, eligible = self._draw_prize(pool, prize)
                finally:
                    notice.cancel()

                if winners is None:
                    print(
                        f"Not enough candidates for {name}: need {prize['quantity']}, "
                        f"available {eligible}. The draw for this prize is terminated."
                    )
                    results[name] = []
                    continue

                results[name] = winners
                if not prize["allow_duplicate"]:
                    won_ids = {w["employee_id"] for w in winners}
                    pool = [e for e in pool if e["employee_id"] not in won_ids]
            self.status = "completed"
        except Exception:
            self.status = "failed"
            raise
        return results

    def _weight_of(self, employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    def _draw_prize(self, pool, prize):
        """Return (winners, eligible_count). winners is None if there are not enough candidates."""
        name = prize["name"]
        quantity = prize["quantity"]
        weight_rule = prize["weight_rule"]

        eligible = []
        for employee in pool:
            weight = self._weight_of(employee, weight_rule)
            if weight > 0:
                eligible.append((employee, weight))

        if len(eligible) < quantity:
            return None, len(eligible)

        total_weight = sum(w for _, w in eligible)
        self.selection_weights[name] = {
            e["employee_id"]: w / total_weight for e, w in eligible
        }

        keyed = []
        for employee, weight in eligible:
            u = 1.0 - random.random()  # uniform in (0, 1]
            keyed.append((math.log(u) / weight, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        winners = [employee for _, employee in keyed[:quantity]]
        return winners, len(eligible)

    def _validate(self, employees, prizes):
        if not isinstance(employees, list) or not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"员工记录缺少字段：{key}")
            if employee["score"] < 0 or employee["tenure"] < 0:
                raise ValueError("参与积分和工龄不能为负数。")
        if not isinstance(prizes, list) or not prizes:
            raise ValueError("至少需要配置一个奖项。")
        if len(prizes) > MAX_PRIZES:
            raise ValueError(f"奖项数量最多为 {MAX_PRIZES} 个。")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项缺少字段：{key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError("奖品数量必须为正整数。")
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError("加权规则必须为 equal、score 或 tenure。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError("是否允许重复中奖必须为布尔值。")
