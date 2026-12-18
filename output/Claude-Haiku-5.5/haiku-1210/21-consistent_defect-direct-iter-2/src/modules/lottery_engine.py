"""Weighted random lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without user input."""

    LONG_DRAW_THRESHOLD = 3.0  # seconds

    def __init__(self):
        self._rng = random.Random()

    def calculate_weights(self, candidates, weight_rule: str) -> list:
        """Return normalized selection weights (sum to 1) for the candidates.

        - "equal": every candidate has the same weight.
        - "score": weight is inversely proportional to participation points.
          Points below 1 are treated as 1 to avoid division by zero.
        - "tenure": weight is proportional to length of employment.
          If all tenures are zero, falls back to uniform weights.
        """
        count = len(candidates)
        if count == 0:
            return []

        if weight_rule == "equal":
            raw = [1.0] * count
        elif weight_rule == "score":
            raw = [1.0 / max(float(e["score"]), 1.0) for e in candidates]
        elif weight_rule == "tenure":
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]
            if sum(raw) <= 0:
                raw = [1.0] * count
        else:
            raise ValueError(f"未知的权重规则: {weight_rule}")

        total = sum(raw)
        return [value / total for value in raw]

    def a_res_select(self, candidates, weights, k: int) -> list:
        """Select k candidates without replacement using A-Res.

        Each item receives key = u^(1/w) with u ~ U(0,1]; the k largest keys win.
        Computed in log space as log(u)/w for numerical stability.
        Items with zero weight receive key -inf and are selected only if needed.
        """
        keyed = []
        for candidate, weight in zip(candidates, weights):
            u = 1.0 - self._rng.random()  # in (0, 1]
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = -math.inf
            keyed.append((key, candidate))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [candidate for _, candidate in keyed[:k]]

    def _timed_draw(self, candidates, weights, quantity: int) -> list:
        """Run one draw, printing a waiting message if it takes too long."""
        timer = threading.Timer(
            self.LONG_DRAW_THRESHOLD,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self.a_res_select(candidates, weights, quantity)
        finally:
            timer.cancel()

    def execute_lottery(self, employees, prizes) -> dict:
        """Run the draw for all prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Winners remain in the pool for subsequent prizes. If allow_duplicate is
        False for a prize, anyone who already won a previous prize is excluded
        from that prize. A person never wins the same prize twice.
        If there are not enough candidates for a prize, that draw is terminated
        with an empty result.

        Returns a dict mapping prize name to the list of winning employees,
        in prize order.
        """
        results = {}
        if not prizes:
            return results

        names = [prize["name"] for prize in prizes]
        if len(set(names)) != len(names):
            raise ValueError("奖项名称必须唯一")

        winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            if quantity <= 0:
                raise ValueError(f"奖项 '{name}' 的数量必须为正整数")

            print(f"Drawing {name} ({index}/{total})...")

            if prize.get("allow_duplicate", False):
                candidates = list(employees)
            else:
                candidates = [e for e in employees if e["employee_id"] not in winner_ids]

            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for '{name}': need {quantity}, "
                    f"only {len(candidates)} available. Draw terminated."
                )
                results[name] = []
                continue

            weights = self.calculate_weights(candidates, prize["weight_rule"])
            selected = self._timed_draw(candidates, weights, quantity)
            results[name] = selected
            winner_ids.update(e["employee_id"] for e in selected)
            print(f"{name} completed: {len(selected)} winner(s).")

        return results
