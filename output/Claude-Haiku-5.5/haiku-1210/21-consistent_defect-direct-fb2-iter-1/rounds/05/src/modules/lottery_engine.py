"""Lottery execution engine based on weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without user input."""

    WAIT_NOTICE_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")
    MAX_PRIZES = 5

    def __init__(self):
        pass

    # ---------------------------------------------------------------- public
    def execute_lottery(self, employees, prizes):
        """Draw all prizes in order and return {prize name: [employee, ...]}.

        Candidate pool rules:
        - Every prize is drawn with A-Res weighted sampling without replacement,
          so one prize never awards the same employee twice.
        - A prize with allow_duplicate=False excludes every employee who has
          already won a prize in this draw (automatic exclusion of repeat winners).
        - A prize with allow_duplicate=True does not exclude its winners, so they
          remain eligible for subsequent prizes.
        If the candidate pool has fewer employees than the prize quantity, the
        draw for that prize is terminated, a prompt is shown and its result is an
        empty list.
        """
        self._validate_prizes(prizes)
        results = {}
        excluded_ids = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print(f"Drawing {prize['name']} ({index}/{total})...")
            candidates = [e for e in employees if e["employee_id"] not in excluded_ids]
            winners = self._run_with_wait_notice(
                lambda c=candidates, p=prize: self._draw_prize(c, p)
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
                if not prize["allow_duplicate"]:
                    excluded_ids.update(w["employee_id"] for w in winners)
        return results

    def compute_weights(self, employees, weight_rule):
        """Return the raw weight metric for each employee.

        equal:  w_i = 1
        score:  w_i = 1 / points_i   (inversely proportional; points below 1
                are treated as 1 to avoid division by zero)
        tenure: w_i = tenure_i       (proportional to length of employment)
        Normalization (w_i / sum(w_j)) does not change A-Res ordering, so the
        raw values are used directly.
        """
        if weight_rule == "equal":
            return [1.0 for _ in employees]
        if weight_rule == "score":
            return [1.0 / max(float(e["score"]), 1.0) for e in employees]
        if weight_rule == "tenure":
            return [max(float(e["tenure"]), 0.0) for e in employees]
        raise ValueError(f"未知的权重规则：{weight_rule}")

    # --------------------------------------------------------------- helpers
    def _draw_prize(self, candidates, prize):
        """Return the winners for one prize from the candidate pool, or None.

        Sampling is always A-Res without replacement within the prize. The pool
        is insufficient only when it has fewer employees than the quantity;
        zero-weight employees remain candidates and are selected last.
        """
        quantity = prize["quantity"]
        if len(candidates) < quantity:
            return None
        weights = self.compute_weights(candidates, prize["weight_rule"])
        chosen = self._weighted_sample_without_replacement(weights, quantity)
        return [dict(candidates[i]) for i in chosen]

    def _weighted_sample_without_replacement(self, weights, k):
        """A-Res: key_i = u_i ** (1 / w_i); keep the k largest keys.

        One uniform number is drawn for every candidate in pool order. Candidates
        with non-positive weight get key -inf, so they are chosen only after every
        positive-weight candidate.
        Keys are computed in log space for numerical stability:
        log(key_i) = log(u_i) / w_i, which preserves the ordering of u_i ** (1/w_i).
        """
        keyed = []
        for i, w in enumerate(weights):
            u = random.random()
            if u <= 0.0:
                u = 1e-300
            if w > 0:
                key = math.log(u) / w
            else:
                key = -math.inf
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
