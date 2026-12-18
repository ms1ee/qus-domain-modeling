"""Lottery execution engine using weighted random sampling (A-Res)."""

import math
import random
import threading


class LotteryEngine:
    """Runs the multi-prize draw without any user input."""

    MAX_PRIZES = 5
    WAIT_THRESHOLD_SECONDS = 3.0
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, rng=None):
        """rng may be None, an integer seed, or an RNG-like object.

        RNG-like objects may provide random() (returning [0, 1)) or uniform(a, b).
        """
        if rng is None:
            self._rng = random.Random()
        elif isinstance(rng, int) and not isinstance(rng, bool):
            self._rng = random.Random(rng)
        else:
            self._rng = rng

    def _uniform01(self):
        """Return a float in [0, 1) from the configured RNG."""
        if hasattr(self._rng, "random"):
            return float(self._rng.random())
        if hasattr(self._rng, "uniform"):
            return float(self._rng.uniform(0.0, 1.0))
        raise TypeError("rng must provide random() or uniform(a, b)")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def execute_lottery(self, employees, prizes):
        """Draw prizes in order.

        employees: list of dicts with keys name, employee_id, score, tenure.
        prizes: list of dicts with keys name, quantity, weight_rule, allow_duplicate.
        Returns: dict mapping prize name -> list of winning employee dicts.
        """
        self._validate(employees, prizes)
        pool = list(employees)
        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = prize["quantity"]
            print(f"Drawing {name} ({index}/{total})...")

            if len(pool) < quantity:
                print(
                    f"Warning: not enough candidates for '{name}' "
                    f"(required {quantity}, available {len(pool)}). Draw terminated for this prize."
                )
                results[name] = []
                continue

            winners = self._run_with_wait_notice(lambda: self._draw(pool, prize))
            results[name] = winners

            if not prize["allow_duplicate"]:
                winner_ids = {winner["employee_id"] for winner in winners}
                pool = [candidate for candidate in pool if candidate["employee_id"] not in winner_ids]

        return results

    # ------------------------------------------------------------------
    # Weighting and sampling
    # ------------------------------------------------------------------
    def compute_weights(self, candidates, weight_rule):
        """Compute individual weights: metric / total metric.

        Zero-metric candidates receive a tiny positive weight so that they
        remain eligible when there are not enough positive-weight candidates.
        """
        count = len(candidates)
        if weight_rule == "equal":
            return [1.0] * count
        if weight_rule == "score":
            metrics = [float(candidate["score"]) for candidate in candidates]
        elif weight_rule == "tenure":
            metrics = [float(candidate["tenure"]) for candidate in candidates]
        else:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        total = sum(metrics)
        if total <= 0:
            return [1.0] * count

        weights = [metric / total for metric in metrics]
        positive = [weight for weight in weights if weight > 0]
        epsilon = min(positive) * 1e-6
        return [weight if weight > 0 else epsilon for weight in weights]

    def a_res_sample(self, weights, k):
        """A-Res weighted sampling without replacement.

        Each item i receives key = u_i ** (1 / w_i) with u_i uniform in (0, 1].
        The k items with the largest keys are selected. The log form
        log(u_i) / w_i is used for numerical stability (same ordering).
        Returns the selected indices.
        """
        keyed = []
        for index, weight in enumerate(weights):
            u = 1.0 - self._uniform01()  # in (0, 1]
            key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [index for _, index in keyed[:k]]

    def _draw(self, pool, prize):
        weights = self.compute_weights(pool, prize["weight_rule"])
        indices = self.a_res_sample(weights, prize["quantity"])
        return [pool[index] for index in indices]

    def _run_with_wait_notice(self, func):
        """Show a waiting message if a single draw exceeds the threshold."""
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            return func()
        finally:
            timer.cancel()

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _validate(self, employees, prizes):
        if not isinstance(employees, list) or not employees:
            raise ValueError("员工名单为空，无法抽奖。")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"员工记录缺少字段：{key}")
        if not isinstance(prizes, list) or not 1 <= len(prizes) <= self.MAX_PRIZES:
            raise ValueError(f"奖项数量必须在 1 到 {self.MAX_PRIZES} 之间。")
        names = set()
        for prize in prizes:
            for key in ("name", "quantity", "weight_rule", "allow_duplicate"):
                if key not in prize:
                    raise ValueError(f"奖项缺少字段：{key}")
            if prize["name"] in names:
                raise ValueError(f"奖项名称重复：{prize['name']}")
            names.add(prize["name"])
            quantity = prize["quantity"]
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"奖项 '{prize['name']}' 的数量必须为正整数。")
            if prize["weight_rule"] not in self.WEIGHT_RULES:
                raise ValueError(f"奖项 '{prize['name']}' 的权重规则无效。")
            if not isinstance(prize["allow_duplicate"], bool):
                raise ValueError(f"奖项 '{prize['name']}' 的重复中奖设置必须为布尔值。")
