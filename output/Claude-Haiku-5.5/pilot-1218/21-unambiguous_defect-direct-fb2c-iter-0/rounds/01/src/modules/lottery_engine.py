"""Weighted lottery engine based on the A-Res weighted random sampling algorithm."""
import heapq
import math
import random
import threading

WAIT_NOTICE_SECONDS = 3.0
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
REQUIRED_PRIZE_KEYS = ("name", "quantity", "weight_rule", "allow_duplicate")


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    def __init__(self, seed=None):
        self._random = random.Random(seed)

    def execute_lottery(self, employees, prizes):
        """Draw prizes in the given order.

        Returns a dict mapping prize name to the list of winning employees.
        If a prize does not allow repeats, its winners are removed from the
        candidate pool for subsequent prizes. If a prize has too few eligible
        candidates, its draw is terminated and an empty list is recorded.
        """
        self._validate_prizes(prizes)
        results = {}
        pool = list(employees)
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print("Drawing {} ({}/{})...".format(name, index, total))
            winners = self._draw_prize(pool, prize)
            results[name] = winners
            if winners and not prize["allow_duplicate"]:
                winner_ids = {w["employee_id"] for w in winners}
                pool = [e for e in pool if e["employee_id"] not in winner_ids]
        return results

    def _draw_prize(self, pool, prize):
        quantity = prize["quantity"]
        weights = self.compute_weights(pool, prize["weight_rule"])
        candidates = [(emp, w) for emp, w in zip(pool, weights) if w > 0]
        if len(candidates) < quantity:
            print("提示：奖项“{}”候选人不足（需要 {} 人，剩余可用 {} 人），本奖项抽奖已终止。".format(
                prize["name"], quantity, len(candidates)))
            return []
        notice = threading.Timer(WAIT_NOTICE_SECONDS, print, args=("Drawing, please wait...",))
        notice.daemon = True
        notice.start()
        try:
            selected = self._a_res_sample(candidates, quantity)
        finally:
            notice.cancel()
        return selected

    def _a_res_sample(self, candidates, k):
        """A-Res: key_i = u_i^(1/w_i); keep the k largest keys.

        The logarithm log(u)/w is used, which is monotonic with u^(1/w) and
        numerically stable for small weights.
        """
        keyed = []
        for index, (employee, weight) in enumerate(candidates):
            u = 1.0 - self._random.random()  # u in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index, employee))
        top = heapq.nlargest(k, keyed, key=lambda item: (item[0], -item[1]))
        return [employee for _, _, employee in top]

    @staticmethod
    def compute_weights(pool, weight_rule):
        """Normalized weights: individual metric / total metric (uniform for 'equal')."""
        if weight_rule == "equal":
            raw = [1.0] * len(pool)
        elif weight_rule == "score":
            raw = [float(e["score"]) for e in pool]
        elif weight_rule == "tenure":
            raw = [float(e["tenure"]) for e in pool]
        else:
            raise ValueError("未知的权重规则：{}".format(weight_rule))
        total = sum(raw)
        if total <= 0:
            return [0.0] * len(pool)
        return [value / total for value in raw]

    @staticmethod
    def _validate_prizes(prizes):
        names = set()
        for prize in prizes:
            for key in REQUIRED_PRIZE_KEYS:
                if key not in prize:
                    raise ValueError("奖项缺少字段：{}".format(key))
            if prize["name"] in names:
                raise ValueError("奖项名称重复：{}".format(prize["name"]))
            names.add(prize["name"])
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError("奖项名额必须为正整数：{}".format(prize["name"]))
            if prize["weight_rule"] not in VALID_WEIGHT_RULES:
                raise ValueError("未知的权重规则：{}".format(prize["weight_rule"]))
