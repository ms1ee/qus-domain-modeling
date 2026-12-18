"""Lottery execution using weighted random sampling (A-Res algorithm)."""

import math
import random
import threading

VALID_WEIGHT_RULES = ("equal", "score", "tenure")


class LotteryEngine:
    """Runs multi-prize draws without any user input.

    Draw semantics:
      * Prizes are drawn in the order given.
      * Winners stay in the candidate pool (the pool is never consumed).
      * A prize with allow_duplicate=False excludes employees who already won
        an earlier prize; allow_duplicate=True lets them be drawn again.
      * If there are fewer eligible candidates than the prize quantity, the
        draw for that prize is terminated with a message and gets no winners.

    Weights (normalised to individual metric / total metric):
      * "equal":  every employee has metric 1.
      * "score":  metric = 1 / participation points, i.e. inversely
                  proportional to participation points. Points below 1 are
                  treated as 1 to avoid division by zero.
      * "tenure": metric = length of employment in months.

    An employee with weight 0 (e.g. zero tenure) has A-Res key 0, which ranks
    below every positive-weight key, so such employees are selected only when
    no positive-weight candidate remains.
    """

    WAIT_THRESHOLD_SECONDS = 3.0

    def __init__(self, rng=None):
        # When no generator is given, use the global `random` module so that
        # random.seed() and random.random() patches apply to the draw.
        self.rng = rng if rng is not None else random

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        """Run the draw. Returns dict: prize name -> list of winning employees."""
        self._validate(employees, prizes)

        results: dict[str, list[dict]] = {}
        previous_winner_ids: set[str] = set()
        total = len(prizes)

        for index, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({index}/{total})...")
            allow_duplicate = bool(prize.get("allow_duplicate", False))
            candidates = [
                employee for employee in employees
                if allow_duplicate or employee["employee_id"] not in previous_winner_ids
            ]
            winners = self._draw_prize(candidates, prize)
            results[name] = winners
            previous_winner_ids.update(winner["employee_id"] for winner in winners)

        print("Lottery completed.")
        return results

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _validate(employees: list[dict], prizes: list[dict]) -> None:
        names = set()
        for prize in prizes:
            name = prize.get("name")
            if not name:
                raise ValueError("prize name is required")
            if name in names:
                raise ValueError(f"duplicate prize name: {name}")
            names.add(name)
            quantity = prize.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"quantity of prize '{name}' must be a positive integer")
            if prize.get("weight_rule") not in VALID_WEIGHT_RULES:
                raise ValueError(f"invalid weight rule for prize '{name}'")
        for employee in employees:
            for key in ("name", "employee_id", "score", "tenure"):
                if key not in employee:
                    raise ValueError(f"employee record missing key: {key}")

    def _draw_prize(self, candidates: list[dict], prize: dict) -> list[dict]:
        quantity = prize["quantity"]
        name = prize["name"]

        if len(candidates) < quantity:
            print(
                f"Not enough candidates for {name}: required {quantity}, "
                f"available {len(candidates)}. Draw for this prize is terminated."
            )
            return []

        weights = self._compute_weights(candidates, prize["weight_rule"])

        timer = threading.Timer(self.WAIT_THRESHOLD_SECONDS, lambda: print("Drawing, please wait..."))
        timer.daemon = True
        timer.start()
        try:
            picked = self._a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

        return [dict(employee) for employee in picked]

    def _compute_weights(self, candidates: list[dict], rule: str) -> list[float]:
        n = len(candidates)
        if n == 0:
            return []
        if rule == "equal":
            metrics = [1.0] * n
        elif rule == "score":
            # Probability inversely proportional to participation points.
            metrics = [1.0 / max(float(employee["score"]), 1.0) for employee in candidates]
        elif rule == "tenure":
            metrics = [float(employee["tenure"]) for employee in candidates]
        else:
            raise ValueError(f"unknown weight rule: {rule}")

        total = sum(metrics)
        if total <= 0:
            # e.g. every tenure is zero: fall back to uniform weighting
            print("Note: all metric values are zero; uniform weighting is used for this prize.")
            return [1.0 / n] * n
        return [metric / total for metric in metrics]

    def _a_res_sample(self, items: list, weights: list[float], k: int) -> list:
        """Weighted sampling without replacement (A-Res).

        Each item gets key u^(1/w) with u ~ U(0,1); the k items with the
        largest keys are selected. Computed in log-space: log(key) = log(u) / w,
        which preserves the ordering. Items with weight 0 get key 0 (log-key
        -inf), so they are chosen only after all positive-weight items.
        """
        keyed = []
        for item, weight in zip(items, weights):
            if weight <= 0:
                keyed.append((float("-inf"), item))
                continue
            u = self.rng.random()
            while u <= 0.0:
                u = self.rng.random()
            keyed.append((math.log(u) / weight, item))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in keyed[:k]]
