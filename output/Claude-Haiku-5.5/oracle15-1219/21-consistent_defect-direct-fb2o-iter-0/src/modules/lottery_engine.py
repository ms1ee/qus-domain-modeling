"""Weighted random sampling lottery engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Runs multi-prize draws without any user input."""

    VALID_RULES = ("equal", "score", "tenure")
    WAIT_THRESHOLD_SECONDS = 3.0
    MIN_WEIGHT = 1e-12
    MIN_POINTS = 1e-9

    def __init__(self, rng=None) -> None:
        # When no generator is injected, the module-level random functions are used,
        # so random.seed() and random.* patching behave as expected.
        self._rng = rng

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def execute_lottery(self, employees, prizes) -> dict:
        """Draw all prizes in order.

        Winners always remain in the candidate pool for subsequent prizes; the
        pool is never shrunk and weights are normalized over the full list.
        ``allow_duplicate`` controls repeats within a prize:
          - False: the winners of a prize are distinct people (A-Res sampling
            without replacement); the prize needs at least ``quantity`` people.
          - True: the same person may be drawn more than once for that prize
            (independent weighted draws).
        If there are not enough candidates for a prize without duplicates, that
        prize's draw is terminated with a prompt and it receives an empty list.

        Returns a dict mapping prize name -> list of winning employee dicts,
        in prize order.
        """
        if not employees:
            raise ValueError("Employee list is empty.")

        results = {}
        total = len(prizes)

        for index, prize in enumerate(prizes, 1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize.get("allow_duplicate", False))

            if quantity < 1:
                raise ValueError(f"Prize '{name}' must have a positive quantity.")
            if rule not in self.VALID_RULES:
                raise ValueError(f"Prize '{name}' has an invalid weight rule: {rule}")

            print(f"Drawing {name} ({index}/{total})...")

            if not allow_duplicate and len(employees) < quantity:
                print(
                    f"Warning: not enough candidates for '{name}' "
                    f"(needed {quantity}, available {len(employees)}). "
                    f"The draw for this prize has been terminated."
                )
                results[name] = []
                continue

            results[name] = self._draw_with_wait_notice(
                list(employees), quantity, rule, allow_duplicate
            )

        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _random(self) -> float:
        """Uniform random number in [0, 1)."""
        if self._rng is not None:
            return self._rng.random()
        return random.random()

    def _draw_with_wait_notice(self, candidates, quantity, rule, allow_duplicate):
        timer = threading.Timer(
            self.WAIT_THRESHOLD_SECONDS,
            lambda: print("Drawing, please wait..."),
        )
        timer.daemon = True
        timer.start()
        try:
            if allow_duplicate:
                return self._weighted_sample_with_replacement(candidates, quantity, rule)
            return self._a_res_sample(candidates, quantity, rule)
        finally:
            timer.cancel()

    def _compute_weights(self, candidates, rule):
        """Individual weight = individual metric value / total metric value."""
        if rule == "equal":
            metrics = [1.0] * len(candidates)
        elif rule == "score":
            # Probability inversely proportional to participation points.
            # Zero points is treated as a tiny positive value (limit of 1/score).
            metrics = [1.0 / max(float(e["score"]), self.MIN_POINTS) for e in candidates]
        else:  # tenure: probability proportional to length of employment
            metrics = [float(e["tenure"]) for e in candidates]

        total = sum(metrics)
        if total <= 0:
            # Degenerate case (e.g. all tenures are zero): fall back to uniform.
            return [1.0 / len(candidates)] * len(candidates)
        return [m / total for m in metrics]

    def _a_res_sample(self, candidates, quantity, rule):
        """Efraimidis-Spirakis A-Res weighted sampling without replacement.

        Each item receives key = u^(1/w) with u ~ Uniform(0, 1]. The k items
        with the largest keys are selected. Computed in log space for stability:
        log(key) = log(u) / w, which preserves ordering.
        """
        weights = self._compute_weights(candidates, rule)
        keyed = []
        for employee, weight in zip(candidates, weights):
            u = 1.0 - self._random()  # in (0, 1]
            effective = max(weight, self.MIN_WEIGHT)
            key = math.log(u) / effective
            keyed.append((key, employee))
        keyed.sort(key=lambda item: item[0], reverse=True)
        return [employee for _, employee in keyed[:quantity]]

    def _weighted_sample_with_replacement(self, candidates, quantity, rule):
        """Independent weighted draws; the same person may be selected repeatedly."""
        weights = self._compute_weights(candidates, rule)
        cumulative = []
        running = 0.0
        for weight in weights:
            running += weight
            cumulative.append(running)
        winners = []
        for _ in range(quantity):
            target = self._random() * running
            idx = self._bisect(cumulative, target)
            winners.append(candidates[idx])
        return winners

    @staticmethod
    def _bisect(cumulative, target):
        lo, hi = 0, len(cumulative) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cumulative[mid] > target:
                hi = mid
            else:
                lo = mid + 1
        return lo
