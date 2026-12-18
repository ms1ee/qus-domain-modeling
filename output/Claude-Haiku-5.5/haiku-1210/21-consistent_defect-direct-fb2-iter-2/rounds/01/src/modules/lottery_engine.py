"""Lottery execution using weighted random sampling (A-Res algorithm).

Weighting rules:
  - "equal":  every employee has weight 1.
  - "score":  weight = 1 / max(points, 1), i.e. inversely proportional to points.
  - "tenure": weight = tenure in months (probability proportional to tenure).

The normalized weight w_i / sum(w) is used conceptually; since A-Res only
compares keys, scaling by the total does not change the outcome.

Repeated-winner handling:
  - Prizes are drawn in the given order.
  - If a prize has allow_duplicate == False, every employee who already won
    an earlier prize is automatically excluded from its candidate pool.
  - If a prize has allow_duplicate == True, earlier winners remain eligible,
    and the same employee may be drawn several times for that prize
    (sampling with replacement).
"""

import math
import random
import threading
from typing import Dict, List, Set, Tuple


class LotteryEngine:
    """Runs the multi-prize draw without user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def execute_lottery(self, employees: List[Dict], prizes: List[Dict]) -> Dict[str, List[Dict]]:
        """Draw all prizes in order and return {prize name: [winning employees]}."""
        results: Dict[str, List[Dict]] = {}
        won_ids: Set[str] = set()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            winners = self._draw_prize(employees, prize, won_ids)
            results[name] = winners
            for winner in winners:
                won_ids.add(str(winner["employee_id"]))
        return results

    # ------------------------------------------------------------------
    # Single prize
    # ------------------------------------------------------------------
    def _draw_prize(self, employees: List[Dict], prize: Dict, won_ids: Set[str]) -> List[Dict]:
        quantity = int(prize["quantity"])
        rule = prize["weight_rule"]
        allow_duplicate = bool(prize["allow_duplicate"])

        if rule not in self.WEIGHT_RULES:
            raise ValueError(f"未知的权重规则：{rule}")

        candidates: List[Tuple[Dict, float]] = []
        for employee in employees:
            if not allow_duplicate and str(employee["employee_id"]) in won_ids:
                continue  # automatic exclusion of repeated winners
            weight = self._weight(employee, rule)
            if weight > 0:
                candidates.append((employee, weight))

        if not candidates:
            print("候选人不足（没有可用候选人），已终止该奖项抽取。")
            return []
        if not allow_duplicate and len(candidates) < quantity:
            print(
                f"候选人不足：需要 {quantity} 人，仅剩 {len(candidates)} 名候选人，"
                f"已终止「{prize['name']}」的抽取。"
            )
            return []

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            if allow_duplicate:
                winners = [self._a_res_sample(candidates, 1)[0] for _ in range(quantity)]
            else:
                winners = self._a_res_sample(candidates, quantity)
        finally:
            timer.cancel()
        return winners

    @staticmethod
    def _print_wait_message() -> None:
        print("Drawing, please wait...")

    def _weight(self, employee: Dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            return 1.0 / max(float(employee["score"]), 1.0)
        if rule == "tenure":
            return max(float(employee["tenure"]), 0.0)
        raise ValueError(f"未知的权重规则：{rule}")

    def _a_res_sample(self, candidates: List[Tuple[Dict, float]], k: int) -> List[Dict]:
        """A-Res weighted sampling without replacement.

        Each item gets key u^(1/w) with u ~ U(0, 1]; the k largest keys win.
        The computation uses log(key) = log(u) / w to avoid numerical underflow,
        which preserves the ordering of the keys.
        """
        keyed = []
        for employee, weight in candidates:
            u = 1.0 - random.random()  # in (0, 1]
            log_key = math.log(u) / weight
            keyed.append((log_key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]
