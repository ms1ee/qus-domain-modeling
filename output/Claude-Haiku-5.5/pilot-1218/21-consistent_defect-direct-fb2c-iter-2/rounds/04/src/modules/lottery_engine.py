"""Weighted random sampling draw engine based on the A-Res algorithm."""

import math
import random
import threading


class LotteryEngine:
    """Executes multi-prize draws without any user input."""

    WAIT_NOTICE_SECONDS = 3.0
    MIN_METRIC = 1e-9
    WEIGHT_RULES = ("equal", "score", "tenure")

    def __init__(self, seed: int | None = None):
        if seed is not None:
            random.seed(seed)

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Run the draw for each prize in order.

        Returns a dict mapping prize name to the list of winning employees.
        If repeated wins are not allowed for a prize, its winners are removed
        from the candidate pool for all subsequent prizes. A prize whose draw
        is impossible (not enough candidates) is terminated and maps to [].
        """
        if not employees:
            raise ValueError("employees must not be empty")
        if not prizes:
            raise ValueError("prizes must not be empty")
        names = [p["name"] for p in prizes]
        if len(set(names)) != len(names):
            raise ValueError("prize names must be unique")

        results: dict[str, list[dict]] = {}
        removed: set[int] = set()  # winners of "no repeat" prizes
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            quantity = int(prize["quantity"])
            rule = prize["weight_rule"]
            allow_duplicate = bool(prize["allow_duplicate"])
            if quantity <= 0:
                raise ValueError(f"quantity of prize '{name}' must be positive")
            if rule not in self.WEIGHT_RULES:
                raise ValueError(f"unknown weight rule: {rule}")

            print(f"Drawing {name} ({position}/{total})...")

            candidates = [i for i in range(len(employees)) if i not in removed]
            if len(candidates) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(candidates)} available. Draw terminated."
                )
                results[name] = []
                continue

            winner_indices = self._run_with_wait_notice(
                lambda: self._weighted_sample(employees, candidates, quantity, rule)
            )
            results[name] = [employees[i] for i in winner_indices]
            if not allow_duplicate:
                removed.update(winner_indices)
            print(f"{name} draw completed.")

        return results

    def _weighted_sample(self, employees: list[dict], candidates: list[int],
                         quantity: int, rule: str) -> list[int]:
        """A-Res weighted sampling without replacement."""
        metrics = [self._metric(employees[i], rule) for i in candidates]
        metric_total = sum(metrics)
        keyed = []
        for index, metric in zip(candidates, metrics):
            weight = metric / metric_total
            u = 1.0 - random.random()  # uniform in (0, 1]
            # A-Res key = u ** (1 / w); its logarithm log(u) / w preserves order.
            key = math.log(u) / weight
            keyed.append((key, index))
        keyed.sort(reverse=True)
        return [index for _, index in keyed[:quantity]]

    def _metric(self, employee: dict, rule: str) -> float:
        if rule == "equal":
            return 1.0
        if rule == "score":
            # Inversely proportional to participation points.
            return 1.0 / max(float(employee["score"]), 1.0)
        return max(float(employee["tenure"]), self.MIN_METRIC)

    def _run_with_wait_notice(self, func):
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
