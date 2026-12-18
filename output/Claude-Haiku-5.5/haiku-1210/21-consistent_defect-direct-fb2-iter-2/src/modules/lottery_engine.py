"""Lottery execution using weighted random sampling (A-Res algorithm).

Weighting rules (individual weight = individual metric / total metric):
  - "equal":  every candidate has the same weight.
  - "score":  metric = 1 / points, so probability is inversely proportional
              to participation points. Employees with 0 points receive the
              largest inverse metric among the pool's positive-points
              employees (1 / smallest positive points), so that the rule
              remains inversely proportional for them as well.
  - "tenure": metric = tenure in months, so probability is proportional
              to length of employment.

A-Res: for each eligible employee i (in list order) with normalized weight
w_i, draw u_i = random.random() and compute key_i = u_i ** (1 / w_i).
The k employees with the largest keys are selected. Employees with zero
weight receive key -infinity and are never selected unless fewer than k
positive-weight candidates exist (in which case the prize is terminated).
Keys are compared in their order-preserving log form log(u_i) / w_i to
avoid numerical underflow.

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

        pool: List[Dict] = []
        for employee in employees:
            if not allow_duplicate and str(employee["employee_id"]) in won_ids:
                continue  # automatic exclusion of repeated winners
            pool.append(employee)

        weighted = self._normalized_weights(pool, rule)
        positive_count = sum(1 for _, weight in weighted if weight > 0)

        if positive_count == 0:
            print("候选人不足（没有可用候选人），已终止该奖项抽取。")
            return []
        if not allow_duplicate and positive_count < quantity:
            print(
                f"候选人不足：需要 {quantity} 人，仅剩 {positive_count} 名候选人，"
                f"已终止「{prize['name']}」的抽取。"
            )
            return []

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, self._print_wait_message)
        timer.daemon = True
        timer.start()
        try:
            if allow_duplicate:
                winners = [self._a_res_sample(weighted, 1)[0] for _ in range(quantity)]
            else:
                winners = self._a_res_sample(weighted, quantity)
        finally:
            timer.cancel()
        return winners

    @staticmethod
    def _print_wait_message() -> None:
        print("Drawing, please wait...")

    @staticmethod
    def _raw_metrics(pool: List[Dict], rule: str) -> List[float]:
        if rule == "equal":
            return [1.0 for _ in pool]
        if rule == "tenure":
            return [max(float(e["tenure"]), 0.0) for e in pool]
        if rule == "score":
            points = [float(e["score"]) for e in pool]
            positive = [p for p in points if p > 0]
            if not positive:
                return [1.0 for _ in pool]
            # 0 points (or below) gets the largest inverse metric in the pool,
            # i.e. 1 / smallest positive points, keeping the rule inverse.
            largest_inverse = 1.0 / min(positive)
            return [1.0 / p if p > 0 else largest_inverse for p in points]
        raise ValueError(f"未知的权重规则：{rule}")

    def _normalized_weights(self, pool: List[Dict], rule: str) -> List[Tuple[Dict, float]]:
        """Return (employee, normalized weight) for every employee in the pool.

        Normalized weight = individual metric / total metric. Employees with
        zero metric get weight 0.
        """
        metrics = self._raw_metrics(pool, rule)
        total = sum(metrics)
        if total <= 0:
            return [(employee, 0.0) for employee in pool]
        return [(employee, metric / total) for employee, metric in zip(pool, metrics)]

    def _a_res_sample(self, weighted: List[Tuple[Dict, float]], k: int) -> List[Dict]:
        """A-Res weighted sampling without replacement.

        One u_i = random.random() is drawn per eligible employee in list order.
        key_i = u_i ** (1 / w_i); the k largest keys are selected. Ranking by
        log(u_i) / w_i yields the same order without underflow.
        """
        keyed = []
        for employee, weight in weighted:
            u = random.random()
            if weight <= 0.0 or u <= 0.0:
                log_key = -math.inf
            else:
                log_key = math.log(u) / weight
            keyed.append((log_key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:k]]
