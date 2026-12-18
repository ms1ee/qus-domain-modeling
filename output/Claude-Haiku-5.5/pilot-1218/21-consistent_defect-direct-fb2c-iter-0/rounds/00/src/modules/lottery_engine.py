"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize weighted draws without requiring user input."""

    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self):
        self._rng = random.Random()

    def execute_lottery(self, employees, prizes):
        """Execute the draw in prize order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.

        Returns a dict mapping prize name -> list of winning employee dicts.
        A prize whose candidate pool is too small is drawn as an empty list.
        Winners remain in the candidate pool for subsequent prizes; a prize with
        allow_duplicate=False excludes everyone who already won a prize.
        """
        self._validate(prizes)

        results = {}
        all_winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            candidates = self._build_candidates(employees, prize, all_winner_ids)
            weights = self._compute_weights(candidates, prize["weight_rule"])
            positive_count = sum(1 for w in weights if w > 0)

            if positive_count < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"available {positive_count}. The draw for this prize is terminated."
                )
                results[name] = []
                continue

            timer = threading.Timer(
                self.WAIT_THRESHOLD_SECONDS,
                lambda: print("Drawing, please wait..."),
            )
            timer.daemon = True
            timer.start()
            try:
                winners = self._a_res_sample(candidates, weights, quantity)
            finally:
                timer.cancel()

            results[name] = winners
            for winner in winners:
                all_winner_ids.add(winner["employee_id"])

        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _validate(prizes):
        seen_names = set()
        for prize in prizes:
            name = prize["name"]
            if name in seen_names:
                raise ValueError(f"奖项名称重复：{name}")
            seen_names.add(name)
            if not isinstance(prize["quantity"], int) or prize["quantity"] <= 0:
                raise ValueError(f"奖项 {name} 的名额必须为正整数")
            if prize["weight_rule"] not in LotteryEngine.WEIGHT_RULES:
                raise ValueError(f"奖项 {name} 的权重规则无效：{prize['weight_rule']}")

    @staticmethod
    def _build_candidates(employees, prize, all_winner_ids):
        if prize["allow_duplicate"]:
            return list(employees)
        return [e for e in employees if e["employee_id"] not in all_winner_ids]

    @staticmethod
    def _compute_weights(candidates, weight_rule):
        """Return normalized weights (sum to 1) for the candidate list."""
        n = len(candidates)
        if n == 0:
            return []

        if weight_rule == "equal":
            metrics = [1.0] * n
        elif weight_rule == "score":
            # Probability inversely proportional to participation points.
            metrics = [1.0 / max(e["score"], 1) for e in candidates]
        elif weight_rule == "tenure":
            # Probability proportional to length of employment.
            metrics = [float(max(e["tenure"], 0)) for e in candidates]
        else:
            raise ValueError(f"未知权重规则：{weight_rule}")

        total = sum(metrics)
        if total <= 0:
            # No positive metric at all: fall back to uniform weighting.
            return [1.0 / n] * n
        return [m / total for m in metrics]

    def _a_res_sample(self, candidates, weights, quantity):
        """Weighted sampling without replacement using the A-Res algorithm.

        Each item receives key = u^(1/w) with u ~ U(0,1); the k items with the
        largest keys are selected. Computed in log space for numerical stability:
        log(key) = log(u) / w.
        """
        keyed = []
        for emp, weight in zip(candidates, weights):
            if weight <= 0:
                continue
            u = self._rng.random()
            while u <= 0.0:
                u = self._rng.random()
            keyed.append((math.log(u) / weight, emp))

        keyed.sort(key=lambda item: item[0], reverse=True)
        return [emp for _, emp in keyed[:quantity]]
