"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import heapq
import math
import random
import threading
from datetime import datetime


class LotteryEngine:
    """Runs prize draws without user input."""

    VALID_WEIGHT_RULES = ("equal", "score", "tenure")
    WAIT_NOTICE_SECONDS = 3.0

    def __init__(self, seed=None):
        self._rng = random.Random(seed)
        self.started_at = None
        self.completed_at = None
        self.status = "NOT_STARTED"

    def execute_lottery(self, employees, prizes):
        """
        Draw all prizes in the given order.

        employees: list of dicts with keys name, employee_id, score, tenure
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        self._validate_inputs(employees, prizes)
        self.started_at = datetime.now()
        self.completed_at = None
        self.status = "RUNNING"

        results = {}
        blocked_ids = set()
        total = len(prizes)
        try:
            for position, prize in enumerate(prizes, start=1):
                name = prize["name"]
                quantity = prize["quantity"]
                print(f"Drawing {name} ({position}/{total})...")

                candidates = [e for e in employees if e["employee_id"] not in blocked_ids]
                weighted = self._build_weighted_candidates(candidates, prize["weight_rule"])

                if len(weighted) < quantity:
                    print(
                        f"Not enough candidates for {name}: need {quantity}, "
                        f"available {len(weighted)}. Draw for this prize is terminated."
                    )
                    results[name] = []
                    continue

                timer = self._start_wait_timer()
                try:
                    winners = self._weighted_sample_a_res(weighted, quantity)
                finally:
                    timer.cancel()

                results[name] = winners
                if not prize["allow_duplicate"]:
                    blocked_ids.update(w["employee_id"] for w in winners)

            self.status = "COMPLETED"
        except Exception:
            self.status = "FAILED"
            raise
        finally:
            self.completed_at = datetime.now()
        return results

    # ------------------------------------------------------------ helpers
    def _validate_inputs(self, employees, prizes):
        if not isinstance(employees, list) or not employees:
            raise ValueError("员工名单为空")
        for emp in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in emp:
                    raise ValueError(f"员工记录缺少字段: {key}")
        if not isinstance(prizes, list) or not prizes:
            raise ValueError("未配置任何奖项")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项缺少字段: {key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复: {prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项数量必须为正整数: {prize['name']}")
            if prize["weight_rule"] not in self.VALID_WEIGHT_RULES:
                raise ValueError(f"无效的权重规则: {prize['weight_rule']}")

    @staticmethod
    def _build_weighted_candidates(candidates, weight_rule):
        weighted = []
        for emp in candidates:
            if weight_rule == "equal":
                weight = 1.0
            elif weight_rule == "score":
                weight = float(emp["score"])
            else:
                weight = float(emp["tenure"])
            if weight > 0:
                weighted.append((emp, weight))
        return weighted

    def _weighted_sample_a_res(self, weighted, k):
        """
        A-Res weighted sampling without replacement.
        Each item receives key = u^(1/w) with u ~ U(0,1]; the k largest keys win.
        Computed in log space as log(u) / w for numerical stability.
        """
        keyed = []
        for index, (emp, weight) in enumerate(weighted):
            u = 1.0 - self._rng.random()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, -index, emp))
        top = heapq.nlargest(k, keyed, key=lambda item: (item[0], item[1]))
        return [item[2] for item in top]

    def _start_wait_timer(self):
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        return timer
