"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    VALID_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None, output_func=print):
        # By default use the module-level random functions so that random.seed()
        # and standard random-module patching govern the draws. An explicit RNG
        # object (anything with a .random() method) may be injected instead.
        self._rng = rng if rng is not None else random
        self._print = output_func

    def execute_lottery(self, employees: list, prizes: list) -> dict:
        """Draw prizes in the given order.

        Winners always remain in the candidate pool (they are never removed from
        the employee list). A prize configured with allow_duplicate=False excludes
        every employee who has already won an earlier prize; allow_duplicate=True
        keeps them eligible.

        Returns a dict mapping prize name to the list of winning employees (dicts).
        If there are not enough candidates for a prize, that prize's draw is
        terminated, a prompt is printed, and its list is empty.
        """
        self._validate(employees, prizes)
        results = {}
        winner_ids = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            self._print(f"Drawing {name} ({index}/{total})...")
            candidates = [
                e for e in employees
                if prize["allow_duplicate"] or e["employee_id"] not in winner_ids
            ]
            winners = self._draw_with_wait_notice(candidates, prize)
            if winners is None:
                self._print(f"候选人不足，奖项“{name}”抽取已终止。")
                results[name] = []
                continue
            results[name] = winners
            winner_ids.update(w["employee_id"] for w in winners)
        return results

    # ------------------------------------------------------------------ helpers
    def _draw_with_wait_notice(self, candidates: list, prize: dict):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: self._print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return self._weighted_sample(candidates, prize["quantity"], prize["weight_rule"])
        finally:
            timer.cancel()

    def _weighted_sample(self, candidates: list, quantity: int, rule: str):
        """A-Res weighted sampling without replacement.

        Each candidate gets key = ln(u) / w with u ~ Uniform(0, 1]; the top-k keys
        are selected. Since ln is monotonic, this ordering is identical to the
        A-Res key u^(1/w).

        Candidates whose computed weight is zero keep a negligible positive weight
        so they are only selected after every positive-weight candidate has been
        considered. Returns None only if there are fewer candidates than quantity.
        """
        if len(candidates) < quantity:
            return None
        weights = self._compute_weights(candidates, rule)
        positive = [w for w in weights if w > 0]
        floor = (min(positive) * 1e-9) if positive else 1.0
        weights = [w if w > 0 else floor for w in weights]

        keyed = []
        for position, weight in enumerate(weights):
            u = 1.0 - self._rng.random()  # in (0, 1]
            keyed.append((math.log(u) / weight, position))
        keyed.sort(reverse=True)
        return [candidates[position] for _, position in keyed[:quantity]]

    def _compute_weights(self, candidates: list, rule: str) -> list:
        """Return normalized weights: individual metric value / total metric value."""
        n = len(candidates)
        if n == 0:
            return []
        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            metrics = self._inverse_score_metrics(candidates)
        elif rule == "tenure":
            # Probability proportional to length of employment.
            metrics = [max(float(e["tenure"]), 0.0) for e in candidates]
            if sum(metrics) <= 0:
                metrics = [1.0] * n
        else:
            raise ValueError(f"未知的权重规则：{rule}")
        total = sum(metrics)
        return [m / total for m in metrics]

    @staticmethod
    def _inverse_score_metrics(candidates: list) -> list:
        """Metric inversely proportional to participation points: metric = 1 / points.

        Employees with zero (or negative) points cannot use 1/points directly. They
        receive the largest metric found among positive-point employees (or 1.0 if
        no employee has positive points), so they are treated as the most favored.
        """
        positive = [float(e["score"]) for e in candidates if float(e["score"]) > 0]
        fallback = (1.0 / min(positive)) if positive else 1.0
        metrics = []
        for e in candidates:
            score = float(e["score"])
            metrics.append(1.0 / score if score > 0 else fallback)
        return metrics

    def _validate(self, employees: list, prizes: list) -> None:
        if not isinstance(employees, list):
            raise ValueError("employees 必须为列表。")
        if not isinstance(prizes, list) or not prizes:
            raise ValueError("prizes 必须为非空列表。")
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name or name in names:
                raise ValueError("奖项名称必须非空且唯一。")
            names.add(name)
            quantity = prize.get("quantity")
            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise ValueError(f"奖项“{name}”的数量必须为正整数。")
            if prize.get("weight_rule") not in self.VALID_RULES:
                raise ValueError(f"奖项“{name}”的权重规则无效。")
            if not isinstance(prize.get("allow_duplicate"), bool):
                raise ValueError(f"奖项“{name}”的重复中奖设置必须为布尔值。")
