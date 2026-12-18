"""Weighted lottery execution using the A-Res (weighted reservoir) algorithm."""

from __future__ import annotations

import math
import random
import threading


class LotteryEngine:
    """Runs the draw without user input.

    Prize dict keys: name, quantity, weight_rule ('equal' | 'score' | 'tenure'),
    allow_duplicate (bool). Employee dict keys: name, employee_id, score, tenure.

    Candidate pool: winners always remain in the candidate pool for subsequent
    prizes. For a prize with allow_duplicate=False, employees who already won an
    earlier prize are given lower priority: they are drawn only when there are not
    enough employees who have not yet won. The draw for a prize is terminated only
    when the whole employee list is smaller than the prize quantity.
    """

    WAIT_NOTICE_SECONDS = 3.0
    WAIT_MESSAGE = "Drawing, please wait..."
    VALID_RULES = ("equal", "score", "tenure")

    def __init__(self) -> None:
        self._rng = random.Random()

    def execute_lottery(self, employees: list[dict], prizes: list[dict]) -> dict:
        results: dict[str, list[dict]] = {}
        already_won: set[str] = set()
        total = len(prizes)

        for position, prize in enumerate(prizes, start=1):
            name = prize["name"]
            print(f"Drawing {name} ({position}/{total})...")

            quantity = int(prize["quantity"])
            if quantity <= 0:
                raise ValueError(f"Prize '{name}' must have a positive quantity.")

            if len(employees) < quantity:
                print(
                    f"Not enough candidates for {name}: need {quantity}, "
                    f"only {len(employees)} available. Draw for this prize is terminated."
                )
                results[name] = []
                continue

            allow_duplicate = bool(prize.get("allow_duplicate", False))
            if allow_duplicate:
                candidates = list(employees)
            else:
                fresh = [e for e in employees if e["employee_id"] not in already_won]
                if len(fresh) >= quantity:
                    candidates = fresh
                else:
                    candidates = list(employees)

            selected = self._draw_prize(candidates, prize["weight_rule"], quantity)
            results[name] = selected
            already_won.update(e["employee_id"] for e in selected)

        return results

    def _draw_prize(self, candidates: list[dict], rule: str, quantity: int) -> list[dict]:
        weights = self._compute_weights(candidates, rule)
        timer = threading.Timer(self.WAIT_NOTICE_SECONDS, print, args=(self.WAIT_MESSAGE,))
        timer.daemon = True
        timer.start()
        try:
            return self._a_res_sample(candidates, weights, quantity)
        finally:
            timer.cancel()

    def _compute_weights(self, candidates: list[dict], rule: str) -> list[float]:
        if rule not in self.VALID_RULES:
            raise ValueError(f"Unknown weight rule: {rule}")
        count = len(candidates)

        if rule == "equal":
            raw = [1.0] * count
        elif rule == "score":
            # Probability inversely proportional to participation points.
            raw = [1.0 / (float(e["score"]) + 1.0) for e in candidates]
        else:
            # Probability proportional to length of employment.
            raw = [max(float(e["tenure"]), 0.0) for e in candidates]

        total = sum(raw)
        if total <= 0:
            # Degenerate case (e.g. every tenure is zero): fall back to uniform weights.
            return [1.0 / count] * count
        # weight_i = metric_i / total_metric (normalised)
        return [value / total for value in raw]

    def _a_res_sample(self, items: list[dict], weights: list[float], k: int) -> list[dict]:
        """A-Res: key_i = u_i ** (1 / w_i), keep the k items with the largest keys.

        Computed in log space (log(u_i) / w_i) for numerical stability; the
        ordering of keys is identical.
        """
        keyed: list[tuple[float, dict]] = []
        for item, weight in zip(items, weights):
            u = 1.0 - self._rng.random()  # uniform in (0, 1]
            if weight > 0:
                key = math.log(u) / weight
            else:
                key = -math.inf
            keyed.append((key, item))
        keyed.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in keyed[:k]]
