"""Lottery execution engine based on weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self, seed=None):
        self._rng = random.Random(seed)

    # ---------------------------------------------------------------- public
    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order and return {prize name: [employee, ...]}.

        Winners are never removed from the candidate pool, so they remain
        eligible for subsequent prizes. If a prize cannot be filled, its draw is
        terminated, a prompt is shown and its result is an empty list.
        """
        self._validate_prizes(prizes)
        results = {}
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({index}/{total})...")
            winners = self._run_with_wait_notice(
                lambda p=prize: self._draw_prize(employees, p)
            )
            if winners is None:
                print(
                    f"Not enough candidates left for {prize['name']}: "
                    f"the draw for this prize has been terminated."
                )
                results[prize["name"]] = []
            else:
                print(f"{prize['name']}: {len(winners)} winner(s) selected.")
                results[prize["name"]] = winners
        return results

    def compute_weights(self, employees, weight_rule):
        """Return normalized selection probabilities for each employee.

        equal:  p_i = 1 / n
        score:  p_i = (1 / points_i) / sum(1 / points_j)   (inversely proportional;
                points below 1 are treated as 1 to avoid division by zero)
        tenure: p_i = tenure_i / sum(tenure_j)              (proportional)
        """
        n = len(employees)
        if n == 0:
            return []
        if weight_rule == "equal":
            return [1.0 / n] * n
        if weight_rule == "score":
            raw = [1.0 / max(float(e["score"]), 1.0) for e in employees]
        elif weight_rule == "tenure":
            raw = [max(float(e["tenure"]), 0.0) for e in employees]
        else:
            raise ValueError(f"未知的权重规则：{weight_rule}")
        total = sum(raw)
        if total <= 0:
            return [0.0] * n
        return [w / total for w in raw]

    # --------------------------------------------------------------- helpers
    def _draw_prize(self, employees, prize):
        """Return the winners for one prize, or None if candidates are insufficient."""
        weights = self.compute_weights(employees, prize["weight_rule"])
        quantity = prize["quantity"]
        positive = [i for i, w in enumerate(weights) if w > 0]

        if prize["allow_duplicate"]:
            if not positive:
                return None
            chosen = self._rng.choices(
                positive,
                weights=[weights[i] for i in positive],
                k=quantity,
            )
            return [dict(employees[i]) for i in chosen]

        if len(positive) < quantity:
            return None
        chosen = self._weighted_sample_without_replacement(
            positive, weights, quantity
        )
        return [dict(employees[i]) for i in chosen]

    def _weighted_sample_without_replacement(self, indices, weights, k):
        """A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        Computed in log space for numerical stability: log(key_i) = log(u_i) / w_i.
        """
        keyed = []
        for i in indices:
            u = 1.0 - self._rng.random()  # in (0, 1], avoids log(0)
            key = math.log(u) / weights[i]
            keyed.append((key, i))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [i for _, i in keyed[:k]]

    def _run_with_wait_notice(self, func):
        """Run func; print a wait notice if it takes longer than the threshold."""
        timer = threading.Timer(
            self.WAIT_NOTICE_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    def _validate_prizes(self, prizes):
        names = set()
        if len(prizes) > self.MAX_PRIZES:
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项")
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("奖项名称不能为空")
            if name in names:
                raise ValueError(f"奖项名称必须唯一：{name}")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"奖项数量必须为正整数：{name}")
            if prize.get("weight_rule") not in self.WEIGHT_RULES:
                raise ValueError(f"未知的权重规则：{prize.get('weight_rule')}")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"是否允许重复中奖必须为布尔值：{name}")
