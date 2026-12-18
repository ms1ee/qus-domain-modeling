"""Lottery execution engine using weighted random sampling (A-Res algorithm)."""

import heapq
import math
import random
import sys
import threading


WEIGHT_RULES = ("equal", "score", "tenure")
WAIT_THRESHOLD_SECONDS = 3.0
# Zero-metric employees remain eligible but are chosen only after all weighted candidates.
ZERO_WEIGHT_EPSILON = 1e-12


class LotteryEngine:
    """Runs the draw without any user input."""

    def __init__(self, rng=None) -> None:
        # Default to the random module so that random.seed() / patching applies.
        self._rng = rng if rng is not None else random
        self.wait_threshold = WAIT_THRESHOLD_SECONDS

    def execute_lottery(self, employees, prizes) -> dict:
        """Draw prizes in order. Returns {prize name: [employee, ...]} in draw order.

        Weights: equal -> 1, score -> participation points, tenure -> length of employment.
        Individual weight = individual metric / total metric; normalisation does not change
        the A-Res ordering, so raw metric values are used directly.
        """
        self._validate_prizes(prizes)
        pool = list(employees)
        results = {}
        all_winner_ids = set()        # winners of any earlier prize
        non_repeat_winner_ids = set()  # winners of earlier prizes that disallow repeats
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            quantity = prize["quantity"]
            if prize["allow_duplicate"]:
                excluded = non_repeat_winner_ids
            else:
                excluded = all_winner_ids
            candidates = [e for e in pool if e["employee_id"] not in excluded]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: {quantity} needed, "
                    f"{len(candidates)} available. The draw for this prize is terminated."
                )
                results[name] = []
                continue
            weighted = [
                (e, max(self._weight(e, prize["weight_rule"]), ZERO_WEIGHT_EPSILON))
                for e in candidates
            ]
            winners = self._timed_draw(weighted, quantity)
            results[name] = winners
            for winner in winners:
                all_winner_ids.add(winner["employee_id"])
                if not prize["allow_duplicate"]:
                    non_repeat_winner_ids.add(winner["employee_id"])
        return results

    # ----------------------------------------------------------------- helpers
    def _timed_draw(self, weighted_candidates, quantity):
        timer = threading.Timer(self.wait_threshold, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res(weighted_candidates, quantity)
        finally:
            timer.cancel()

    def _random_unit(self) -> float:
        """Return a value in (0, 1]; never loops, so a degenerate RNG cannot hang the draw."""
        u = self._rng.random()
        if u <= 0.0:
            u = sys.float_info.min
        return u

    def _a_res(self, weighted_candidates, quantity):
        """Algorithm A-Res: key = u^(1/w); select the k largest keys.
        Computed in log space as log(u)/w, which preserves the ordering and avoids underflow."""
        keyed = []
        for employee, weight in weighted_candidates:
            u = self._random_unit()
            key = math.log(u) / weight
            keyed.append((key, employee))
        top = heapq.nlargest(quantity, keyed, key=lambda item: item[0])
        return [employee for _, employee in top]

    @staticmethod
    def _weight(employee, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return float(employee["score"])
        return float(employee["tenure"])

    @staticmethod
    def _validate_prizes(prizes) -> None:
        if not prizes:
            raise ValueError("至少需要配置一个奖项。")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("奖项名称不能为空。")
            if name in names:
                raise ValueError(f"奖项名称 '{name}' 重复。")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 '{name}' 的数量必须为正整数。")
            if prize.get("weight_rule") not in WEIGHT_RULES:
                raise ValueError(f"奖项 '{name}' 的权重规则无效。")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项 '{name}' 的重复中奖设置必须为布尔值。")
