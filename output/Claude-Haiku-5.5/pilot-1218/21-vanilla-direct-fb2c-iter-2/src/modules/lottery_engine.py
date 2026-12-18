"""Weighted lottery engine implemented with the A-Res algorithm."""
import heapq
import math
import random
import threading

WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_NOTICE_SECONDS = 3.0


class LotteryEngine:
    """Runs multi-prize weighted draws without any user input."""

    def __init__(self, rng=None):
        self._rng = rng if rng is not None else random.Random()

    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns a dict mapping prize name to the list of winning employee dicts.
        """
        self._validate_prizes(prizes)
        total = len(prizes)
        results = {}
        won_ids = set()

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = self._build_candidates(employees, prize, won_ids)
            weighted = []
            for employee in candidates:
                weight = self._weight(employee, prize["weight_rule"])
                if weight > 0:
                    weighted.append((employee, weight))

            quantity = prize["quantity"]
            if len(weighted) < quantity:
                print(
                    f"候选人不足（可抽取 {len(weighted)} 人，需要 {quantity} 人），"
                    f"{name} 抽奖已终止。"
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(
                lambda w=weighted, q=quantity: self._a_res_sample(w, q)
            )
            results[name] = winners
            won_ids.update(winner["employee_id"] for winner in winners)

        return results

    def _build_candidates(self, employees, prize, won_ids):
        if prize["allow_duplicate"]:
            return list(employees)
        return [e for e in employees if e["employee_id"] not in won_ids]

    @staticmethod
    def _weight(employee, weight_rule):
        if weight_rule == "equal":
            return 1.0
        if weight_rule == "score":
            return float(employee["score"])
        if weight_rule == "tenure":
            return float(employee["tenure"])
        raise ValueError(f"未知的权重规则：{weight_rule}")

    def _a_res_sample(self, weighted, k):
        """Efficient weighted sampling without replacement (A-Res).

        Each item gets key = u^(1/w) with u ~ U(0,1]; the k largest keys win.
        Computed in log space as log(u)/w to avoid numerical underflow.
        """
        keyed = []
        for employee, weight in weighted:
            u = 1.0 - self._rng.random()
            key = math.log(u) / weight
            keyed.append((key, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: item[0])
        return [dict(employee) for _, employee in top]

    @staticmethod
    def _run_with_wait_notice(func):
        timer = threading.Timer(
            WAIT_NOTICE_SECONDS, lambda: print("Drawing, please wait...")
        )
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    @staticmethod
    def _validate_prizes(prizes):
        if not prizes:
            raise ValueError("至少需要配置一个奖项。")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name:
                raise ValueError("奖项名称必须为非空字符串。")
            if name in names:
                raise ValueError(f"奖项名称重复：{name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"奖项“{name}”的数量必须为正整数。")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"奖项“{name}”的权重规则无效。")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项“{name}”的重复中奖设置必须为布尔值。")
