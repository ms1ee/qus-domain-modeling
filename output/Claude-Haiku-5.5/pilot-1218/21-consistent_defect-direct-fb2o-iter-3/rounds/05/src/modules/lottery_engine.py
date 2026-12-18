"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading
import time

WAIT_THRESHOLD_SECONDS = 3.0
# Smallest points value used in the inverse-points metric. Integer scores of 0
# are mapped to 0.5 so that 0 points still receives a larger weight than 1 point
# (1/0.5 = 2 > 1/1 = 1), while every pair of positive integer scores keeps the
# exact inverse-proportional ratio 1/s1 : 1/s2.
MIN_POINTS_FOR_INVERSE = 0.5


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input."""

    def execute_lottery(self, employees, prizes) -> dict:
        """Run the draw for all prizes in order.

        employee: dict with keys "name", "employee_id", "score", "tenure".
        prize: dict with keys "name", "quantity", "weight_rule"
               ("equal" | "score" | "tenure"), "allow_duplicate" (bool).

        Winners stay in the candidate pool. When allow_duplicate is False, people
        who already won an earlier prize are excluded from later prizes; when it
        is True they remain eligible. A person never wins the same prize twice.
        Candidates whose individual weight is exactly 0 have probability 0 and
        are never drawn. If there are not enough eligible candidates for a prize,
        that prize's draw is terminated with a prompt and an empty list is
        returned for it.

        Returns {prize name: [winning employee dicts]}.
        """
        results = {}
        prior_winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            print(f"Drawing {name} ({index}/{total})...")

            if prize.get("allow_duplicate", False):
                pool = list(employees)
            else:
                pool = [e for e in employees if e["employee_id"] not in prior_winner_ids]

            started = time.time()
            timer = threading.Timer(WAIT_THRESHOLD_SECONDS, self._print_wait)
            timer.daemon = True
            timer.start()
            try:
                weights = self._compute_weights(pool, prize["weight_rule"])
                candidates = [e for e, w in zip(pool, weights) if w > 0.0]
                candidate_weights = [w for w in weights if w > 0.0]

                if len(candidates) < quantity:
                    print(
                        f"候选人不足: {name} 需要 {quantity} 人，当前仅有 {len(candidates)} 名"
                        f"可中奖候选人，本奖项抽奖已终止。"
                    )
                    winners = []
                else:
                    winners = self._a_res_sample(candidates, candidate_weights, quantity)
            finally:
                timer.cancel()

            elapsed = time.time() - started
            if elapsed > WAIT_THRESHOLD_SECONDS:
                print(f"{name} 抽奖耗时 {elapsed:.2f} 秒。")

            results[name] = winners
            for w in winners:
                prior_winner_ids.add(w["employee_id"])
            if winners or len(candidates) >= quantity:
                print(f"{name} 抽奖完成，共 {len(winners)} 人中奖。")

        return results

    @staticmethod
    def _print_wait() -> None:
        print("Drawing, please wait...")

    def _compute_weights(self, candidates, weight_rule: str) -> list:
        """Compute normalized individual weights according to the weighting rule.

        equal:  every employee has weight 1 / N.
        score:  metric = 1 / points (points floored at MIN_POINTS_FOR_INVERSE);
                individual weight = metric / total metric.
        tenure: metric = months of employment;
                individual weight = metric / total metric.
        """
        if weight_rule == "equal":
            raw = [1.0] * len(candidates)
        elif weight_rule == "score":
            raw = [1.0 / max(float(e["score"]), MIN_POINTS_FOR_INVERSE) for e in candidates]
        elif weight_rule == "tenure":
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]
        else:
            raise ValueError(f"未知的权重规则: {weight_rule}")

        total = sum(raw)
        if total == 0:
            return [0.0] * len(raw)
        return [r / total for r in raw]

    def _a_res_sample(self, candidates, weights, k: int) -> list:
        """A-Res weighted sampling without replacement.

        For each item draw u ~ U(0,1) and compute key = u^(1/w); the k items with
        the largest keys are selected. Computed in log space as log(u)/w for
        numerical stability (same ordering).
        """
        keyed = []
        for index, (item, w) in enumerate(zip(candidates, weights)):
            u = random.random()
            while u <= 0.0:
                u = random.random()
            key = math.log(u) / w
            keyed.append((key, index, item))

        keyed.sort(key=lambda t: (-t[0], t[1]))
        return [item for _, _, item in keyed[:k]]
